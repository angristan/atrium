// OSTree timestamps the delta with wall time even with SOURCE_DATE_EPOCH.
// Replace only the second field of the unsigned static-delta superblock.
// The embedded commit already has the fixed build-export timestamp.
#include <glib.h>
#include <stdio.h>

int main(int argc, char **argv) {
    if (argc != 2) return 1;
    g_autoptr(GMappedFile) file = g_mapped_file_new(argv[1], FALSE, NULL);
    if (!file) return 1;
    const char *data = g_mapped_file_get_contents(file);
    g_autoptr(GVariant) delta = g_variant_ref_sink(g_variant_new_from_data(
        G_VARIANT_TYPE("(a{sv}tayay(a{sv}aya(say)sstayay)aya(uayttay)a(yaytt))"),
        data, g_mapped_file_get_length(file), FALSE, NULL, NULL));
    if (!g_variant_is_normal_form(delta)) return 1;
    g_autoptr(GVariant) stamp = g_variant_get_child_value(delta, 1);
    g_autoptr(GVariant) commit = g_variant_get_child_value(delta, 4);
    g_autoptr(GVariant) epoch = g_variant_get_child_value(commit, 5);
    const char *pos = g_variant_get_data(stamp);
    FILE *out = fopen(argv[1], "r+b");
    if (!out || fseek(out, pos - data, SEEK_SET) ||
        fwrite(g_variant_get_data(epoch), 8, 1, out) != 1) return 1;
    return fclose(out) != 0;
}
