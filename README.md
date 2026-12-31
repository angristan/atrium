<p align="center">
  <img src="docs/logo.png" width="128" height="128" alt="Atrium logo" />
</p>

<h1 align="center">Atrium</h1>

<p align="center">
  A native Matrix client for macOS, built on a pure-Blood Matrix SDK.
</p>

<p align="center">
  <a href="#features">Features</a> ·
  <a href="#matrix-feature-coverage">Matrix coverage</a> ·
  <a href="#desktop-client-comparison">Comparison</a> ·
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

Atrium targets the [Matrix v1.20 Desktop profile](https://spec.matrix.org/v1.20/client-server-api/#feature-profiles). [Coverage is incomplete](docs/matrix-coverage.md): Atrium lacks voice calls and outgoing `m.mentions` metadata.

> **Security note:** Blood's `std.crypto` and `pkg/tls` are pre-alpha and unaudited. Keep sensitive conversations off Atrium for now. See [local storage and recovery](#local-storage-and-recovery) for what’s encrypted on disk. The seven-emoji display is a preview; it cannot verify another device.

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

- **Offline messaging**: Open a saved account’s history and drafts without waiting for the homeserver. Queue messages offline and resume attachment sends from their saved media URIs. [Delivery and history](#delivery-and-history) explains what survives a restart.
- **Native Metal GPU UI**: Native macOS binary with Obsidian Dark and Warm Alabaster Light themes (`⌘⇧L`), spring animations, resizable sidebar and contextual right drawer, and VoiceOver labels.
- **Matrix messaging and E2EE**: Spaces, DMs, Favorites, Low Priority, Invites, Replies, Edits, Redactions, MSC3440 Threads, Typing Indicators, MSC3771 threaded Read Receipts, Authenticated Media with legacy v3 fallback, `bsqlite` local WAL cache, and pure-Blood Olm v1 / Megolm v1 encryption with SSSS recovery key unlock and cross-signing of your own device.
- **Custom Emojis & Stickers (MSC2545)**: Inline custom `<img data-mx-emoticon>` rendering, animated GIF playback, jumbo emoji-only messages, `:shortcode:` composer autocomplete, custom `mxc://` reactions, a multi-pack Emoji & Sticker Picker (`⌘E`), and a built-in Emoji Studio drawer (`⌘⇧E`).
- **Slack-Style Threads**: Dedicated full-width Threads catch-up view (`⌘⇧T`) with `Following`, `Unread`, and `All` filters, per-thread `Mark read`, `Mark all read`, and automatic read clearing when leaving Threads with the window focused.
- **Keyboard-First Desktop UX**: `⌘[` / `⌘]` navigation history, `⌘K` Quick Switcher, `⌘1–9` Space switching, hybrid local + homeserver Search (`⌘F` / `⌘⇧F`), Jump to Date (`⌘G`), Markdown formatting shortcuts in both composers, macOS Keychain session storage, Dock unread badges, and native Communication Notifications with sender avatars.

## Matrix feature coverage

Atrium supports part of the [Matrix v1.20 Desktop profile](https://spec.matrix.org/v1.20/client-server-api/#summary). Here’s where it stands on the 11 required modules. The [coverage tracker](docs/matrix-coverage.md) lists the tests, remaining gaps and all 36 optional modules.

| Required module | Available in Atrium | Still missing or unverified |
| --- | --- | --- |
| Instant messaging | Compose, edit, reply, redact and retry after restart | Fallback rendering for unfamiliar message types |
| Content repository | Upload and download files, including encrypted attachments | Server size limits and authorization failures |
| Direct messaging | Start an encrypted DM and update `m.direct` | Invitee handling of `is_direct` |
| Ignoring users | Filter ignored senders and unignore in Settings | Ignore action |
| Presence | See DM status dots | Set a status and display last activity |
| Receipts | Public, private and threaded read receipts | Cross-device read positions |
| Typing notifications | Separate controls for sending and showing typing | Refresh and stop behavior across room switches |
| Room upgrades | The SDK records the replacement room | Follow an upgrade in the UI |
| Room history visibility | The homeserver controls history access | Interpret and display visibility rules |
| User and room mentions | Render `matrix.to` links | Send structured `m.mentions` |
| Voice over IP | — | Call signalling and call UI |

### Desktop client comparison

| Feature | Atrium | [Element Desktop][element] | [Nheko][nheko] |
| --- | --- | --- | --- |
| Desktop platforms | macOS 15+ on Apple Silicon | Windows, macOS, Linux (Electron) | Windows, macOS, Linux ([packages][nheko-install]) |
| Replies | Quoted preview and thread drawer | [Reply preview][element-reply] and [thread panel][element-thread] | Inline text and media replies |
| Pending messages | Encrypted outbox, restart recovery, retry, edit and discard | [Resend or cancel unsent events][element-resend] | [Per-room pending message cache][nheko-pending] |
| Read receipts | Public or private, including threads | [Grouped receipt avatars][element-receipt] | Read receipts |
| Presence | Status dots for DMs | [Presence and activity labels][element-presence] | Presence and status messages when enabled by the server |
| Stickers | Custom packs, picker and Emoji Studio | [Sticker picker][element-stickers] | Custom stickers and emoji |
| Device verification | Own-device cross-signing; emoji preview only | [Interactive verification with emoji or QR][element-verify] | [Emoji or decimal comparison][nheko-verify] |
| Calls | Unavailable | [Call UI, including Element Call][element-call] | Voice and video, depending on platform |

The comparison describes selected features in the linked source revisions. It doesn’t measure speed or certify compatibility. See [SDK comparison](sdk/matrix/README.md#sdk-comparison) for library choices and [benchmarks](docs/benchmarks.md) for measurements of Atrium’s SDK.

[element]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/desktop/README.md
[element-reply]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/components/views/rooms/ReplyPreview.tsx
[element-thread]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/components/structures/ThreadPanel.tsx
[element-resend]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/Resend.ts#L15-L58
[element-receipt]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/components/views/rooms/ReadReceiptGroup.tsx
[element-presence]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/components/views/rooms/PresenceLabel.tsx
[element-stickers]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/components/views/rooms/Stickerpicker.tsx
[element-verify]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/components/views/right_panel/VerificationPanel.tsx
[element-call]: https://github.com/element-hq/element-web/tree/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/components/views/voip
[nheko]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/README.md#features
[nheko-install]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/README.md#installation
[nheko-pending]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/src/Cache.cpp#L3974-L4012
[nheko-verify]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/src/encryption/DeviceVerificationFlow.cpp#L125-L143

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
│                          protected SQLite, Olm/Megolm E2EE, MSC2545 emotes,
│                          HTML/Markdown codecs). Zero UI or macOS dependencies.
├── app/                   `atrium` package (`atrium.main`): Metal UI, reducer,
│   └── native/            worker actors, media cache, and macOS notification FFI.
├── bench/                 `atrium_bench` package: synthetic Matrix SDK benchmarks
├── assets/                App icon sources (`Atrium.icns`, `Atrium-1024.png`)
├── docs/                  Matrix coverage, benchmarks, logo and demo screenshots
└── scripts/
    ├── test.sh            Tests for local edits or explicit Blood selectors
    ├── test-synapse.py    Optional isolated Synapse scenario (Linux)
    ├── check.sh           Frozen workspace checks, lint and tests
    └── build-app.sh       Development and release builds, bundle assembly and code signing
```

## Delivery and history

- If a send fails, choose **Retry** to reuse the original transaction ID or **Discard** to remove the pending send. For text, **Edit** puts the message back in its composer. Sending the edited version starts a new transaction. Wait for confirmation before replying or reacting to a pending message.
- Atrium saves drafts, active reply targets and queued messages on this device. The outbox covers text, replies, edits, stickers and attachments. Reactions, receipts and other room actions have separate delivery paths.
- A queued message appears immediately. Atrium waits for a successful save and sync before sending. After a network failure it retries once when sync succeeds. A matching sync event can clear the pending message even if the send response was lost.
- Atrium keeps up to 128 MiB of pending file data across rooms. Once it saves the upload result, retrying the message reuses that upload. A crash before the result is saved can repeat the upload. Matrix [transaction IDs](https://spec.matrix.org/v1.20/client-server-api/#transaction-identifiers) apply to the message PUT.
- Leaving a room clears its queued sends. Switching to demo mode keeps the signed-in account on disk. Choose **Return to Live Account** in Settings or the Quick Switcher to resume it.
- Signing out deletes this device’s drafts, outbox, keys and cached files. Quitting immediately still waits for local cleanup. If the homeserver hasn’t confirmed sign-out, Atrium warns you before closing. If you quit again within eight seconds, revoke the session from another device.
- After you join or create a room, you can draft a message while Atrium syncs the room’s encryption settings. Send becomes available when the settings arrive.
- When you leave a room, Atrium waits for the server to confirm before switching rooms. If the request fails, your draft stays available.
- Incoming messages stay unread while the window is in the background. When you return, Atrium catches up if you’re viewing the latest messages.
- Opening a search result outside the local cache requests the surrounding messages. The thread drawer can load earlier replies and retry a failed page.
- Retrying a message moves it below messages that arrived while the send was failing. Sync determines the final order, even when your clock differs from the server’s.
- When a room key arrives or you import a key file, Atrium replaces matching encrypted placeholders in place. You can search the recovered messages and retry failed sends without reloading the room.

### Local storage and recovery

Atrium stores the session and a separate random storage key in macOS Keychain. Each homeserver, user and device combination gets its own directory. The [protected SQLite store](sdk/matrix/secure_store.blood) encrypts message history, room data and sync tokens. [Device keys](app/device_storage.blood), [drafts, pending messages and upload data](app/journal.blood) use the same [authenticated record format](sdk/matrix/vault.blood).

**Before upgrading**, quit older versions and back up your data and recovery keys. Reopen Atrium with your saved session to migrate that device. The first setup may need a network connection to check the device identity. Atrium checks the owner of the previous cache and keys, imports the files, then reopens the protected copy before removing the old Atrium files. If the originals change during import, Atrium stops and leaves both copies for recovery.

Once setup is complete, Atrium opens the saved history and drafts before contacting the homeserver. Sync resumes from the saved position. If the device’s initial key upload failed, Atrium retries the unpublished keys after sync succeeds. A slow profile lookup runs separately so you can keep sending messages.

A password or login-token sign-in creates a new Matrix device and leaves the previous device’s files alone. Those files may still contain plaintext. An access token for an existing device must identify it through `/account/whoami`. The original Crimson database and key files, shared media caches and external backups stay in place. File removal cannot guarantee physical erasure.

- **Can’t sign in:** Check Keychain access, the account directory and available space. If established credentials or files are missing, restore the matching copy. Atrium stops instead of generating replacement keys for an existing device.
- **Retry save:** Check disk space and permissions, then click **Retry save** in the sidebar. If a message still shows **Not sent**, retry the message separately. If saving fails during quit, Atrium keeps the window open. Quitting again within eight seconds can lose unsaved changes.
- **Interrupted sign-out:** If Atrium reports that it couldn’t remove local files, check the permissions on `~/Library/Application Support/Atrium`. An interrupted cleanup can leave an `account-<device hash>.deleting` directory containing opened media. Atrium won’t overwrite that directory or automatically retry its removal.
- **Protection limits:** Ordinary image caches, preferences and files opened for viewing can be readable on disk. Encrypted image downloads cache ciphertext, but opening an attachment or playing a video can create a decrypted copy. Notifications can show message previews. Restoring an older, internally consistent copy of the account can roll back its state.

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

Warm runs on the same machine, with no further edits:

| Command | Median | Runs |
| --- | ---: | ---: |
| `blood --frozen check` | 66 ms | 3 |
| `./scripts/test.sh app/journal_tests.blood` | 1.16 s | 3 |
| `./scripts/test.sh sdk/matrix/secure_store_tests.blood` | 1.01 s | 3 |
| `./scripts/check.sh` | 3.69 s | 5 |

The full check executed 294 tests and reused 102 results. To rerun every test, use `BLOOD_NO_VERDICT_CACHE=1 ./scripts/check.sh`.

### Test against Synapse

The [optional scenario](app/synapse.blood) uses two disposable accounts and three devices. It checks encrypted messages in both directions, transaction replay, key rotation, recovery after time offline, key delivery after a member leaves and single-device sign-out.

For the attachment test, the sender reloads its state from disk after uploading the file and again after sending the event, discarding the send response. The test checks that sync clears the outbox and the recipient can decrypt exactly one copy. These simulated restarts run inside one client process.

The scenario runs separately from `test.sh` and `check.sh`. The regular tests use fixtures and a loopback test server.

On Linux, use a fresh network namespace with only loopback, Python 3 and `synapse_homeserver` on `PATH`. Prepare the locked Blood packages first. For example, on a host with unprivileged user namespaces and `iproute2`:

```sh
unshare --user --map-root-user --net -- sh -ec '
  ip link set lo up
  exec python3 -IB scripts/test-synapse.py
'
```

The [launcher](scripts/test-synapse.py) refuses other interfaces, runs Synapse on `127.0.0.1` and removes the temporary homeserver and client files on exit. Tested with Synapse 1.165.0 and Blood 0.0.28. The scenario uses an in-memory credential provider, local HTTP and a single homeserver. It doesn’t exercise the macOS Keychain, federation or a second client implementation.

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

On Linux the default state and config roots are `~/.local/state` and `~/.config`. If Atrium can’t locate or create the account directory, it stops sign-in. Atrium never falls back to a temporary directory for account data. Live sign-in requires a working credential provider. Linux and Windows currently lack one in the pinned desktop host. Blood 0.0.28 provides [credential storage and notifications on macOS only](https://github.com/anomalyco/blood/blob/c3b7430d145ebedb7248e0b92a86780d14c8c211/pkg/ui/desktop/README.md); its Linux desktop host also lacks file reveal.

## License

MIT License — see [LICENSE](LICENSE).
