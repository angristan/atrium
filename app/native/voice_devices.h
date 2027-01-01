// Included by voice.c. Only an explicit request starts discovery. Inspect
// kernel metadata, never open an audio stream to identify a device. Pulse
// server streams can move to another source; only expose direct ALSA PCMs.
#include <dirent.h>
#include <fcntl.h>
#include <linux/magic.h>
#include <stdio.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <unistd.h>

#define VOICE_ROWS 12
typedef struct {
    char label[96], node[64], address[32], status[96];
    int pin, generation;
    char *registration;
    char *fixture;
    gint removed, open_fault; // Synthetic fixtures only.
} Endpoint;

typedef struct {
    uint64_t id;
    gboolean synthetic, delayed;
    guint count[2];
    Endpoint rows[2][VOICE_ROWS];
} DeviceList;

static GMutex list_lock;
static uint64_t list_serial, requested;
static unsigned scanners;
static DeviceList *listed;
static GCond scan_progress;
static uint64_t test_released;

static void release_endpoint(Endpoint *e) {
    if (e->pin >= 0) close(e->pin);
    if (e->generation >= 0) close(e->generation);
    if (e->fixture) {
        rmdir(e->registration);
        rmdir(e->fixture);
    }
    g_free(e->registration);
    g_free(e->fixture);
}

static void free_list(gpointer data) {
    DeviceList *list = data;
    for (unsigned side = 0; side < 2; side++)
        for (unsigned i = 0; i < list->count[side]; i++)
            release_endpoint(&list->rows[side][i]);
}

static void drop_list(DeviceList *list) {
    if (list) g_atomic_rc_box_release_full(list, free_list);
}

static gboolean same_object(int fd, const char *path) {
    struct stat pinned, current;
    return !fstat(fd, &pinned) && pinned.st_nlink && !stat(path, &current) &&
        current.st_dev == pinned.st_dev && current.st_ino == pinned.st_ino;
}

// A static /dev node can survive unplug. Also pin the live kernel PCM
// registration, which is retired even when the same card number returns.
static gboolean present(Endpoint *e) {
    if (!e) return TRUE;
    return !g_atomic_int_get(&e->removed) && same_object(e->pin, e->fixture ? e->fixture : e->node) &&
        same_object(e->generation, e->registration);
}

static gboolean kernel_fs(int fd, long magic) {
    struct statfs fs;
    return !fstatfs(fd, &fs) && fs.f_type == magic;
}

// Read one bounded kernel record. Never wait for a pipe or follow a
// substituted final symlink in place of ALSA metadata.
static gboolean read_pcm_info(const char *path, char *out, size_t capacity) {
    int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return FALSE;
    ssize_t n = kernel_fs(fd, PROC_SUPER_MAGIC) ? read(fd, out, capacity - 1) : -1;
    close(fd);
    if (n <= 0) return FALSE;
    out[n] = 0;
    return TRUE;
}

// Require the selected hardware substream itself to change from closed to
// OPEN under this worker's TID. Reading the "device" property only proves
// what was requested. Do not advance to PAUSED without kernel confirmation.
static gboolean pcm_state(Endpoint *e, gboolean opened) {
    char status[512], owner[64];
    int tid = gettid();
    g_snprintf(owner, sizeof(owner), "owner_pid   : %d\n", tid);
    if (e->fixture) {
        int fault = g_atomic_int_get(&e->open_fault);
        if (opened && fault == 1) {
            // Same address and static node; a different registration at READY.
            if (rmdir(e->registration) || mkdir(e->registration, 0700)) return FALSE;
        }
        if (opened) g_snprintf(status, sizeof(status), "state: OPEN\nowner_pid   : %d\n", fault == 2 ? 0 : tid);
        else g_strlcpy(status, "closed\n", sizeof(status));
    } else if (!read_pcm_info(e->status, status, sizeof(status))) return FALSE;
    if (!present(e)) return FALSE;
    if (!opened) return !strcmp(status, "closed\n");
    return g_str_has_prefix(status, "state: OPEN\n") &&
        g_str_has_prefix(status + strlen("state: OPEN\n"), owner);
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
    e->registration = g_strdup_printf("/sys/class/sound/%s", file);
    e->generation = open(e->registration, O_PATH | O_DIRECTORY | O_CLOEXEC);
    g_snprintf(e->status, sizeof(e->status), "/proc/asound/card%u/pcm%u%c/sub0/status", card, pcm, direction);
    struct stat node;
    if (e->generation < 0 || !kernel_fs(e->generation, SYSFS_MAGIC) || fstat(e->pin, &node) ||
        !S_ISCHR(node.st_mode) || !present(e) || access(e->status, R_OK)) {
        release_endpoint(e);
        return;
    }
    g_snprintf(e->address, sizeof(e->address), "hw:%u,%u,0", card, pcm);
    char path[80], name[64] = "", label[192], info[512];
    g_snprintf(path, sizeof(path), "/proc/asound/card%u/id", card);
    read_pcm_info(path, name, sizeof(name));
    g_snprintf(path, sizeof(path), "/proc/asound/card%u/pcm%u%c/info", card, pcm, direction);
    char *title = read_pcm_info(path, info, sizeof(info)) ? strstr(info, "\nname: ") : NULL;
    if (title) {
        title += 7;
        title[strcspn(title, "\r\n")] = 0;
    }
    g_snprintf(label, sizeof(label), "%u:%u %s %s", card, pcm, name, title ? title : "");
    label_device(e, label);
    list->count[side]++;
}

static void fixture_devices(DeviceList *list) {
    for (unsigned side = 0; side < 2; side++) {
        for (unsigned i = 0; i < 2; i++) {
            Endpoint *e = &list->rows[side][list->count[side]];
            e->fixture = g_dir_make_tmp("atrium-voice-XXXXXX", NULL);
            if (!e->fixture) continue;
            e->registration = g_build_filename(e->fixture, "pcm", NULL);
            e->pin = open(e->fixture, O_PATH | O_DIRECTORY | O_CLOEXEC);
            e->generation = mkdir(e->registration, 0700) ? -1 :
                open(e->registration, O_PATH | O_DIRECTORY | O_CLOEXEC);
            if (!present(e)) { release_endpoint(e); continue; }
            label_device(e, i ? "Studio\n! \xe2\x80\xae\"USB\"" : "Studio");
            list->count[side]++;
        }
    }
}

static void discover_pcm(DeviceList *list) {
    // Voice entry already checked the plugin registry. Do not initialize
    // providers here. Inspect a bounded number of kernel entries only.
    gint64 until = g_get_monotonic_time() + 2 * G_TIME_SPAN_SECOND;
    if (!gst_is_initialized()) return;
    int fd = open("/sys/class/sound", O_DIRECTORY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return;
    DIR *dir = kernel_fs(fd, SYSFS_MAGIC) ? fdopendir(fd) : NULL;
    if (!dir) { close(fd); return; }
    GstElementFactory *src = gst_element_factory_find("alsasrc");
    GstElementFactory *sink = gst_element_factory_find("alsasink");
    for (unsigned i = 0; i < 256 && g_get_monotonic_time() < until; i++) {
        g_mutex_lock(&list_lock);
        gboolean cancelled = requested != list->id;
        g_mutex_unlock(&list_lock);
        if (cancelled || (list->count[0] == VOICE_ROWS && list->count[1] == VOICE_ROWS)) break;
        struct dirent *entry = readdir(dir);
        if (!entry) break;
        const char *file = entry->d_name;
        if ((src && g_str_has_suffix(file, "c")) || (sink && g_str_has_suffix(file, "p")))
            list_pcm(list, file);
    }
    closedir(dir);
    gst_clear_object(&src);
    gst_clear_object(&sink);
}

static gpointer discover(gpointer data) {
    DeviceList *list = data;
    if (list->synthetic) fixture_devices(list);
    else discover_pcm(list);
    g_mutex_lock(&list_lock);
    if (list->delayed) {
        gint64 until = g_get_monotonic_time() + 5 * G_TIME_SPAN_SECOND;
        while (test_released < list->id && g_cond_wait_until(&scan_progress, &list_lock, until)) {}
    }
    if (requested == list->id) {
        listed = list;
    } else {
        g_mutex_unlock(&list_lock);
        drop_list(list);
        g_mutex_lock(&list_lock);
    }
    scanners--;
    g_cond_broadcast(&scan_progress);
    g_mutex_unlock(&list_lock);
    return NULL;
}

// Never join from the UI. One retiring scan cannot monopolize discovery.
// If both slots are retiring, the UI retries within its original deadline.
uint64_t atrium_voice_list(uint32_t synthetic) {
#ifdef ATRIUM_TEST_CALL_X11
    if (!synthetic) synthetic = 1;
#endif
#ifdef ATRIUM_TEST_VOICE_X11
    if (!synthetic) return 0;
#endif
    g_mutex_lock(&list_lock);
    if (scanners >= 2 || requested) { g_mutex_unlock(&list_lock); return 0; }
    DeviceList *list = g_atomic_rc_box_new0(DeviceList);
    list->synthetic = synthetic != 0;
    list->delayed = synthetic == 2;
    requested = list->id = ++list_serial;
    scanners++;
    GThread *thread = g_thread_try_new("voice-devices", discover, list, NULL);
    if (thread) g_thread_unref(thread);
    else {
        requested = 0;
        scanners--;
        drop_list(list);
    }
    uint64_t id = requested;
    g_mutex_unlock(&list_lock);
    return id;
}

void atrium_voice_forget(uint64_t id) {
    DeviceList *old = NULL;
    g_mutex_lock(&list_lock);
    if (id && id == requested) {
        requested = 0;
        old = listed;
        listed = NULL;
    }
    g_mutex_unlock(&list_lock);
    drop_list(old);
}

// Release only the synthetic delay above. Tests can assert that stale
// publishers have retired without relying on the scheduler or a sleep.
int32_t atrium_voice_test_resume(void) {
    gint64 until = g_get_monotonic_time() + 2 * G_TIME_SPAN_SECOND;
    g_mutex_lock(&list_lock);
    test_released = list_serial;
    g_cond_broadcast(&scan_progress);
    while (scanners && g_cond_wait_until(&scan_progress, &list_lock, until)) {}
    int remaining = scanners;
    g_mutex_unlock(&list_lock);
    return remaining;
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

void atrium_voice_test_remove(uint64_t id, uint32_t side, uint32_t index, uint32_t on_open) {
    g_mutex_lock(&list_lock);
    if (listed && listed->id == id && listed->synthetic && side < 2 && index && index <= listed->count[side]) {
        Endpoint *e = &listed->rows[side][index - 1];
        if (on_open) g_atomic_int_set(&e->open_fault, on_open);
        else g_atomic_int_set(&e->removed, 1);
    }
    g_mutex_unlock(&list_lock);
}
