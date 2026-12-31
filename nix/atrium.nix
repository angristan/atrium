{
  lib,
  blood,
  blood-ui,
  copyDesktopItems,
  dbus,
  fontconfig,
  freetype,
  glib,
  gst_all_1,
  libnice,
  enableVoice ? false,
  harfbuzz,
  libportal,
  libsecret,
  libxcb,
  libxkbcommon,
  makeDesktopItem,
  makeWrapper,
  runCommand,
  runtimeShell,
  unifont,
  wayland,
  wl-clipboard,
  xclip,
  xdg-utils,
}:
let
  inherit (gst_all_1)
    gstreamer
    gst-plugins-base
    gst-plugins-good
    gst-plugins-bad
    ;
  media = [
    gstreamer
    gst-plugins-base
    gst-plugins-bad
  ];
  plugins = lib.makeSearchPath "lib/gstreamer-1.0" (
    map lib.getLib (
      media
      ++ [
        gst-plugins-good
        libnice
      ]
    )
  );
  scanner = "${lib.getLib gstreamer}/libexec/gstreamer-1.0/gst-plugin-scanner";
  # Blood 0.0.28 accepts native headers for external packages only under
  # compiler-owned roots. Drop the copies once stock Clang with buildInputs
  # passes the graphical smoke test: https://github.com/anomalyco/blood/issues/1775
  headers =
    map (pkg: "${lib.getDev pkg}/include") [
      blood-ui
      fontconfig
      freetype
      harfbuzz
      libxcb
      libxkbcommon
      wayland
    ]
    ++ [
      "${lib.getDev dbus}/include/dbus-1.0"
      "${lib.getLib dbus}/lib/dbus-1.0/include"
      "${lib.getDev glib}/include/glib-2.0"
      "${lib.getLib glib}/lib/glib-2.0/include"
      "${lib.getDev libsecret}/include/libsecret-1"
      "${lib.getDev libportal}/include"
    ]
    ++ lib.optionals enableVoice (map (pkg: "${lib.getDev pkg}/include/gstreamer-1.0") media);
  cc = runCommand "atrium-clang" { } ''
    mkdir -p "$out"/{bin,include,lib,lib64}
    ln -s ${blood.cc}/lib/clang "$out/lib/clang"
    ln -s ${blood.cc}/include "$out/lib64/clang"
    for dir in ${lib.escapeShellArgs headers}; do
      cp -RL --no-preserve=mode "$dir/." "$out/include/"
    done
    cat > "$out/bin/clang" <<EOF
    #!${runtimeShell}
    exec ${blood.cc}/bin/clang -isystem "$out/include" \
      -isystem "$out/include/freetype2" -isystem "$out/include/harfbuzz" \
      -DUI_LINUX_HAS_SHELL=1 -DUI_LINUX_HAS_TEXT=1 -DUI_LINUX_HAS_WGPU=1 \
      -DATRIUM_LINUX_DESKTOP=1 "\$@"
    EOF
    chmod +x "$out/bin/clang"
  '';
in
blood.buildBloodPackage {
  pname = "atrium";
  version = "0.1.0";
  entry = "atrium.main";
  src = lib.cleanSourceWith {
    src = ../.;
    filter =
      path: type:
      if type == "directory" then
        lib.elem (baseNameOf path) [
          "app"
          "native"
          "sdk"
          "bench"
        ]
      else
        type == "regular"
        && (
          lib.hasSuffix ".blood" path
          || lib.hasSuffix ".c" path
          || lib.hasSuffix ".h" path
          || lib.hasSuffix ".m" path
          || baseNameOf path == "package.lock"
        );
  };

  nativeBuildInputs = [
    copyDesktopItems
    makeWrapper
  ];
  buildInputs = [
    blood-ui
    dbus
    glib
    libportal
    libsecret
  ]
  ++ lib.optionals enableVoice media;
  env = {
    BLOOD_CC = "${cc}/bin/clang";
    BLOOD_CPU = "generic";
    BLOOD_DIRECT_LD = "0";
    BLOOD_CALLS = "off";
  }
  // lib.optionalAttrs enableVoice {
    GST_PLUGIN_SYSTEM_PATH_1_0 = plugins;
    GST_PLUGIN_SCANNER = scanner;
    ATRIUM_VOICE_LOOPBACK = "1";
    BLOOD_NO_VERDICT_CACHE = "1";
  };

  desktopItems = [
    (makeDesktopItem {
      name = "atrium";
      desktopName = "Atrium";
      genericName = "Matrix Client";
      exec = "atrium --open-uri %u";
      mimeTypes = [ "x-scheme-handler/matrix" ];
      icon = "atrium";
      categories = [
        "Network"
        "InstantMessaging"
        "Chat"
      ];
      startupWMClass = "Atrium";
    })
  ];
  postInstall = ''
    install -Dm644 ${../assets/Atrium-1024.png} "$out/share/icons/hicolor/1024x1024/apps/atrium.png"
    # Blood uses the executable basename for X11 WM_CLASS.
    mkdir -p "$out/libexec"
    mv "$out/bin/atrium" "$out/libexec/atrium"
    makeWrapper "$out/libexec/atrium" "$out/bin/atrium" \
      ${lib.optionalString enableVoice "--set GST_PLUGIN_SYSTEM_PATH_1_0 ${plugins} --set GST_PLUGIN_SCANNER ${scanner}"} \
      --set-default ATRIUM_EMOJI_FONT ${unifont}/share/fonts/opentype/unifont/unifont_upper.otf \
      --set-default ATRIUM_EMOJI_BMP_FONT ${unifont}/share/fonts/opentype/unifont/unifont.otf \
      --suffix PATH : ${
        lib.makeBinPath [
          xdg-utils
          xclip
          wl-clipboard
        ]
      }
  '';

  meta = {
    description = "Native Matrix desktop client";
    homepage = "https://github.com/angristan/atrium";
    license = lib.licenses.mit;
    platforms = [ "x86_64-linux" ];
  };
}
