// Blood 0.0.28's Linux TlsRoots reads a fixed file and ignores SSL_CERT_FILE.
// Give only the disposable client a private CA bundle. Keep certificate and
// hostname validation and the system files intact.
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdarg.h>
#include <string.h>

int open(const char *path, int flags, ...) {
    mode_t mode = 0;
    if ((flags & O_CREAT) || (flags & O_TMPFILE) == O_TMPFILE) {
        va_list args;
        va_start(args, flags);
        mode = va_arg(args, mode_t);
        va_end(args);
    } else if ((flags & O_ACCMODE) == O_RDONLY &&
               strcmp(path, "/etc/ssl/certs/ca-certificates.crt") == 0) {
        path = FIXTURE_CA;
    }
    return openat(AT_FDCWD, path, flags, mode);
}
