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

int32_t atrium_linux_cancel_portal(void) {
#ifdef HAVE_DESKTOP
    G_LOCK(portal_request);
    shutting_down = TRUE;
    g_autoptr(GCancellable) cancel = active ? g_object_ref(active) : NULL;
    G_UNLOCK(portal_request);
    if (cancel) g_cancellable_cancel(cancel);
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

int32_t atrium_linux_notify(const uint8_t *title, uint64_t title_len,
                            const uint8_t *body, uint64_t body_len) {
#ifdef HAVE_DESKTOP
    g_autoptr(GDBusConnection) bus = g_bus_get_sync(G_BUS_TYPE_SESSION, NULL, NULL);
    if (!bus) return UNSUPPORTED;
    g_autofree char *heading = title_len ? g_strndup((const char *)title, title_len) : g_strdup("Atrium");
    g_autofree char *plain = body_len ? g_markup_escape_text((const char *)body, body_len) : g_strdup("");
    GVariantBuilder hints;
    g_variant_builder_init(&hints, G_VARIANT_TYPE_VARDICT);
    g_variant_builder_add(&hints, "{sv}", "desktop-entry", g_variant_new_string("atrium"));
    g_variant_builder_add(&hints, "{sv}", "category", g_variant_new_string("im.received"));
    // The local bus may release its last reference right after this call.
    // Flush the write before dropping it; don't wait for the daemon to reply.
    g_dbus_connection_call(bus, "org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                           "org.freedesktop.Notifications", "Notify",
                           g_variant_new("(susssasa{sv}i)", "Atrium", 0u, "atrium", heading, plain,
                                         NULL, &hints, -1),
                           G_VARIANT_TYPE("(u)"), G_DBUS_CALL_FLAGS_NONE, 3000, NULL, NULL, NULL);
    return g_dbus_connection_flush_sync(bus, NULL, NULL) ? OK : FAILED;
#else
    (void)title; (void)title_len; (void)body; (void)body_len;
    return UNSUPPORTED;
#endif
}
