#!/usr/bin/env bash
set -euo pipefail

case "$(uname -s)-$(uname -m)" in
    Linux-x86_64)
        platform=linux-x86_64
        sha256=6722f48ec0407017595c0539682077132385607710f1657e3766884a6483365b
        ;;
    Darwin-arm64)
        platform=macos-arm64
        sha256=67037f4b13d6e8eacfd9f320dac2a02f9f6fe393263bed06d02ba281db2d9ee1
        ;;
    *) echo "Unsupported runner" >&2; exit 1 ;;
esac
version=$(sed -nE 's/^[[:space:]]*toolchain: "([0-9.]+)"$/\1/p' workspace.blood)
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
url="https://github.com/anomalyco/blood/releases/download/v$version/blood-$version-$platform.tar.gz"
(
    cd "$RUNNER_TEMP"
    curl --proto '=https' --proto-redir '=https' -fsSL --retry 3 "$url" -o blood.tar.gz
    echo "$sha256  blood.tar.gz" | shasum -a 256 -c -
    mkdir toolchain
    tar -xzf blood.tar.gz -C toolchain
)
echo "$RUNNER_TEMP/toolchain" >> "$GITHUB_PATH"
export PATH="$RUNNER_TEMP/toolchain:$PATH"
export BLOOD_TOOLCHAIN=local BLOOD_CALLS=off BLOOD_JOBS=4
clang --version
blood --version
blood pkg fetch
git diff --exit-code -- package.lock
