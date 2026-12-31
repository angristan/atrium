<p align="center">
  <img src="docs/logo.png" width="128" height="128" alt="Atrium logo" />
</p>

<h1 align="center">Atrium</h1>

<p align="center">
  A native macOS Matrix client and pure-Blood Matrix SDK, rendered directly on Metal.
</p>

<p align="center">
  <a href="#features">Features</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#keyboard-shortcuts">Shortcuts</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#build--run">Build & Run</a> ·
  <a href="sdk/matrix/README.md">Matrix SDK</a>
</p>

<p align="center">
  <img src="docs/screenshots/workspace-dark.png" alt="Atrium workspace in Dark theme" width="100%" />
</p>

Atrium is a native Apple Silicon desktop client for the [Matrix](https://matrix.org) protocol written in [Blood](https://github.com/anomalyco/blood). It renders directly on Metal with `pkg/ui` and `pkg/motion` (no Electron or WebView), backed by an in-repo Matrix SDK with SQLite persistence and pure-Blood Olm/Megolm end-to-end encryption.

Atrium targets the [Matrix v1.20 Desktop profile](https://spec.matrix.org/v1.20/client-server-api/#feature-profiles). Support is incomplete. For example, Atrium lacks voice calls and outgoing `m.mentions` metadata.

> **Security note:** Blood's `std.crypto` and `pkg/tls` are pre-alpha and unaudited. Keep sensitive conversations off Atrium for now. Device keys and room sessions live in local files outside Keychain. After decryption, the SQLite cache stores messages in plain text. The seven-emoji display is a preview; it cannot verify another device.

## Screenshots

| Light Theme | Threads & Right Drawer |
| :---: | :---: |
| ![Light theme workspace](docs/screenshots/workspace-light.png) | ![Thread drawer](docs/screenshots/thread-drawer.png) |

| Emoji & Sticker Picker | Quick Switcher (`⌘K`) |
| :---: | :---: |
| ![Emoji and sticker picker](docs/screenshots/emoji-picker.png) | ![Quick switcher](docs/screenshots/quick-switcher.png) |

| Keyboard Shortcuts (`⌘/`) |
| :---: |
| ![Keyboard shortcuts modal](docs/screenshots/shortcuts.png) |

## Features

- **Native Metal GPU UI**: Native macOS binary with Obsidian Dark and Warm Alabaster Light themes (`⌘⇧L`), spring animations, resizable sidebar and contextual right drawer, and VoiceOver labels.
- **Matrix messaging and E2EE**: Spaces, DMs, Favorites, Low Priority, Invites, Replies, Edits, Redactions, MSC3440 Threads, Typing Indicators, MSC3771 threaded Read Receipts, Authenticated Media with legacy v3 fallback, `bsqlite` local WAL cache, and pure-Blood Olm v1 / Megolm v1 encryption with SSSS recovery key unlock and cross-signing device verification.
- **Custom Emojis & Stickers (MSC2545)**: Inline custom `<img data-mx-emoticon>` rendering, animated GIF playback, jumbo emoji-only messages, `:shortcode:` composer autocomplete, custom `mxc://` reactions, a multi-pack Emoji & Sticker Picker (`⌘E`), and a built-in Emoji Studio drawer (`⌘⇧E`).
- **Slack-Style Threads**: Dedicated full-width Threads catch-up view (`⌘⇧T`) with `Following`, `Unread`, and `All` filters, per-thread `Mark read`, `Mark all read`, and automatic read clearing when leaving Threads with the window focused.
- **Keyboard-First Desktop UX**: `⌘[` / `⌘]` navigation history, `⌘K` Quick Switcher, `⌘1–9` Space switching, hybrid local + homeserver Search (`⌘F` / `⌘⇧F`), Jump to Date (`⌘G`), Markdown formatting shortcuts in both composers, macOS Keychain session storage, Dock unread badges, and native Communication Notifications with sender avatars.

## Keyboard Shortcuts

Press `⌘/` (or `⌘?`) anywhere in the workspace to open the in-app cheat sheet.

| Category | Shortcut | Action |
| --- | --- | --- |
| Navigation | `⌘[` / `⌘]` | Back / Forward across rooms and Threads |
| Navigation | `⌘K` | Quick Switcher (`⌃N` / `⌃P` or arrows to navigate) |
| Navigation | `⌘1`–`⌘9` | Switch Space (`⌘1` Home, `⌘2`–`⌘9` Spaces) |
| Navigation | `⌥↑` / `⌥↓` | Previous / Next Room |
| Navigation | `⌥⇧↑` / `⌥⇧↓` | Previous / Next Unread Room |
| Navigation | `⌘⇧U` | Jump to Next Unread |
| Navigation | `⌘⇧T` | Toggle All Threads |
| Navigation | `⌘G` / `⌘⇧J` | Jump to Date / Jump to Latest |
| Panels & Search | `⌘F` / `⌘⇧F` | Search in Room / Search All Rooms |
| Panels & Search | `⌘⇧D` / `⌘.` | Toggle Sidebar / Toggle Right Drawer |
| Panels & Search | `⌘⇧M` / `⌘⇧P` | Room Members / Pinned Messages |
| Panels & Search | `⌘E` / `⌘⇧E` | Emoji & Sticker Picker / Emoji Studio |
| Formatting | `⌘B` / `⌘I` / `⌘⇧X` | Bold / Italic / Strikethrough |
| Formatting | `⌘⇧C` / `⌘⇧K` | Inline or Block Code / Markdown Link |
| Read State & App | `⌘⇧R` / `⇧Esc` | Mark Room or Threads Read / Mark All Read |
| Read State & App | `⌘N` / `⌘,` / `⌘/` | Create or Join Room / Preferences / Shortcuts |
| Read State & App | `⌘⇧L` / `⌘+` `⌘-` `⌘0` | Toggle Theme / Text Size |

## Architecture

Atrium is a three-package Blood workspace (`workspace.blood`) with a compiler-enforced boundary between Matrix protocol logic and the desktop interface:

```text
atrium/
├── workspace.blood        Workspace manifest and shared capability grants
├── sdk/
│   └── matrix/            `matrix` package: pure Matrix SDK (CS API, store,
│                          SQLite persistence, Olm/Megolm E2EE, MSC2545 emotes,
│                          HTML/Markdown codecs). Zero UI or macOS dependencies.
├── app/                   `atrium` package (`atrium.main`): Metal UI, reducer,
│   └── native/            worker actors, media cache, and macOS notification FFI.
├── bench/                 `atrium_bench` package: synthetic Matrix SDK benchmarks
├── assets/                App icon sources (`Atrium.icns`, `Atrium-1024.png`)
├── docs/                  Benchmark results, logo and demo-mode screenshots
└── scripts/
    ├── test.sh            Tests for local edits or explicit Blood selectors
    ├── check.sh           Frozen workspace checks, lint and tests
    └── build-app.sh       Development and release builds, bundle assembly and code signing
```

## Delivery and history

- If a send fails, choose **Retry** to reuse the original transaction ID or **Discard** to remove the pending send. For text, **Edit** puts the message back in its composer. Sending the edited version starts a new transaction. Wait for confirmation before replying or reacting to a pending message.
- Pending sends live in memory. Quitting, signing out or leaving the room clears them. Atrium retains up to 128 MiB of pending file data across rooms. Once the server returns a media URI, retrying the message reuses the upload.
- After you join or create a room, you can draft a message while Atrium syncs the room’s encryption settings. Send becomes available when the settings arrive.
- When you leave a room, Atrium waits for the server to confirm before switching rooms. If the request fails, your draft stays available.
- Incoming messages stay unread while the window is in the background. When you return, Atrium catches up if you’re viewing the latest messages.
- Opening a search result outside the local cache requests the surrounding messages. The thread drawer can load earlier replies and retry a failed page.
- Retrying a message moves it below messages that arrived while the send was failing. Sync determines the final order, even when your clock differs from the server’s.
- When a room key arrives or you import a key file, Atrium replaces matching encrypted placeholders in place. You can search the recovered messages and retry failed sends without reloading the room.

## Build & Run

### Requirements

- macOS 15+ on Apple Silicon (arm64) for the desktop app, or Linux x86-64 for headless development
- Clang 16+ (Xcode Command Line Tools on macOS) and Git
- [Blood 0.0.28](https://github.com/anomalyco/blood/releases/tag/v0.0.28) on `PATH`

### Local development

Run `blood pkg fetch` from the workspace root after checkout or a lockfile change. After that, checks and tests work offline. The suite uses synthetic data and a loopback homeserver. You don’t need a Matrix account or a GitHub runner.

```sh
blood --frozen check                       # Type-check all three packages
./scripts/test.sh                          # Test local edits
./scripts/test.sh app/dispatch_tests.blood -k 'late Megolm'
./scripts/test.sh sdk/matrix/store.blood -k 'bounded message search'
./scripts/test.sh sdk/matrix/store.blood --list
./scripts/test.sh --last                   # Show the previous result without rerunning
./scripts/test.sh --failed                 # Rerun the previous failures
./scripts/check.sh                         # Check, lint and run the entire suite before pushing
```

With no arguments, `test.sh` asks Blood to select tests for staged, unstaged and untracked Blood files. It runs the whole suite if there are no local source edits, Git is unavailable, or changes include manifests, removed sources or native code. Use `./scripts/test.sh --all` to run the full suite explicitly.

Explicit arguments override Git selection. A source file selects sibling tests and direct callers. Add `--all-reaching` to include indirect callers or `--list` to preview the selection. A filter that matches nothing exits with status 2.

For the fastest feedback, keep the same checkout and Blood cache and use `-k` with part of a test name. On the [Linux benchmark machine](docs/benchmarks.md#release-measurements) with four workers, the two `-k` commands above took 1.30 s after editing the test message and 1.48 s after changing the SDK search threshold. These are medians of three edits after warming each command. Selecting a widely used file can take as long as running the full suite.

### Run on macOS

```sh
# Build the development bundle and open the offline demo
./scripts/build-app.sh --dev
open ./Atrium.app --args --demo

# Build, sign and verify the release bundle
./scripts/build-app.sh

# Launch directly on the sign-in screen
./atrium --login

# Capture an offscreen Metal GPU screenshot
./atrium --demo --dark --width 1360 --height 860 --frames 6 --screenshot /tmp/atrium.png
```

### CI

[Linux CI](.github/workflows/ci.yml) runs the full checks in parallel with the release build on pull requests and pushes to `main`. It skips documentation-only changes. Both jobs verify the Blood archive’s SHA-256 digest and fetch locked packages before going offline. They can reuse compiler objects saved by owner pushes to `main`. Pull requests only read the cache. Every test runs again.

[macOS](.github/workflows/macos.yml) runs separately on `main` when the platform integration, build scripts, app icon or package inputs change. It runs the suite and verifies the ad hoc signatures on development and release bundles. It also checks the release’s arm64 architecture and deployment target. The default runner is macOS 26. You can select macOS 15, the minimum deployment target, for a manual run.

Both workflows run on `v*` tags. Use **Run workflow** to check a branch with a cold cache.

See [SDK benchmarks](docs/benchmarks.md) for the release-mode command, fixtures and results.

### Desktop support

macOS 15+ on Apple Silicon is the supported desktop. CI checks that the Linux executable links. Blood can fall back to a headless build, so graphical Linux sessions still need testing. Windows path and wakeup behavior have unit tests. The Windows build and desktop session remain untested. The table shows how Atrium selects desktop services.

| Service | macOS | Linux | Windows |
| --- | --- | --- | --- |
| Account data | `~/Library/Application Support/Atrium` | `$XDG_STATE_HOME/Atrium` | `%LOCALAPPDATA%\Atrium` |
| Preferences | Same directory as account data | `$XDG_CONFIG_HOME/Atrium` | `%APPDATA%\Atrium` |
| Worker wakeup | Unix socket | Unix socket | Poll at most 16 ms apart while idle |
| Attachments | Open or reveal | `xdg-open` for recognized file types | Reveal in Explorer |

On Linux the default state and config roots are `~/.local/state` and `~/.config`. If Atrium can’t locate or create the account directory, it stops sign-in. Atrium never falls back to a temporary directory for account data. Check that the directory is writable: signing in can still succeed if a later database or key write fails. Blood 0.0.28 provides [credential storage and notifications on macOS only](https://github.com/anomalyco/blood/blob/c3b7430d145ebedb7248e0b92a86780d14c8c211/pkg/ui/desktop/README.md); its Linux desktop host also lacks file reveal.

## License

MIT License — see [LICENSE](LICENSE).
