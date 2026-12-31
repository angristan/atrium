#!/usr/bin/env bash
# Run by nix/flatpak.nix in an offline Nix sandbox.
# shellcheck disable=SC2154 # Inputs come from runCommand.
set -euo pipefail
export HOME="$TMPDIR/home"
mkdir "$HOME"
id=dev.atrium.matrix
arch=x86_64
branch=stable
ref="app/$id/$arch/$branch"
files=build/files
icon=share/icons/hicolor/512x512/apps
desktop=share/applications/$id.desktop
loader=/lib64/ld-linux-x86-64.so.2

# Keep the Nix wrapper and its PATH out of the sandbox. Flatpak provides
# xdg-open and the runtime's graphics stack, fonts and certificate store.
mkdir -p "$files"/{bin,lib,share/applications}
read -ra bins <<< "$helpers"
read -ra libs <<< "$libraries"
install -m755 "$atrium/libexec/atrium" "${bins[@]}" "$files/bin/"
install -m755 "${libs[@]}" "$files/lib/"
install -Dm644 -t "$files/share/atrium" "$emojiFonts"/{unifont,unifont_upper}.otf
install -Dm644 "$license" "$files/share/licenses/$id/LICENSE"
sed "s/^Icon=atrium$/Icon=$id/" "$atrium/share/applications/atrium.desktop" > "$files/$desktop"
magick "$atrium/share/icons/hicolor/1024x1024/apps/atrium.png" -resize 512x512 -strip icon.png
install -Dm644 icon.png "$files/$icon/$id.png"

runtime=
for elf in "$files"/{bin,lib}/*; do
    runtime="${runtime:+$runtime:}$(patchelf --print-rpath "$elf")"
done
for binary in "$files"/bin/*; do
    patchelf --set-interpreter "$loader" "$binary"
done
for elf in "$files"/{bin,lib}/*; do
    patchelf --set-rpath /app/lib "$elf"
done

cat > build/metadata <<EOF
[Application]
name=$id
runtime=org.freedesktop.Platform/$arch/26.08
sdk=org.freedesktop.Sdk/$arch/26.08
EOF
flatpak build-finish --command=atrium --share=network --share=ipc \
    --socket=wayland --socket=fallback-x11 --device=dri \
    --talk-name=org.freedesktop.secrets --talk-name=org.freedesktop.Notifications \
    --env=ATRIUM_EMOJI_BMP_FONT=/app/share/atrium/unifont.otf \
    --env=ATRIUM_EMOJI_FONT=/app/share/atrium/unifont_upper.otf build

# The icon is a trusted project asset; nested bubblewrap is unavailable
# inside the Nix sandbox. Keep icon validation enabled.
flatpak build-export --disable-sandbox --timestamp=@1700000000 repo build "$branch"
flatpak build-bundle repo "$out" "$id" "$branch"
flags=$(pkg-config --cflags --libs glib-2.0)
read -ra args <<< "$flags"
clang -Wall -Werror "$packaging/stamp.c" "${args[@]}" -o stamp
./stamp "$out"

# Import the finished delta without installing the application or runtime.
ostree init --repo=check --mode=archive
flatpak build-import-bundle check "$out"
ostree --repo=check fsck
test "$(ostree --repo=check rev-parse "$ref")" = "$(ostree --repo=repo rev-parse "$ref")"
ostree --repo=check checkout --user-mode "$ref" contents
cmp build/metadata contents/metadata
cd contents
grep -Fx 'Exec=atrium --open-uri %u' "export/$desktop"
grep -Fx 'MimeType=x-scheme-handler/matrix' "export/$desktop"
grep -Fx "Icon=$id" "export/$desktop"
cmp "export/$icon/$id.png" "files/$icon/$id.png"
test -x files/bin/atrium
# Exercise every relocation against the pinned build equivalents of the
# runtime libraries. Prefer the actual imported copies for bundled SONAMEs.
for binary in files/bin/*; do
    test "$(patchelf --print-interpreter "$binary")" = "$loader"
    LD_LIBRARY_PATH="$PWD/files/lib:$runtime" ldd -r "$binary" > linkage 2>&1
    if grep -E "not found|undefined symbol" linkage; then exit 1; fi
done
for elf in files/{bin,lib}/*; do
    test "$(patchelf --print-rpath "$elf")" = /app/lib
    needed=$(patchelf --print-needed "$elf")
    for lib in $needed; do
        if [[ "$lib" != */* && -f "files/lib/$lib" ]]; then continue; fi
        # The remaining SONAMEs form the contract with Freedesktop 26.08.
        case "$lib" in
            ld-linux-x86-64.so.2|libc.so.6|libgcc_s.so.1|libm.so.6|\
            libX11.so.6|libXext.so.6|libXt.so.6|libxcb.so.1|libxcb-randr.so.0|\
            libwayland-client.so.0|libxkbcommon.so.0|libdbus-1.so.3|\
            libfontconfig.so.1|libfreetype.so.6|libharfbuzz.so.0|\
            libgio-2.0.so.0|libglib-2.0.so.0|libgobject-2.0.so.0|libgnutls.so.30) ;;
            *) echo "Unexpected dependency: $elf needs $lib" >&2; exit 1 ;;
        esac
    done
done
