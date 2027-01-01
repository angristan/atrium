// Included by voice.c. Only an explicit request starts discovery. Inspect
// kernel metadata, never open an audio stream to identify a device. Pulse
// server streams can move to another source; only expose direct ALSA PCMs.
#include <fcntl.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>

#define VOICE_ROWS 12
typedef struct {
    char label[96], node[64], address[32];
    int pin;
    gint removed; // Synthetic fixture only.
} Endpoint;

typedef struct {
    uint64_t id;
    gboolean synthetic;
    guint count[2];
    Endpoint rows[2][VOICE_ROWS];
} DeviceList;

static GMutex list_lock;
static uint64_t list_serial, requested;
static gboolean scanning;
static DeviceList *listed;

static void free_list(gpointer data) {
    DeviceList *list = data;
    for (unsigned side = 0; side < 2; side++)
        for (unsigned i = 0; i < list->count[side]; i++)
            if (list->rows[side][i].pin >= 0) close(list->rows[side][i].pin);
}

static void drop_list(DeviceList *list) {
    if (list) g_atomic_rc_box_release_full(list, free_list);
}

// Keep the original node alive without opening it for I/O. A card number
// may be reused after unplug, even while the call is muted or still ringing.
static gboolean present(Endpoint *e) {
    if (!e) return TRUE;
    if (e->pin < 0) return !g_atomic_int_get(&e->removed);
    struct stat pinned, current;
    return !fstat(e->pin, &pinned) && pinned.st_nlink && S_ISCHR(pinned.st_mode) &&
        !lstat(e->node, &current) && current.st_dev == pinned.st_dev && current.st_ino == pinned.st_ino;
}

// Only plain, bounded text crosses into the UI. Never treat a label as
// an address, pipeline fragment, object name or click identifier.
static void label_device(Endpoint *e, const char *name) {
    size_t n = 0;
    for (const char *p = name; *p && n + 1 < sizeof(e->label); p++) {
        if (g_ascii_isalnum(*p) || strchr("()-_./:+", *p)) e->label[n++] = *p;
        else if (n && e->label[n - 1] != ' ') e->label[n++] = ' ';
    }
    if (n && e->label[n - 1] == ' ') n--;
    e->label[n] = 0;
    if (!n) g_strlcpy(e->label, "Audio", sizeof(e->label));
}

static void list_pcm(DeviceList *list, const char *file) {
    unsigned card, pcm;
    char direction;
    if (sscanf(file, "pcmC%3uD%3u%c", &card, &pcm, &direction) != 3 ||
        (direction != 'c' && direction != 'p')) return;
    unsigned side = direction == 'p';
    if (list->count[side] >= VOICE_ROWS) return;
    Endpoint *e = &list->rows[side][list->count[side]];
    g_snprintf(e->node, sizeof(e->node), "/dev/snd/pcmC%uD%u%c", card, pcm, direction);
    if (strcmp(file, e->node + strlen("/dev/snd/"))) return;
    e->pin = open(e->node, O_PATH | O_NOFOLLOW | O_CLOEXEC);
    if (e->pin < 0) return;
    if (!present(e)) { close(e->pin); return; }
    g_snprintf(e->address, sizeof(e->address), "hw:%u,%u", card, pcm);
    char path[80], name[64] = "", label[192], info[128] = "";
    g_snprintf(path, sizeof(path), "/proc/asound/card%u/id", card);
    FILE *f = fopen(path, "re");
    if (f) {
        if (!fgets(name, sizeof(name), f)) name[0] = 0;
        fclose(f);
    }
    g_snprintf(path, sizeof(path), "/proc/asound/card%u/pcm%u%c/info", card, pcm, direction);
    f = fopen(path, "re");
    if (f) {
        while (fgets(info, sizeof(info), f) && !g_str_has_prefix(info, "name: ")) info[0] = 0;
        fclose(f);
    }
    g_snprintf(label, sizeof(label), "%u:%u %s %s", card, pcm, name, *info ? info + 6 : "");
    label_device(e, label);
    list->count[side]++;
}

static gpointer discover(gpointer data) {
    DeviceList *list = data;
    if (list->synthetic) {
        for (unsigned side = 0; side < 2; side++) {
            for (unsigned i = 0; i < 2; i++) {
                Endpoint *e = &list->rows[side][i];
                e->pin = -1;
                label_device(e, i ? "Studio\n! \xe2\x80\xae\"USB\"" : "Studio");
                list->count[side]++;
            }
        }
    } else if (gst_init_check(NULL, NULL, NULL)) {
        GstElementFactory *src = gst_element_factory_find("alsasrc");
        GstElementFactory *sink = gst_element_factory_find("alsasink");
        GDir *dir = g_dir_open("/dev/snd", 0, NULL);
        if (dir) {
            const char *file;
            while ((file = g_dir_read_name(dir))) {
                if ((src && g_str_has_suffix(file, "c")) || (sink && g_str_has_suffix(file, "p")))
                    list_pcm(list, file);
            }
            g_dir_close(dir);
        }
        gst_clear_object(&src);
        gst_clear_object(&sink);
    }
    g_mutex_lock(&list_lock);
    scanning = FALSE;
    if (requested == list->id) {
        listed = list;
        list = NULL;
    }
    g_mutex_unlock(&list_lock);
    drop_list(list);
    return NULL;
}

uint64_t atrium_voice_list(uint32_t synthetic) {
    g_mutex_lock(&list_lock);
    if (scanning || requested) { g_mutex_unlock(&list_lock); return 0; }
    DeviceList *list = g_atomic_rc_box_new0(DeviceList);
    list->synthetic = synthetic != 0;
    requested = list->id = ++list_serial;
    scanning = TRUE;
    GThread *thread = g_thread_try_new("voice-devices", discover, list, NULL);
    if (thread) g_thread_unref(thread);
    else {
        requested = 0;
        scanning = FALSE;
        drop_list(list);
    }
    uint64_t id = requested;
    g_mutex_unlock(&list_lock);
    return id;
}

void atrium_voice_forget(uint64_t id) {
    g_mutex_lock(&list_lock);
    if (id && id == requested) {
        requested = 0;
        drop_list(listed);
        listed = NULL;
    }
    g_mutex_unlock(&list_lock);
}

// -2: pending, -1: stale, 0: end, otherwise UTF-8 byte count.
int32_t atrium_voice_row(uint64_t id, uint32_t side, uint32_t index, char *out, size_t cap) {
    int result = -1;
    g_mutex_lock(&list_lock);
    if (id && id == requested && side < 2 && cap >= sizeof(listed->rows[0][0].label)) {
        if (!listed) result = -2;
        else if (index >= listed->count[side]) result = 0;
        else {
            const char *name = listed->rows[side][index].label;
            result = strlen(name);
            memcpy(out, name, result);
        }
    }
    g_mutex_unlock(&list_lock);
    return result;
}

static DeviceList *take_snapshot(uint64_t id, gboolean synthetic, uint32_t input, uint32_t output) {
    DeviceList *result = NULL;
    g_mutex_lock(&list_lock);
    if (listed && listed->id == id && listed->synthetic == synthetic &&
        input <= listed->count[0] && output <= listed->count[1])
        result = g_atomic_rc_box_acquire(listed);
    g_mutex_unlock(&list_lock);
    return result;
}

// Configure the exact numeric PCM on a direct element in NULL state.
// Check the property before any state transition. The GStreamer auto
// elements (which may retry with other devices) are never used here.
static gboolean bind_pcm(GstElement *element, Endpoint *e) {
    if (!e) return TRUE;
    if (!present(e)) return FALSE;
    char *actual = NULL;
    g_object_set(element, "device", e->address, NULL);
    g_object_get(element, "device", &actual, NULL);
    gboolean ok = !g_strcmp0(actual, e->address);
    g_free(actual);
    return ok;
}

void atrium_voice_test_remove(uint64_t id, uint32_t side, uint32_t index) {
    g_mutex_lock(&list_lock);
    if (listed && listed->id == id && listed->synthetic && side < 2 && index && index <= listed->count[side])
        g_atomic_int_set(&listed->rows[side][index - 1].removed, 1);
    g_mutex_unlock(&list_lock);
}
