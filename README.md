<p align="center">
  <img src="docs/logo.png" width="128" height="128" alt="Atrium logo" />
</p>

<h1 align="center">Atrium</h1>

<p align="center">
  A native <a href="https://matrix.org">Matrix</a> client for macOS and Linux.<br />
  Written in <a href="https://github.com/anomalyco/blood">Blood</a> and rendered with Metal or Vulkan.
</p>

<p align="center">
  <a href="#build-and-run">Build</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#keyboard-shortcuts">Shortcuts</a> ·
  <a href="docs/messaging.md">Messaging</a> ·
  <a href="docs/recovery.md">Account recovery</a> ·
  <a href="sdk/README.md">Matrix SDK</a>
</p>

![Atrium in dark mode](docs/screenshots/workspace-dark.png)

> **Security:** Blood’s cryptography and TLS libraries are pre-alpha and unaudited. Don’t use Atrium for sensitive conversations. [Comparing device keys](docs/messaging.md#compare-device-keys) checks one device and leaves account trust unchanged.

## Build and run

### Linux x86-64

With Nix and a Vulkan driver, run the demo on Wayland or X11:

```sh
"$(nix build --no-link --print-out-paths -f .)/bin/atrium" --demo
```

For sign-in, unlock your Secret Service keyring. File dialogs and browser login use desktop portals. The optional [voice build](docs/development.md#optional-linux-voice-calls) adds experimental one-to-one calls and voice messages.

[Linux builds and tests](docs/development.md#linux-builds) · [Flatpak](docs/flatpak.md)

### macOS 15+ on Apple Silicon

Install the Xcode Command Line Tools (Clang 16+) and [Blood 0.0.28](https://github.com/anomalyco/blood/releases/tag/v0.0.28). From the repository root:

```sh
blood pkg fetch
./scripts/build-app.sh --dev
open ./Atrium.app --args --demo
```

Build a release with `./scripts/build-app.sh`.

### Sign in

Omit `--demo` to sign in or reopen your saved account. Enter your homeserver’s HTTPS address. You can use a password, browser SSO or OAuth if your provider supports it. [Sign-in and registration](docs/messaging.md#sign-in-and-registration)

In **Settings → Security & E2EE**, [set up recovery](docs/recovery.md), compare your devices by QR or request a backup key from another signed device on your account. Choose **Restore history** separately to import room keys from a shared backup.

Before upgrading, back up your data and recovery keys. Reopen your saved session to [migrate the existing device](docs/messaging.md#upgrading). A fresh password login creates a new device.

## Screenshots

| Light mode | Thread |
| :---: | :---: |
| ![Room in light mode](docs/screenshots/workspace-light.png) | ![Thread beside the room timeline](docs/screenshots/thread-drawer.png) |

| Emoji and stickers | Quick Switcher |
| :---: | :---: |
| ![Emoji and sticker picker](docs/screenshots/emoji-picker.png) | ![Quick Switcher](docs/screenshots/quick-switcher.png) |

## Keyboard shortcuts

On Linux, use `Ctrl` for `⌘`, `Alt` for `⌥` and `Shift` for `⇧`.

| Keys | Action |
| --- | --- |
| `⌘K` / `⌘⇧A` | Switch rooms / find a command |
| `⌘[` / `⌘]` | Go back / forward through rooms and threads |
| `⌘+` / `⌘-` / `⌘0` | Zoom in / out / reset |
| `⌘1` / `⌘2`–`⌘9` | Home / switch Spaces |
| `⌥↑` / `⌥↓` | Previous / next room |
| `⌥⇧↑` / `⌥⇧↓` | Previous / next unread room |
| `⌘⇧T` | Show threads across rooms |
| `⌘⇧G` | Browse [media and files](docs/messaging.md#media-and-files) in this room |
| `F6` / `Shift+F6` | Move between panes, including the open thread |
| `Space` / `⌘C` | Toggle a focused message / copy selected messages |
| `⌘F` / `⌘⇧F` | Search this room / all rooms |
| `⌘G` / `⌘⇧J` | Jump to a date / latest message |
| `⌘E` / `⌘⇧E` | Open the emoji picker / Emoji Studio |
| `⌘⇧L` | Switch themes |
| `⌘/` | Show [all shortcuts](docs/screenshots/shortcuts.png) |

## Development

```sh
./scripts/test.sh    # Tests for local edits
./scripts/check.sh   # Type-check, lint and run the full suite
```

[Local development](docs/development.md) · [Synapse tests](docs/development.md#test-against-synapse) · [Desktop benchmarks](docs/desktop-benchmarks.md) · [SDK benchmarks](docs/benchmarks.md) · [MIT license](LICENSE)

<a name="matrix-feature-coverage"></a>

Atrium doesn’t yet meet the [Matrix v1.20 Desktop profile](docs/matrix-coverage.md).
