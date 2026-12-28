# Crimson

A native macOS Matrix desktop client written in Blood using Blood's GPU-accelerated `pkg/ui`, `pkg/motion`, `pkg/ui/desktop`, and the standalone `matrix-blood` client library.

## Features

- **Native Metal GPU UI & Liquid Glass**: 4.3 MB native Apple Silicon binary (zero Electron/webview), Obsidian Dark & Warm Alabaster Light themes (`⌘⇧L`), floating frosted-glass room header and pill composer (`frost`, `ui.Glass.Pill`, `ui.GlassRim`).
- **120 FPS Spring Motion**: OpenCode-inspired Timeline Carry springs on send/append, asymmetric Lead/Trail gliding Space indicator, spring-reflowing Right Contextual Drawer, and tactile reaction pop animations.
- **Full Matrix Compatibility**: Powered by `matrix-blood` (`~/src/personal/matrix-blood`) — CS API v1.11+ with Authenticated Media & legacy v3 fallback, Spaces, DMs, Favorites/Low Priority, Invites, Replies, Edits, Redactions, MSC3440 Threads, Typing Indicators, Read Receipts, `bsqlite` persistence, and pure-Blood Olm v1 / Megolm v1 E2EE.
- **First-Class Custom Emojis & Stickers (MSC2545)**:
  - Inline `<img data-mx-emoticon src="mxc://...">` GPU rendering + 46pt jumbo emoji-only messages.
  - Animated GIF custom emoji & sticker playback (`image.gif_open` + `ui.Window.replace_image`).
  - Live `:shortcode:` frosted-glass composer autocomplete with GPU thumbnails.
  - Custom `mxc://` emoji reactions + Discord/Slack-style Custom Emoji & Sticker Picker (`⌘E`).
  - Built-in **Emoji Studio** drawer to browse Room/Personal/Subscribed packs and add any emote to your personal pack (`im.ponies.user_emotes`).
- **Power-User Desktop UX**: `⌘K` Omni Quick Switcher (`pkg/fuzzy`), `pkg/syntax` syntax-highlighted code blocks with Copy button, spoilers, Media Lightbox, macOS Keychain session storage, Dock unread badges, and native notifications.

## Build & Run

```sh
blood check
blood lint
blood test --all-reaching
blood build crimson.main -o ./crimson

# Launch interactive demo workspace (Spaces, threads, code blocks, animated custom emojis & stickers)
./crimson --demo

# Launch sign-in screen for a live Matrix homeserver
./crimson --login

# Capture an offscreen Metal GPU screenshot
./crimson --demo --screenshot /tmp/crimson.png --frames 4
```
