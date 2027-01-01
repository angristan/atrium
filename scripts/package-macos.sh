#!/bin/bash
set -euo pipefail

fail() { echo "$*" >&2; exit 1; }

case $# in
    4) notarize=no ;;
    6) [[ $5 == --notarize ]] || fail "Expected --notarize PROFILE"; notarize=yes ;;
    *) fail "Usage: $0 VERSION BUILD TEAM_ID 'Developer ID Application: NAME (TEAM_ID)' [--notarize PROFILE]" ;;
esac
version=$1
build=$2
team=$3
identity=$4
[[ ${#version} -le 32 && $version =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]] || fail "Expected X.Y.Z"
[[ $build =~ ^[1-9][0-9]{0,3}$ ]] || fail "Expected build 1 through 9999"
[[ $team =~ ^[A-Z0-9]{10}$ ]] || fail "Expected ten-character Team ID"
[[ $identity == "Developer ID Application: "?*" ($team)" && $identity != *[[:cntrl:]]* ]] ||
    fail "Expected the full Developer ID Application name for this team"
if [[ $notarize == yes ]]; then
    [[ $6 =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || fail "Invalid Keychain profile name"
fi
[[ $(uname -s) == Darwin ]] || fail "Requires macOS"

root=$(cd "$(dirname "$0")/.." && pwd)
name="Atrium-$version-$build-arm64"
if [[ $notarize == no ]]; then name="$name-signed-only"; fi
output="$PWD/$name.zip"
[[ ! -e $output && ! -L $output ]] || fail "Output already exists: $output"
work=$(mktemp -d "$PWD/.atrium-release.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
trap 'exit 1' HUP INT TERM

# Check the output volume and POSIX link semantics before signing or submitting.
: > "$work/probe"
link "$work/probe" "$work/probe-link" || fail "Requires link and hard-link support"
mkdir "$work/directory"
if link "$work/probe" "$work/directory" 2>/dev/null; then
    fail "link must reject directory destinations"
fi

# Keep the ordinary build checks and bypass automatic identity selection.
ATRIUM_SIGN_IDENTITY=- "$root/scripts/build-app.sh" --release
app="$work/Atrium.app"
ditto "$root/Atrium.app" "$app"
plist="$app/Contents/Info.plist"
plutil -replace CFBundleShortVersionString -string "$version" "$plist"
plutil -replace CFBundleVersion -string "$build" "$plist"
codesign --force --options runtime --timestamp --sign "$identity" "$app"

# Require Apple's Developer ID intermediate and Application leaf extensions.
requirement="anchor apple generic and identifier \"dev.atrium.matrix\" and
    certificate 1[field.1.2.840.113635.100.6.2.6] exists and
    certificate leaf[field.1.2.840.113635.100.6.1.13] exists and
    certificate leaf[subject.OU] = \"$team\""

verify() {
    local details
    codesign --verify --strict --deep -R "=$requirement" "$1"
    details=$(codesign --display --verbose=4 "$1" 2>&1)
    grep -Fxq "Authority=$identity" <<< "$details" || fail "Unexpected signer"
    grep -Fxq "TeamIdentifier=$team" <<< "$details" || fail "Unexpected team"
    grep -Eq '^CodeDirectory .*flags=.*\(runtime\)' <<< "$details" || fail "Missing hardened runtime"
    grep -Eq '^Timestamp=.+' <<< "$details" || fail "Missing secure timestamp"
}

archive() {
    ditto -c -k --sequesterRsrc --keepParent "$app" "$1"
}

verify "$app"
if [[ $notarize == yes ]]; then
    archive "$work/submission.zip"
    xcrun notarytool submit "$work/submission.zip" --keychain-profile "$6" \
        --wait --output-format plist > "$work/result.plist"
    [[ $(plutil -extract status raw "$work/result.plist") == Accepted ]] ||
        fail "Apple did not accept the submission; check notarytool history"
    xcrun stapler staple "$app"
fi

# ZIPs cannot be stapled. Check a fresh extraction of the bytes we will deliver.
archive "$work/final.zip"
ditto -x -k "$work/final.zip" "$work/check"
checked="$work/check/Atrium.app"
verify "$checked"
plist="$checked/Contents/Info.plist"
[[ $(plutil -extract CFBundleShortVersionString raw "$plist") == "$version" ]] || fail "Wrong version"
[[ $(plutil -extract CFBundleVersion raw "$plist") == "$build" ]] || fail "Wrong build"
if [[ $notarize == yes ]]; then
    xcrun stapler validate "$checked"
    syspolicy_check distribution "$checked"
    spctl --assess --type execute --verbose=4 "$checked"
fi

# Publish atomically at this exact path, even if a directory appeared there.
link "$work/final.zip" "$output"
echo "Verified $output"
