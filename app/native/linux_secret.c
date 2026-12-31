// Secret Service stores binary device keys and the active session. Never send
// either through argv, environment variables, logs or plaintext files.
#include <stdint.h>
#include <string.h>

enum { OK, MISSING, DENIED, UNSUPPORTED, FAILED };
enum { READ, WRITE, DELETE, CANCEL, RESET };

#if defined(ATRIUM_LINUX_DESKTOP) || (__has_include(<libsecret/secret.h>) && \
    __has_include(<gio/gio.h>) && __has_include(<glibconfig.h>))
#define HAVE_SECRET_SERVICE 1
#include <libsecret/secret.h>
#include "linux_glib.h"

ATRIUM_LIBRARY(secret, "secret-1");
ATRIUM_LIBRARY(gio, "gio-2.0");
ATRIUM_LIBRARY(gobject, "gobject-2.0");
ATRIUM_LIBRARY(glib, "glib-2.0");

// Cancellation runs on the request context. No GLib callbacks, joins or
// potentially blocking work run on the thread requesting cancellation.
static gint cancelled;

static gboolean check_cancel(gpointer data) {
    return g_atomic_int_get(&cancelled) ? atrium_cancel(data) : G_SOURCE_CONTINUE;
}

static const SecretSchema schema = {
    .name = "dev.atrium.matrix.Credential",
    .attributes = {
        { "service", SECRET_SCHEMA_ATTRIBUTE_STRING },
        { "account", SECRET_SCHEMA_ATTRIBUTE_STRING },
        { NULL, 0 },
    },
};

// libsecret can report success when the user dismisses a CreateItem or
// Delete prompt. Check the postcondition without asking to unlock again.
// Reuse the original deadline and never retry a possibly committed write.
static int32_t verify_change(AtriumRequest *r, GHashTable *attrs, const uint8_t *input, uint64_t len) {
    g_autoptr(GError) error = NULL;
    SecretSearchFlags flags = SECRET_SEARCH_ALL;
    if (input) flags |= SECRET_SEARCH_LOAD_SECRETS;
    secret_service_search(NULL, &schema, attrs, flags, r->cancel, atrium_ready, r);
    g_autoptr(GAsyncResult) result = atrium_wait(r);
    g_autolist(SecretItem) matches = secret_service_search_finish(NULL, result, &error);
    if (error || (matches && matches->next)) return FAILED;
    if (!input) return matches ? FAILED : OK;
    if (!matches) return FAILED;
    SecretItem *item = matches->data;
    if (secret_item_get_locked(item)) return DENIED;
    g_autoptr(SecretValue) value = secret_item_get_secret(item);
    gsize n = 0;
    const char *bytes = value ? secret_value_get(value, &n) : NULL;
    return bytes && n == len && !memcmp(bytes, input, n) ? OK : FAILED;
}

static int32_t operate(int32_t op, const char *service, const char *account,
                       const uint8_t *input, uint64_t len, uint8_t *out, uint64_t cap, uint64_t *size) {
    g_autoptr(GHashTable) attrs = secret_attributes_build(&schema, "service", service, "account", account, NULL);
    if (!attrs) return FAILED;
    if (g_atomic_int_get(&cancelled)) return FAILED;
    g_auto(AtriumRequest) r = atrium_request(30);
    r.stop = g_timeout_source_new(25);
    g_source_set_callback(r.stop, check_cancel, r.cancel, NULL);
    g_source_attach(r.stop, r.context);
    g_autoptr(GError) error = NULL;
    SecretSearchFlags flags = SECRET_SEARCH_ALL | SECRET_SEARCH_UNLOCK;
    if (op == READ) flags |= SECRET_SEARCH_LOAD_SECRETS;
    secret_service_search(NULL, &schema, attrs, flags, r.cancel, atrium_ready, &r);
    g_autoptr(GAsyncResult) result = atrium_wait(&r);
    g_autolist(SecretItem) matches = secret_service_search_finish(NULL, result, &error);
    if (error || (matches && matches->next)) return FAILED;

    // A dismissed unlock prompt is *not* absence. The high-level password
    // helpers can otherwise skip locked matches, including during sign-out.
    SecretItem *item = matches ? matches->data : NULL;
    if (item && secret_item_get_locked(item)) return DENIED;
    if (!item && op != WRITE) return MISSING;
    if (op == READ) {
        g_autoptr(SecretValue) value = secret_item_get_secret(item);
        if (!value) return FAILED;
        gsize n = 0;
        const char *bytes = secret_value_get(value, &n);
        if (!bytes || n == 0 || n > cap) return FAILED;
        memcpy(out, bytes, n);
        *size = n;
        return OK;
    }
    if (op == DELETE) {
        secret_item_delete(item, r.cancel, atrium_ready, &r);
        g_autoptr(GAsyncResult) deleted = atrium_wait(&r);
        if (!secret_item_delete_finish(item, deleted, &error)) return FAILED;
        return verify_change(&r, attrs, NULL, 0);
    }
    if (op != WRITE || !input || len == 0 || len > 65536) return FAILED;
    g_autoptr(SecretValue) value = secret_value_new((const char *)input, (gssize)len, "application/octet-stream");
    if (item) {
        secret_item_set_secret(item, value, r.cancel, atrium_ready, &r);
        g_autoptr(GAsyncResult) updated = atrium_wait(&r);
        return secret_item_set_secret_finish(item, updated, &error) ? OK : FAILED;
    }
    secret_service_store(NULL, &schema, attrs, SECRET_COLLECTION_DEFAULT, "Atrium", value,
                         r.cancel, atrium_ready, &r);
    g_autoptr(GAsyncResult) stored = atrium_wait(&r);
    if (!secret_service_store_finish(NULL, stored, &error)) return FAILED;
    return verify_change(&r, attrs, input, len);
}
#endif

int32_t atrium_linux_credential(int32_t op, const uint8_t *service, uint64_t service_len,
                               const uint8_t *account, uint64_t account_len,
                               const uint8_t *input, uint64_t len, uint8_t *out, uint64_t cap,
                               uint64_t *size) {
    *size = 0;
#ifdef HAVE_SECRET_SERVICE
    if (op == CANCEL || op == RESET) {
        g_atomic_int_set(&cancelled, op == CANCEL);
        return OK;
    }
    if (service_len == 0 || service_len > 256 || account_len == 0 || account_len > 256 ||
        memchr(service, 0, service_len) || memchr(account, 0, account_len)) return FAILED;
    char svc[257] = {0}, acct[257] = {0};
    memcpy(svc, service, service_len);
    memcpy(acct, account, account_len);
    // Both editions see the desktop keyring but have separate profile locks
    // and device files. A login or logout must only change its own entries.
    if (atrium_is_flatpak()) {
        g_autofree char *scoped = g_strconcat(svc, ".flatpak", NULL);
        return operate(op, scoped, acct, input, len, out, cap, size);
    }
    return operate(op, svc, acct, input, len, out, cap, size);
#else
    (void)op; (void)service; (void)service_len; (void)account; (void)account_len;
    (void)input; (void)len; (void)out; (void)cap;
    return UNSUPPORTED;
#endif
}
