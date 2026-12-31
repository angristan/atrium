{
  atrium,
  lib,
  runCommand,
  python3,
  xdotool,
  xvfb-run,
  weston,
  imagemagick,
  mesa,
  makeFontsConf,
  dejavu_fonts,
  noto-fonts-color-emoji,
}:
runCommand "atrium-graphics"
  {
    nativeBuildInputs = map lib.getBin [
      python3
      xdotool
      xvfb-run
      weston
      imagemagick
    ];
    FONTCONFIG_FILE = makeFontsConf {
      fontDirectories = [
        dejavu_fonts
        noto-fonts-color-emoji
      ];
    };
    VK_DRIVER_FILES = "${mesa}/share/vulkan/icd.d/lvp_icd.x86_64.json";
    LP_NUM_THREADS = "4";
  }
  ''
    python3 -IB ${../scripts/test-graphics.py} ${atrium}/bin/atrium
    touch "$out"
  ''
