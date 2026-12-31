# Atrium

A native macOS Matrix desktop client written in Blood using Blood's GPU-accelerated `pkg/ui`, `pkg/motion`, `pkg/ui/desktop`, and the workspace `matrix` SDK.

## Architecture

This repository is a two-package Blood workspace (`workspace.blood`) with a compiler-enforced boundary between protocol logic and desktop UI:

- **`sdk/matrix/` (`matrix`)** — Pure Matrix SDK: CS API v1.11+ with Authenticated Media & legacy v3 fallback, Spaces, DMs, Favorites/Low Priority, Invites, Replies, Edits, Redactions, MSC3440 Threads, MSC2545 Custom Emojis/Stickers, Typing Indicators, Read Receipts, `bsqlite` persistence, and pure-Blood Olm v1 / Megolm v1 E2EE. Has zero UI or macOS dependencies.
- **`app/` (`crimson`, entry `crimson.main`)** — Atrium native Metal desktop client: Obsidian Dark & Light themes, 120 FPS spring motion, animated GIF emotes/stickers, `:shortcode:` autocomplete, Emoji Studio, Quick Switcher (`⌘K`), All Threads catch-up, Jump to Date, hybrid Local + Server search, full keyboard navigation (`⌘[` / `⌘]`, `⌘/`), macOS Keychain storage, Dock badges, and native notifications.

## Build & Run

```sh
blood check
blood lint
blood test
./scripts/build-app.sh

# Launch signed macOS app bundle
open ./Atrium.app

# Launch interactive demo workspace
./atrium --demo

# Launch sign-in screen for a live Matrix homeserver
./atrium --login

# Capture an offscreen Metal GPU screenshot
./atrium --demo --screenshot /tmp/atrium.png --frames 4
```
