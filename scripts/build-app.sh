#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
APP_DIR="${ROOT_DIR}/Atrium.app"
BIN_PATH="${APP_DIR}/Contents/MacOS/atrium"
RES_DIR="${APP_DIR}/Contents/Resources"

export MACOSX_DEPLOYMENT_TARGET=15.0
cd "$ROOT_DIR"

case "$#:${1:-}" in
    0:|1:--release) mode=--release ;;
    1:--dev) mode=--dev ;;
    *) echo "Usage: $0 [--dev|--release]" >&2; exit 2 ;;
esac
version=$(awk -F'"' '/^[[:space:]]*version:/ {print $2}' app/package.blood)
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "Invalid app package version" >&2; exit 1; }

echo "Building Atrium native Metal binary (${mode#--})..."
blood --frozen build atrium.main "$mode" -o "${ROOT_DIR}/atrium"

echo "Assembling ${APP_DIR}..."
rm -rf "$APP_DIR"
mkdir -p "${APP_DIR}/Contents/MacOS" "$RES_DIR"
cp "${ROOT_DIR}/atrium" "$BIN_PATH"
chmod +x "$BIN_PATH"
cp "${ROOT_DIR}/assets/Atrium.icns" "${RES_DIR}/Atrium.icns"

cat > "${APP_DIR}/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleDevelopmentRegion</key>
    <string>en</string>
    <key>CFBundleDisplayName</key>
    <string>Atrium</string>
    <key>CFBundleExecutable</key>
    <string>atrium</string>
    <key>CFBundleIconFile</key>
    <string>Atrium</string>
    <key>CFBundleIdentifier</key>
    <string>dev.atrium.matrix</string>
    <key>CFBundleInfoDictionaryVersion</key>
    <string>6.0</string>
    <key>CFBundleName</key>
    <string>Atrium</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleShortVersionString</key>
    <string>$version</string>
    <key>CFBundleVersion</key>
    <string>1</string>
    <key>LSMinimumSystemVersion</key>
    <string>15.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>NSSupportsAutomaticGraphicsSwitching</key>
    <true/>
    <key>NSUserActivityTypes</key>
    <array>
        <string>INSendMessageIntent</string>
    </array>
</dict>
</plist>
PLIST

touch "$APP_DIR"

# Sign with a stable local code-signing identity when available so macOS
# Keychain ACLs match across rebuilds instead of pinning to a per-build cdhash.
SIGN_IDENTITY="${ATRIUM_SIGN_IDENTITY:-}"
if [[ -z "$SIGN_IDENTITY" ]]; then
    SIGN_IDENTITY="$(security find-identity -v -p codesigning 2>/dev/null \
        | awk '/Apple Development:/ { print $2; exit }')"
fi
if [[ -z "$SIGN_IDENTITY" ]]; then
    SIGN_IDENTITY="$(security find-identity -v -p codesigning 2>/dev/null \
        | awk '/^[[:space:]]*[0-9]+\)/ { print $2; exit }')"
fi
if [[ -n "$SIGN_IDENTITY" ]]; then
    echo "Signing ${APP_DIR} with identity ${SIGN_IDENTITY}..."
    codesign --force --deep --sign "$SIGN_IDENTITY" "$APP_DIR"
else
    echo "No code-signing identity found; ad-hoc signing ${APP_DIR}..."
    codesign --force --deep --sign - "$APP_DIR"
fi

# Keep the release checks available on a local Mac without a CI runner.
if [[ $mode == --release ]]; then
    plist="${APP_DIR}/Contents/Info.plist"
    plutil -lint "$plist"
    [[ $(plutil -extract LSMinimumSystemVersion raw "$plist") == "$MACOSX_DEPLOYMENT_TARGET" ]]
    lipo "$BIN_PATH" -verify_arch arm64
    xcrun vtool -arch arm64 -show-build "$BIN_PATH" \
        | awk -v expected="$MACOSX_DEPLOYMENT_TARGET" '$1 == "minos" && $2 == expected { ok = 1 } END { exit !ok }'
fi
codesign --verify --strict --deep "$APP_DIR"

echo "Built ${APP_DIR}"
