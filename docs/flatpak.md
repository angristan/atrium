# Atrium Flatpak for x86-64 Linux

Voice is disabled in this bundle. The [optional Nix voice package](development.md#optional-linux-voice-calls) uses GStreamer WebRTC and libnice. Keep Flatpak on the default build until its runtime, plugins and audio permissions are independently verified.

Build from the repository root with Nix and the pinned inputs already in
the store, including Flatpak, OSTree and the frozen Blood dependencies:

```sh
nix build --offline --no-link --print-out-paths -f . flatpak --dry-run
bundle=$(nix build --offline --no-link --print-out-paths -f . flatpak)
cp "$bundle" dev.atrium.matrix.flatpak
sha256sum dev.atrium.matrix.flatpak
```

Check the plan before building offline. If it lists missing sources or
bootstrap tools, populate the build cache first. The build uses the same
generic CPU target as `default.nix`. It replaces the Nix interpreter and
library search paths, bundles `wl-paste`, `xclip`, WebGPU, libportal,
libsecret, libXmu and both emoji fonts, and uses the Freedesktop runtime
for system libraries and graphics drivers. End users need no Nix store.

The build fixes both the OSTree commit time and the unsigned delta time.
It imports the resulting bundle into an empty repository, checks the
commit and file integrity, verifies the exported launcher and icon, and
checks the ELF dependencies against the bundled files and the expected
runtime SONAMEs. It also checks relocations using the pinned Nix equivalents
of those system libraries. To repeat the packaging step and compare the output,
run `nix build --offline --no-link --rebuild -f . flatpak`.

## Test a release

Use a clean desktop test account with Flatpak, the x86-64 Freedesktop
26.08 runtime and matching graphics extensions already installed. An
offline bundle contains only the app. You also need a desktop portal
backend and an unlocked Secret Service keyring. Native and Flatpak builds
have separate profiles. When `FLATPAK_ID` is `dev.atrium.matrix`, Atrium
adds `.flatpak` to its Secret Service names. Signing out of one installation
leaves the other installation’s saved session and storage keys in place.

```sh
flatpak info org.freedesktop.Platform//26.08
flatpak install --user --bundle ./dev.atrium.matrix.flatpak
flatpak info --user --show-permissions dev.atrium.matrix
flatpak run --command=sh dev.atrium.matrix -ec '
  getconf GNU_LIBC_VERSION
  for elf in /app/bin/* /app/lib/*.so*; do
    ldd -r "$elf"
  done
  command -v cat  # wl-paste uses cat to forward the selection
  command -v xdg-open
'
flatpak run dev.atrium.matrix
flatpak run dev.atrium.matrix --open-uri 'matrix:r/example:example.org'
```

The pinned WebGPU library requires GLIBC 2.44. Check for missing
libraries, symbol versions or undefined symbols. Test link confirmation,
Wayland and X11 launch, clipboard, notifications,
file selection, and sign-in and restore with a test homeserver. The
offline package checks cannot establish runtime ABI compatibility or
exercise desktop services. Before publishing, verify these checks and
include the bundled components’ license notices and corresponding source
where required, including for the clipboard tools. Distribute the bundle
and its checksum through a trusted channel. The local bundle is unsigned.

Atrium shares the network for Matrix, IPC for X11, Wayland with fallback
X11, and DRI for rendering. It can talk directly to
`org.freedesktop.secrets` (which may expose other unlocked secrets) and
`org.freedesktop.Notifications`. Flatpak grants access to the desktop
portals by default. File selection uses those portals; the package
requests no host filesystem or home directory permission.
