<p align="center">
  <img src="docs/logo.png" width="128" height="128" alt="Atrium logo" />
</p>

<h1 align="center">Atrium</h1>

<p align="center">
  A native <a href="https://matrix.org">Matrix</a> client for macOS 15+ on Apple Silicon.<br />
  Written in <a href="https://github.com/anomalyco/blood">Blood</a> and rendered with Metal.
</p>

<p align="center">
  <a href="#desktop-client-comparison">Comparison</a> ·
  <a href="#build-and-run">Build</a> ·
  <a href="docs/messaging.md">Delivery and recovery</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#keyboard-shortcuts">Shortcuts</a> ·
  <a href="sdk/matrix/README.md">Matrix SDK</a>
</p>

![Atrium in dark mode](docs/screenshots/workspace-dark.png)

> **Security:** Blood’s cryptography and TLS libraries are pre-alpha and unaudited. Don’t use Atrium for sensitive conversations. The emoji preview in Settings cannot verify another device.

<a name="matrix-feature-coverage"></a>

## Desktop client comparison

✓ Yes · ✗ No · ? Unverified · [Sources](docs/comparisons.md#desktop-clients)

| Feature                         | Atrium | Element Desktop | Nheko |
| :------------------------------ | :----: | :-------------: | :---: |
| macOS                           |   ✓    |        ✓        |   ✓   |
| Linux                           |   ✗    |        ✓        |   ✓   |
| Windows                         |   ✗    |        ✓        |   ✓   |
| Native desktop UI               |   ✓    |        ✗        |   ✓   |
| Direct messages                 |   ✓    |        ✓        |   ✓   |
| End-to-end encrypted messages   |   ✓    |        ✓        |   ✓   |
| Encrypted attachments           |   ✓    |        ✓        |   ✓   |
| Threaded replies                |   ✓    |        ✓        |   ✓   |
| Unread threads across rooms     |   ✓    |        ✓        |   ?   |
| Restore room drafts             |   ✓    |        ✓        |   ?   |
| Encrypt saved drafts            |   ✓    |        ✗        |   ?   |
| Recover unsent text on reload   |   ✓    |        ✓        |   ?   |
| Private read receipts           |   ✓    |        ✓        |   ✓   |
| Typing indicators               |   ✓    |        ✓        |   ✓   |
| Show online status              |   ✓    |        ✓        |   ✓   |
| Send stickers                   |   ✓    |        ✓        |   ✓   |
| Send custom emoji from packs    |   ✓    |        ?        |   ✓   |
| Send `m.mentions`               |   ✗    |        ✓        |   ✓   |
| Ignore a user                   |   ✗    |        ✓        |   ✓   |
| Unignore a user                 |   ✓    |        ✓        |   ✓   |
| Follow a room upgrade           |   ✗    |        ✓        |   ✓   |
| Change room history visibility  |   ✗    |        ✓        |   ✓   |
| Verify a device by emoji        |   ✗    |        ✓        |   ✓   |
| Voice calls                     |   ✗    |        ✓        |   ✓   |

Nheko requires GStreamer for calls and disables them by default on macOS and Windows.

Atrium doesn’t yet meet the [Matrix v1.20 Desktop profile](docs/matrix-coverage.md). The tracker covers all 11 required and 36 optional modules.

## Build and run

Install the Xcode Command Line Tools (Clang 16+) and [Blood 0.0.28](https://github.com/anomalyco/blood/releases/tag/v0.0.28). From the repository root:

```sh
blood pkg fetch
./scripts/build-app.sh --dev
open ./Atrium.app --args --demo
```

Omit `--demo` to sign in or reopen your saved account. Build a release with `./scripts/build-app.sh`.

Before upgrading, back up your data and recovery keys. Reopen your saved session to [migrate the existing device](docs/messaging.md#upgrading). Signing in with a password creates a new device.

## Screenshots

| Light mode | Thread |
| :---: | :---: |
| ![Room in light mode](docs/screenshots/workspace-light.png) | ![Thread beside the room timeline](docs/screenshots/thread-drawer.png) |

| Emoji and stickers | Quick Switcher |
| :---: | :---: |
| ![Emoji and sticker picker](docs/screenshots/emoji-picker.png) | ![Quick Switcher](docs/screenshots/quick-switcher.png) |

## Keyboard shortcuts

| Keys | Action |
| --- | --- |
| `⌘K` | Switch rooms |
| `⌘[` / `⌘]` | Go back / forward |
| `⌘1` / `⌘2`–`⌘9` | Home / switch Spaces |
| `⌥↑` / `⌥↓` | Previous / next room |
| `⌥⇧↑` / `⌥⇧↓` | Previous / next unread room |
| `⌘⇧T` | Show threads across rooms |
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

[Local development](docs/development.md) · [Synapse tests](docs/development.md#test-against-synapse) · [Benchmarks](docs/benchmarks.md) · [MIT license](LICENSE)
