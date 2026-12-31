{
  atrium,
  lib,
  runCommand,
  clang,
  imagemagick,
  flatpak,
  ostree,
  glib,
  glibc,
  pkg-config,
  patchelf,
  unifont,
  wl-clipboard,
  xclip,
  libportal,
  libsecret,
  libxmu,
  wgpu-native,
}:
runCommand "atrium-${atrium.version}.flatpak"
  {
    nativeBuildInputs = [
      (lib.getBin flatpak)
      (lib.getBin ostree)
      (lib.getBin glibc)
      clang
      (lib.getBin imagemagick)
      patchelf
      pkg-config
    ];
    buildInputs = [ glib ];
    allowedReferences = [ ];
    inherit atrium;
    packaging = ../packaging/flatpak;
    license = ../LICENSE;
    emoji = "${unifont}/share/fonts/opentype/unifont/unifont_upper.otf";
    # Blood owns the clipboard selection directly. Only reads need helpers.
    helpers = [
      "${wl-clipboard}/bin/wl-paste"
      "${xclip}/bin/xclip"
    ];
    libraries = [
      "${wgpu-native}/lib/libwgpu_native.so"
      "${libportal}/lib/libportal.so.1"
      "${libsecret}/lib/libsecret-1.so.0"
      "${libxmu}/lib/libXmu.so.6"
    ];
    meta.platforms = [ "x86_64-linux" ];
  }
  ''
    bash "$packaging/build.sh"
  ''
