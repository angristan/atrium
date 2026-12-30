# Atrium

A native macOS Matrix desktop client written in Blood using Blood's GPU-accelerated `pkg/ui`, `pkg/motion`, `pkg/ui/desktop`, and the standalone `matrix-blood` client library.

## Features

- **Native Metal GPU UI & Liquid Glass**: Native Apple Silicon binary (zero Electron/webview), Obsidian Dark & high-contrast Light themes (`⌘⇧L`), floating frosted-glass room header and pill composer.
- **120 FPS Spring Motion**: Timeline Carry springs on send/append, asymmetric Lead/Trail gliding Space indicator, spring-reflowing Right Contextual Drawer, and tactile reaction pop animations.
- **Full Matrix Compatibility**: Powered by `matrix-blood` (`~/src/personal/matrix-blood`) — CS API v1.11+ with Authenticated Media & legacy v3 fallback, Spaces, DMs, Favorites/Low Priority, Invites, Replies, Edits, Redactions, MSC3440 Threads, Typing Indicators, Read Receipts, `bsqlite` persistence, and pure-Blood Olm v1 / Megolm v1 E2EE.
- **First-Class Custom Emojis & Stickers (MSC2545)**:
  - Inline `<img data-mx-emoticon src="mxc://...">` GPU rendering + 46pt jumbo emoji-only messages.
  - Animated GIF custom emoji & sticker playback (`image.gif_open` + `ui.Window.replace_image`).
  - Live `:shortcode:` frosted-glass composer autocomplete with GPU thumbnails.
  - Custom `mxc://` emoji reactions + Discord/Slack-style Emoji & Sticker Picker (`⌘E`) with a full pack rail across all subscribed packs.
  - Built-in **Emoji Studio** drawer to browse Room/Personal/Subscribed packs and add any emote to your personal pack (`im.ponies.user_emotes`).
- **Power-User Desktop UX**: `⌘K` Omni Quick Switcher, Slack-style full-width All Threads view, Jump to Date, hybrid Local + Server Search Everything, right-click context menus, native `matrix.to` link navigation, video playback, macOS Keychain session storage, Dock unread badges, and avatar-rich Communication Notifications.

## Build & Run

```sh
blood check
blood lint
blood test --all-reaching
./scripts/build-app.sh

# Launch interactive demo workspace
./atrium --demo

# Launch sign-in screen for a live Matrix homeserver
./atrium --login

# Capture an offscreen Metal GPU screenshot
./atrium --demo --screenshot /tmp/atrium.png --frames 4
```
