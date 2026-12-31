/* One synchronous desktop operation at a time. Dispatch only this private
 * context: the UI must not re-enter the reducer during a keyring prompt. */
#pragma once
#include <gio/gio.h>

#define ATRIUM_FLATPAK_ID "dev.atrium.matrix"

static inline gboolean atrium_is_flatpak(void) {
    return g_strcmp0(g_getenv("FLATPAK_ID"), ATRIUM_FLATPAK_ID) == 0;
}

typedef struct {
    GMainContext *context;
    GSource *timeout;
    GSource *stop;
    GCancellable *cancel;
    GAsyncResult *result;
} AtriumRequest;

static gboolean atrium_cancel(gpointer data) {
    g_cancellable_cancel(data);
    return G_SOURCE_REMOVE;
}

static AtriumRequest atrium_request(unsigned seconds) {
    AtriumRequest r = {
        .context = g_main_context_new(),
        .timeout = g_timeout_source_new_seconds(seconds),
        .cancel = g_cancellable_new(),
    };
    g_main_context_push_thread_default(r.context);
    g_source_set_callback(r.timeout, atrium_cancel, r.cancel, NULL);
    g_source_attach(r.timeout, r.context);
    return r;
}

static void atrium_ready(GObject *source, GAsyncResult *result, gpointer data) {
    (void)source;
    AtriumRequest *r = data;
    r->result = g_object_ref(result);
}

static GAsyncResult *atrium_wait(AtriumRequest *r) {
    while (!r->result) g_main_context_iteration(r->context, TRUE);
    return g_steal_pointer(&r->result);
}

static void atrium_request_end(AtriumRequest *r) {
    if (r->stop) {
        g_source_destroy(r->stop);
        g_source_unref(r->stop);
    }
    g_source_destroy(r->timeout);
    g_source_unref(r->timeout);
    g_object_unref(r->cancel);
    g_main_context_pop_thread_default(r->context);
    g_main_context_unref(r->context);
}
G_DEFINE_AUTO_CLEANUP_CLEAR_FUNC(AtriumRequest, atrium_request_end)

// Blood checks each optional ELF library against app/package.blood.
#define ATRIUM_LIBRARY(name, lib) \
    static const char name[] __attribute__((used, section(".blood.deplibs"), aligned(1))) = lib
