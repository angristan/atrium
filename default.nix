{
  pkgs ?
    import
      (builtins.fetchTarball {
        url = "https://github.com/NixOS/nixpkgs/archive/4d32be5ef474bfdd57d7074c70e61e1f029b62af.tar.gz";
        sha256 = "sha256-VOpY2+ZkjM73wWLzA8h/wH6K6oCNd0xkPz/pTEQ4uPE=";
      })
      {
        config = { };
        overlays = [ ];
      },
}:
let
  bloodNix = import (builtins.fetchTarball {
    url = "https://codeload.github.com/grisetio/blood-nix/tar.gz/f4be4e1a9e4cd33d650528ee950029fcf42f47b3";
    sha256 = "sha256-9czbcoJ07fh3nOBcK2E16pr87hH6tRq2kDvuRuf8ji4=";
  }) { inherit pkgs; };
  # Reseal the standard library with network access disabled too.
  blood = bloodNix.blood.override {
    callPackage =
      path: args:
      let
        package = pkgs.callPackage path args;
      in
      if baseNameOf path == "unwrapped.nix" then
        package.overrideAttrs {
          BLOOD_OFFLINE = "1";
          preInstall = "export BLOOD_JOBS=$NIX_BUILD_CORES";
        }
      else
        package;
  };
  desktop =
    enableVoice:
    pkgs.callPackage ./nix/atrium.nix {
      inherit blood enableVoice;
      inherit (bloodNix) blood-ui;
    };
in
assert blood.version == "0.0.28";
(desktop false).overrideAttrs (
  final: prev: {
    passthru = prev.passthru // {
      voice = desktop true;
      # Flatpak uses the default build until its media runtime is verified.
      flatpak = pkgs.callPackage ./nix/flatpak.nix { atrium = final.finalPackage; };
      tests.graphics = pkgs.callPackage ./nix/graphics.nix { atrium = final.finalPackage; };
    };
  }
)
