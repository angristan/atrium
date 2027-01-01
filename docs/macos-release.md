# Package Atrium for macOS

Use [`package-macos.sh`](../scripts/package-macos.sh) for an arm64 Developer ID ZIP. For local builds and offline CI, keep using [`build-app.sh`](development.md#macos-builds). **Both packaging commands sign with a private key and contact Apple's timestamp service.** Only `--notarize` submits a ZIP to Apple. Neither command publishes a release.

Use a trusted, clean checkout on an Apple Silicon Mac running macOS 15 or later. Prepare the [build dependencies](../README.md#build-and-run), fetch the locked packages and select a current Xcode installation. You need a valid Developer ID Application certificate with its private key in your Keychain. Use the exact certificate name and the matching ten-character Team ID. No entitlements or hardened runtime exceptions are requested.

Start at the repository root. Replace the example values. Use a three-part numeric version without leading zeros and an increasing integer build number (1–9999). The script rebuilds `atrium` and `Atrium.app` in the checkout, so run one build at a time. It stages the distribution copy and writes the ZIP in the current directory. Use a private local directory outside the checkout with hard-link support.

```sh
package="$PWD/scripts/package-macos.sh"
team=AB12345678
identity="Developer ID Application: Example Company ($team)"
mkdir -p "$HOME/Atrium-releases"
cd "$HOME/Atrium-releases"
```

## Sign for inspection

```sh
"$package" 1.2.0 42 "$team" "$identity"
```

This produces `Atrium-1.2.0-42-arm64-signed-only.zip`. Keep this file local. The script forces ad-hoc signing for the initial build with its arm64 and deployment target checks. It sets the version on a copy, signs with hardened runtime and a secure timestamp, and verifies the signature, certificate chain requirements, bundle ID, signer and team. It repeats verification and checks both version fields after extracting the final ZIP. The checkout's `Atrium.app` remains ad-hoc signed.

## Submit only with release approval

Use an **existing** `notarytool` Keychain profile for the same team. Supply its name only (letters, digits, dots, underscores or hyphens, starting with a letter or digit). This command rebuilds and signs a fresh copy.

```sh
"$package" 1.2.0 42 "$team" "$identity" --notarize example-profile
```

The script waits for Apple's `Accepted` status, staples the ticket to the app and creates a new ZIP. It extracts that ZIP, verifies the app, validates the ticket and runs `syspolicy_check distribution` and `spctl --assess`. Only then does it link the verified archive to `Atrium-1.2.0-42-arm64.zip`. Preserve those bytes for distribution.

The script checks POSIX `link` behavior before the build. If a file or directory appears at the output path during packaging, the final hard link fails without writing inside it. Existing outputs block a rerun. On failure the script removes its temporary directory. If submission was interrupted or rejected, check `xcrun notarytool history --keychain-profile example-profile` with approval before retrying. Cleanup cannot cancel a submission Apple already received.

## Test coverage

`python3 -IB scripts/test-package-macos.py` runs offline with mock tools and temporary fixtures. Native signing, Apple service responses, ticket preservation and Gatekeeper checks remain unverified on macOS. Before shipping, test the exact notarized ZIP on a clean Mac with quarantine intact, including a first launch offline.
