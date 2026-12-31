// Native desktop integration is optional in the headless SDK/test build.
// The desktop package defines ATRIUM_LINUX_DESKTOP to require these headers.
#include <stdint.h>
#include <string.h>

enum { OK, CANCELLED, FAILED, UNSUPPORTED };

#if defined(ATRIUM_LINUX_DESKTOP) || (__has_include(<libportal/portal.h>) && \
    __has_include(<gio/gio.h>) && __has_include(<glibconfig.h>))
#define HAVE_DESKTOP 1
#include <libportal/portal.h>
#include "linux_glib.h"

ATRIUM_LIBRARY(portal, "portal");
ATRIUM_LIBRARY(gio, "gio-2.0");
ATRIUM_LIBRARY(gobject, "gobject-2.0");
ATRIUM_LIBRARY(glib, "glib-2.0");

// The app serializes portal requests. A quit may arrive on the UI thread
// while the portal thread is starting up or waiting for the user's choice.
G_LOCK_DEFINE_STATIC(portal_request);
static GCancellable *active;
static gboolean shutting_down;

static void release_portal(GCancellable **cancel) {
    G_LOCK(portal_request);
    if (*cancel == active) g_clear_object(&active);
    G_UNLOCK(portal_request);
}

static GCancellable *register_portal(AtriumRequest *r) {
    G_LOCK(portal_request);
    GCancellable *c = !active && !shutting_down ? r->cancel : NULL;
    if (c) active = g_object_ref(c);
    G_UNLOCK(portal_request);
    return c;
}

static GVariant *file_filters(const char *extensions) {
    if (!extensions[0]) return NULL;
    g_auto(GStrv) parts = g_strsplit(extensions, "\n", -1);
    GVariantBuilder filters, patterns;
    g_variant_builder_init(&filters, G_VARIANT_TYPE("a(sa(us))"));
    g_variant_builder_init(&patterns, G_VARIANT_TYPE("a(us)"));
    for (char **ext = parts; *ext; ++ext) {
        g_autofree char *glob = g_strconcat("*.", *ext, NULL);
        g_variant_builder_add(&patterns, "(us)", 0u, glob);
    }
    g_variant_builder_add(&filters, "(s@a(us))", "Supported files", g_variant_builder_end(&patterns));
    return g_variant_ref_sink(g_variant_builder_end(&filters));
}

static int32_t copy_paths(GVariant *response, uint32_t multiple,
                          uint8_t *out, uint64_t cap, uint64_t *size) {
    g_auto(GStrv) uris = NULL;
    if (!g_variant_lookup(response, "uris", "^as", &uris) || !uris[0]) return FAILED;
    if (!multiple && uris[1]) return FAILED;
    uint64_t used = 0;
    for (char **uri = uris; *uri; ++uri) {
        g_autofree char *host = NULL;
        g_autofree char *path = g_filename_from_uri(*uri, &host, NULL);
        if (!path || path[0] != '/' || !g_utf8_validate(path, -1, NULL)) return FAILED;
        if (host && host[0] && g_ascii_strcasecmp(host, "localhost")) return FAILED;
        size_t n = strlen(path);
        if (used && used < cap) out[used++] = 0;
        if (n > cap - used) return FAILED;
        memcpy(out + used, path, n);
        used += n;
    }
    *size = used;
    return OK;
}
#endif

int32_t atrium_linux_cancel_portal(uint32_t shutdown) {
#ifdef HAVE_DESKTOP
    G_LOCK(portal_request);
    if (shutdown) shutting_down = TRUE;
    g_autoptr(GCancellable) cancel = active ? g_object_ref(active) : NULL;
    G_UNLOCK(portal_request);
    if (cancel) g_cancellable_cancel(cancel);
#else
    (void)shutdown;
#endif
    return OK;
}

int32_t atrium_linux_choose(uint32_t save, uint32_t multiple,
                            const uint8_t *title, uint64_t title_len,
                            const uint8_t *name, uint64_t name_len,
                            const uint8_t *extensions, uint64_t ext_len,
                            uint8_t *out, uint64_t cap, uint64_t *size) {
    *size = 0;
#ifdef HAVE_DESKTOP
    g_auto(AtriumRequest) r = atrium_request(300);
    GCancellable *registered __attribute__((cleanup(release_portal))) = register_portal(&r);
    if (!registered) return CANCELLED;
    g_autoptr(XdpPortal) portal = xdp_portal_initable_new(NULL);
    if (!portal) return UNSUPPORTED;
    g_autofree char *heading = title_len ? g_strndup((const char *)title, title_len) : g_strdup(save ? "Save" : "Open");
    g_autofree char *suggestion = name_len ? g_strndup((const char *)name, name_len) : NULL;
    g_autofree char *exts = ext_len ? g_strndup((const char *)extensions, ext_len) : NULL;
    g_autoptr(GVariant) filters = exts ? file_filters(exts) : NULL;
    if (save) {
        xdp_portal_save_file(portal, NULL, heading, suggestion, NULL, NULL, filters, NULL, NULL,
                             XDP_SAVE_FILE_FLAG_NONE, r.cancel, atrium_ready, &r);
    } else {
        xdp_portal_open_file(portal, NULL, heading, filters, NULL, NULL,
                             multiple ? XDP_OPEN_FILE_FLAG_MULTIPLE : XDP_OPEN_FILE_FLAG_NONE,
                             r.cancel, atrium_ready, &r);
    }
    g_autoptr(GAsyncResult) result = atrium_wait(&r);
    g_autoptr(GError) error = NULL;
    g_autoptr(GVariant) response = save ? xdp_portal_save_file_finish(portal, result, &error)
                                        : xdp_portal_open_file_finish(portal, result, &error);
    if (!response) return g_error_matches(error, G_IO_ERROR, G_IO_ERROR_CANCELLED) ? CANCELLED : FAILED;
    return copy_paths(response, multiple, out, cap, size);
#else
    (void)save; (void)multiple; (void)title; (void)title_len; (void)name; (void)name_len;
    (void)extensions; (void)ext_len; (void)out; (void)cap;
    return UNSUPPORTED;
#endif
}

int32_t atrium_linux_open(uint32_t reveal, const uint8_t *value, uint64_t len) {
#ifdef HAVE_DESKTOP
    if (!len || memchr(value, 0, len)) return FAILED;
    g_autofree char *text = g_strndup((const char *)value, len);
    g_auto(AtriumRequest) r = atrium_request(15);
    GCancellable *registered __attribute__((cleanup(release_portal))) = register_portal(&r);
    if (!registered) return CANCELLED;
    g_autoptr(XdpPortal) portal = xdp_portal_initable_new(NULL);
    if (!portal) return UNSUPPORTED;
    if (reveal) {
        // Reveal only: never launch an executable or a desktop shortcut.
        g_autofree char *uri = g_filename_to_uri(text, NULL, NULL);
        if (!uri) return FAILED;
        xdp_portal_open_directory(portal, NULL, uri, XDP_OPEN_URI_FLAG_NONE, r.cancel, atrium_ready, &r);
    } else {
        xdp_portal_open_uri(portal, NULL, text, XDP_OPEN_URI_FLAG_NONE, r.cancel, atrium_ready, &r);
    }
    g_autoptr(GAsyncResult) result = atrium_wait(&r);
    gboolean ok = reveal ? xdp_portal_open_directory_finish(portal, result, NULL)
                         : xdp_portal_open_uri_finish(portal, result, NULL);
    return ok ? OK : FAILED;
#else
    (void)reveal; (void)value; (void)len;
    return UNSUPPORTED;
#endif
}

// Alert state belongs to a private GLib thread. Only immutable commands and
// click identifiers cross threads. No portal context or UI callbacks run here.
#ifdef HAVE_DESKTOP
#include <sys/eventfd.h>
#include <unistd.h>

#define NOTIFICATIONS "org.freedesktop.Notifications"
#define NOTIFY_PATH "/org/freedesktop/Notifications"
enum { MAX_ALERTS = 128, MAX_IDENTIFIER = 255 };

typedef struct {
    char *key, *title, *body;
    gboolean audible;
} AlertCommand;

typedef struct {
    char *key;
    guint id, epoch;
    gboolean pending, retired;
    AlertCommand *next;
} Alert;

static struct {
    GMainContext *context;
    GMainLoop *loop;
    GThread *thread;
    GAsyncQueue *clicks;
    int fd;
    gint queued;
    // Worker only below this line.
    GDBusConnection *bus;
    GCancellable *cancel;
    GSource *grace;
    char *owner;
    GList *items;
    guint watch, subscription, epoch, pending;
    gboolean resolved, stopping;
} alerts = { .fd = -1 };

static void free_command(AlertCommand *cmd) {
    if (!cmd) return;
    g_free(cmd->key);
    g_free(cmd->title);
    g_free(cmd->body);
    g_free(cmd);
}

static void close_alert(guint id) {
    if (!id || !alerts.owner) return;
    g_dbus_connection_call(alerts.bus, alerts.owner, NOTIFY_PATH, NOTIFICATIONS,
        "CloseNotification", g_variant_new("(u)", id), NULL,
        G_DBUS_CALL_FLAGS_NO_AUTO_START, 2000, NULL, NULL, NULL);
}

static void retire_alert(Alert *a, gboolean dismiss) {
    if (!a->retired) alerts.items = g_list_remove(alerts.items, a);
    if (dismiss) close_alert(a->id);
    g_clear_pointer(&a->next, free_command);
    a->retired = TRUE;
    if (!a->pending) {
        g_free(a->key);
        g_free(a);
    }
}

static void clear_alerts(gboolean dismiss) {
    while (alerts.items) retire_alert(alerts.items->data, dismiss);
    char *key;
    while ((key = g_async_queue_try_pop(alerts.clicks))) g_free(key);
}

static Alert *find_alert(guint id, const char *key) {
    for (GList *p = alerts.items; p; p = p->next) {
        Alert *a = p->data;
        if ((id && a->id == id) || (key && *key && !strcmp(a->key, key))) return a;
    }
    return NULL;
}

static void send_alert(Alert *a);

static void notify_done(GObject *source, GAsyncResult *result, gpointer data) {
    Alert *a = data;
    g_autoptr(GVariant) reply = g_dbus_connection_call_finish(G_DBUS_CONNECTION(source), result, NULL);
    guint id = 0;
    if (reply) g_variant_get(reply, "(u)", &id);
    a->pending = FALSE;
    alerts.pending--;
    if (a->retired) {
        // A read/signout can overtake Notify. Never close an ID on a new daemon.
        if (a->epoch == alerts.epoch && id && !find_alert(id, NULL)) close_alert(id);
        retire_alert(a, FALSE);
    } else {
        Alert *other = find_alert(id, NULL);
        if (other && other != a) retire_alert(other, FALSE);
        if (id) a->id = id;
        if (a->next) send_alert(a);
        else if (!a->id) retire_alert(a, FALSE);
    }
    if (alerts.stopping && !alerts.pending) g_main_loop_quit(alerts.loop);
}

static void send_alert(Alert *a) {
    if (!alerts.owner || a->pending || !a->next) return;
    AlertCommand *cmd = g_steal_pointer(&a->next);
    const char *entry = atrium_is_flatpak() ? ATRIUM_FLATPAK_ID : "atrium";
    GVariantBuilder hints;
    g_variant_builder_init(&hints, G_VARIANT_TYPE_VARDICT);
    g_variant_builder_add(&hints, "{sv}", "desktop-entry", g_variant_new_string(entry));
    g_variant_builder_add(&hints, "{sv}", "category", g_variant_new_string("im.received"));
    if (cmd->audible)
        g_variant_builder_add(&hints, "{sv}", "sound-name", g_variant_new_string("message-new-instant"));
    else
        g_variant_builder_add(&hints, "{sv}", "suppress-sound", g_variant_new_boolean(TRUE));
    const char *actions[] = { *a->key ? "default" : NULL, "Open", NULL };
    a->pending = TRUE;
    a->epoch = alerts.epoch;
    alerts.pending++;
    g_dbus_connection_call(alerts.bus, alerts.owner, NOTIFY_PATH, NOTIFICATIONS, "Notify",
        g_variant_new("(susss^asa{sv}i)", "Atrium", a->id, entry, cmd->title, cmd->body,
                      actions, &hints, -1),
        G_VARIANT_TYPE("(u)"), G_DBUS_CALL_FLAGS_NO_AUTO_START, 3000, alerts.cancel, notify_done, a);
    free_command(cmd);
}

static void alert_signal(GDBusConnection *bus, const char *sender, const char *path,
                         const char *interface, const char *name, GVariant *args, gpointer data) {
    (void)bus; (void)path; (void)interface; (void)data;
    if (g_strcmp0(sender, alerts.owner)) return;
    guint id;
    if (!strcmp(name, "NotificationClosed") && g_variant_is_of_type(args, G_VARIANT_TYPE("(uu)"))) {
        g_variant_get_child(args, 0, "u", &id);
        Alert *a = find_alert(id, NULL);
        if (a) retire_alert(a, FALSE);
    } else if (!strcmp(name, "ActionInvoked") && g_variant_is_of_type(args, G_VARIANT_TYPE("(us)"))) {
        const char *action;
        g_variant_get(args, "(u&s)", &id, &action);
        Alert *a = find_alert(id, NULL);
        if (!a || !*a->key || strcmp(action, "default")) return;
        if (g_async_queue_length(alerts.clicks) < MAX_ALERTS) {
            g_async_queue_push(alerts.clicks, g_strdup(a->key));
            eventfd_write(alerts.fd, 1);
        }
        retire_alert(a, TRUE);
    }
}

static void alert_appeared(GDBusConnection *bus, const char *name, const char *owner, gpointer data) {
    (void)name; (void)data;
    alerts.resolved = TRUE;
    alerts.bus = g_object_ref(bus);
    alerts.owner = g_strdup(owner);
    alerts.subscription = g_dbus_connection_signal_subscribe(bus, owner, NOTIFICATIONS, NULL,
        NOTIFY_PATH, NULL, G_DBUS_SIGNAL_FLAGS_NONE, alert_signal, NULL, NULL);
    for (GList *p = alerts.items; p; p = p->next) send_alert(p->data);
}

static void alert_vanished(GDBusConnection *bus, const char *name, gpointer data) {
    (void)bus; (void)name; (void)data;
    alerts.resolved = TRUE;
    alerts.epoch++;
    if (alerts.subscription) g_dbus_connection_signal_unsubscribe(alerts.bus, alerts.subscription);
    alerts.subscription = 0;
    g_clear_pointer(&alerts.owner, g_free);
    g_clear_object(&alerts.bus);
    clear_alerts(FALSE);
}

static gboolean finish_flush(gpointer loop) {
    g_main_loop_quit(loop);
    return G_SOURCE_REMOVE;
}

static void alerts_flushed(GObject *source, GAsyncResult *result, gpointer loop) {
    g_dbus_connection_flush_finish(G_DBUS_CONNECTION(source), result, NULL);
    finish_flush(loop);
    g_main_loop_unref(loop);
}

// The bus may drop its last reference on teardown. Give CloseNotification
// writes a separate deadline; don't wait for the notification service to ack.
static void flush_closes(void) {
    if (!alerts.bus) return;
    g_autoptr(GSource) deadline = g_timeout_source_new(100);
    g_source_set_callback(deadline, finish_flush, alerts.loop, NULL);
    g_source_attach(deadline, alerts.context);
    g_dbus_connection_flush(alerts.bus, NULL, alerts_flushed, g_main_loop_ref(alerts.loop));
    g_main_loop_run(alerts.loop);
    g_source_destroy(deadline);
}

static gpointer alert_thread(gpointer unused) {
    (void)unused;
    g_main_context_push_thread_default(alerts.context);
    alerts.cancel = g_cancellable_new();
    g_main_loop_run(alerts.loop);
    if (alerts.grace) {
        g_source_destroy(alerts.grace);
        g_source_unref(alerts.grace);
    }
    flush_closes();
    if (alerts.watch) g_bus_unwatch_name(alerts.watch);
    alert_vanished(NULL, NULL, NULL);
    g_clear_object(&alerts.cancel);
    g_main_context_pop_thread_default(alerts.context);
    return NULL;
}

static gboolean alert_command(gpointer data) {
    AlertCommand *cmd = data;
    g_atomic_int_add(&alerts.queued, -1);
    Alert *a = find_alert(0, cmd->key);
    if (!cmd->title) {
        if (!*cmd->key) clear_alerts(TRUE);
        else if (a) retire_alert(a, TRUE);
    } else if (a || alerts.pending < MAX_ALERTS) {
        // Start on demand only. After an owner exits the next alert gets a
        // fresh activation attempt, without retrying while idle or replaying
        // undelivered previews when an unavailable service later appears.
        if (!alerts.owner && (!alerts.watch || alerts.resolved)) {
            if (alerts.watch) g_bus_unwatch_name(alerts.watch);
            alerts.resolved = FALSE;
            alerts.watch = g_bus_watch_name(G_BUS_TYPE_SESSION, NOTIFICATIONS,
                G_BUS_NAME_WATCHER_FLAGS_AUTO_START, alert_appeared, alert_vanished, NULL, NULL);
        }
        if (!a) {
            if (g_list_length(alerts.items) >= MAX_ALERTS) retire_alert(alerts.items->data, TRUE);
            a = g_new0(Alert, 1);
            a->key = g_strdup(cmd->key);
            alerts.items = g_list_append(alerts.items, a);
        }
        free_command(a->next);
        a->next = cmd;
        send_alert(a);
        return G_SOURCE_REMOVE;
    }
    free_command(cmd);
    return G_SOURCE_REMOVE;
}

static gboolean stop_alerts(gpointer unused) {
    (void)unused;
    alerts.stopping = TRUE;
    clear_alerts(TRUE);
    if (!alerts.pending) {
        g_main_loop_quit(alerts.loop);
    } else {
        // A daemon may have displayed the preview before returning its ID.
        // Keep notify_done alive briefly so it can retire that ID too.
        alerts.grace = g_timeout_source_new(200);
        g_source_set_callback(alerts.grace, atrium_cancel, alerts.cancel, NULL);
        g_source_attach(alerts.grace, alerts.context);
    }
    return G_SOURCE_REMOVE;
}

// Called only on final shutdown, after the window loop stops.
static void shutdown_alerts(void) {
    if (alerts.thread) {
        g_main_context_invoke(alerts.context, stop_alerts, NULL);
        g_thread_join(alerts.thread);
        g_main_loop_unref(alerts.loop);
        g_main_context_unref(alerts.context);
        g_async_queue_unref(alerts.clicks);
    }
    if (alerts.fd >= 0) close(alerts.fd);
    memset(&alerts, 0, sizeof alerts);
    alerts.fd = -1;
}
#endif

// One FFI entry point for the UI-owned alert channel. Poll returns a byte
// count, watch returns a borrowed eventfd, other operations return status.
int32_t atrium_linux_notify(uint32_t op, const uint8_t *key, uint64_t key_len,
                           const uint8_t *title, uint64_t title_len,
                           const uint8_t *body, uint64_t body_len,
                           uint8_t *out, uint64_t cap) {
#ifdef HAVE_DESKTOP
    enum { SILENT, AUDIBLE, DISMISS, RESET, POLL_CLICK, WATCH, STOP };
    if (op == STOP) { shutdown_alerts(); return OK; }
    if (op == WATCH) {
        if (alerts.fd < 0) alerts.fd = eventfd(0, EFD_NONBLOCK | EFD_CLOEXEC);
        return alerts.fd;
    }
    if (op == POLL_CLICK) {
        if (!alerts.thread) return 0;
        eventfd_t count;
        eventfd_read(alerts.fd, &count);
        g_autofree char *clicked = g_async_queue_try_pop(alerts.clicks);
        if (!clicked || strlen(clicked) > cap) return 0;
        memcpy(out, clicked, strlen(clicked));
        return (int32_t)strlen(clicked);
    }
    if (op > RESET || key_len > MAX_IDENTIFIER || (key_len && memchr(key, 0, key_len))
        || (op == DISMISS && !key_len)) return FAILED;
    if (op >= DISMISS && !alerts.thread) return OK;
    if (op < DISMISS && g_atomic_int_get(&alerts.queued) >= MAX_ALERTS) return FAILED;
    if (!alerts.thread) {
        if (alerts.fd < 0) alerts.fd = eventfd(0, EFD_NONBLOCK | EFD_CLOEXEC);
        if (alerts.fd < 0) return FAILED;
        alerts.context = g_main_context_new();
        alerts.loop = g_main_loop_new(alerts.context, FALSE);
        alerts.clicks = g_async_queue_new_full(g_free);
        alerts.thread = g_thread_new("atrium-alerts", alert_thread, NULL);
    }
    AlertCommand *cmd = g_new0(AlertCommand, 1);
    cmd->key = key_len ? g_strndup((const char *)key, key_len) : g_strdup("");
    if (op < DISMISS) {
        cmd->title = title_len ? g_strndup((const char *)title, title_len) : g_strdup("Atrium");
        cmd->body = body_len ? g_markup_escape_text((const char *)body, body_len) : g_strdup("");
        cmd->audible = op == AUDIBLE;
    }
    g_atomic_int_inc(&alerts.queued);
    g_main_context_invoke(alerts.context, alert_command, cmd);
    return OK;
#else
    (void)key; (void)key_len; (void)title; (void)title_len; (void)body; (void)body_len; (void)out; (void)cap;
    if (op == 5) return -1;
    return op == 4 ? 0 : UNSUPPORTED;
#endif
}

// Blood 0.0.28 treats set_visible(true) as a no-op on a mapped X11
// window. Request activation of our own top-level through the WM. On a
// bare X server (no WM), raise it and set focus directly.
#if defined(UI_LINUX_HAS_SHELL) && UI_LINUX_HAS_SHELL && __has_include(<xcb/xcb.h>)
#include <xcb/xcb.h>
#include <stdlib.h>
#include <unistd.h>

static xcb_atom_t window_atom(xcb_connection_t *c, const char *name) {
    xcb_intern_atom_reply_t *r = xcb_intern_atom_reply(
        c, xcb_intern_atom(c, 1, (uint16_t)strlen(name), name), NULL);
    xcb_atom_t atom = r ? r->atom : XCB_ATOM_NONE;
    free(r);
    return atom;
}

static int own_window(xcb_connection_t *c, xcb_window_t w, xcb_atom_t pid_atom) {
    xcb_get_property_reply_t *r = xcb_get_property_reply(c,
        xcb_get_property(c, 0, w, pid_atom, XCB_ATOM_CARDINAL, 0, 1), NULL);
    int own = r && r->format == 32 && r->value_len == 1 &&
        *(uint32_t *)xcb_get_property_value(r) == (uint32_t)getpid();
    free(r);
    return own;
}

int32_t atrium_focus_x11(void) {
    int screen = 0;
    xcb_connection_t *c = xcb_connect(NULL, &screen);
    if (!c) return 0;
    int sent = 0;
    if (xcb_connection_has_error(c)) goto done;
    xcb_screen_iterator_t screens = xcb_setup_roots_iterator(xcb_get_setup(c));
    while (screens.rem && screen-- > 0) xcb_screen_next(&screens);
    if (!screens.rem) goto done;
    xcb_window_t root = screens.data->root;
    xcb_atom_t pid = window_atom(c, "_NET_WM_PID");
    if (!pid) goto done;
    xcb_atom_t clients = window_atom(c, "_NET_CLIENT_LIST");
    xcb_atom_t active = window_atom(c, "_NET_ACTIVE_WINDOW");
    xcb_get_property_reply_t *list = clients ? xcb_get_property_reply(c,
        xcb_get_property(c, 0, root, clients, XCB_ATOM_WINDOW, 0, 4096), NULL) : NULL;
    xcb_query_tree_reply_t *tree = NULL;
    xcb_window_t *windows = NULL;
    int count = 0;
    if (list && list->format == 32 && active) {
        windows = xcb_get_property_value(list);
        count = (int)list->value_len;
    } else {
        xcb_get_window_attributes_reply_t *attrs = xcb_get_window_attributes_reply(
            c, xcb_get_window_attributes(c, root), NULL);
        int bare = attrs && !(attrs->all_event_masks & XCB_EVENT_MASK_SUBSTRUCTURE_REDIRECT);
        free(attrs);
        if (bare) tree = xcb_query_tree_reply(c, xcb_query_tree(c, root), NULL);
        if (tree) {
            windows = xcb_query_tree_children(tree);
            count = xcb_query_tree_children_length(tree);
        }
    }
    for (int i = count - 1; i >= 0; --i) {
        xcb_window_t w = windows[i];
        if (!own_window(c, w, pid)) continue;
        if (tree) {
            uint32_t above = XCB_STACK_MODE_ABOVE;
            xcb_configure_window(c, w, XCB_CONFIG_WINDOW_STACK_MODE, &above);
            xcb_set_input_focus(c, XCB_INPUT_FOCUS_PARENT, w, XCB_CURRENT_TIME);
        } else {
            xcb_client_message_event_t event = {
                .response_type = XCB_CLIENT_MESSAGE, .format = 32, .window = w, .type = active,
                .data.data32 = { 1, XCB_CURRENT_TIME, 0, 0, 0 }
            };
            xcb_send_event(c, 0, root, XCB_EVENT_MASK_SUBSTRUCTURE_REDIRECT |
                XCB_EVENT_MASK_SUBSTRUCTURE_NOTIFY, (const char *)&event);
        }
        // Complete a round trip before closing this short-lived connection.
        // On a bare server the focus change must already have taken effect.
        xcb_get_input_focus_reply_t *focus = xcb_get_input_focus_reply(
            c, xcb_get_input_focus(c), NULL);
        sent = focus && (!tree || focus->focus == w);
        free(focus);
        break;
    }
    free(tree);
    free(list);
done:
    xcb_disconnect(c);
    return sent;
}
#else
int32_t atrium_focus_x11(void) { return 0; }
#endif
