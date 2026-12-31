# matrix (Blood Matrix SDK)

A pure-Blood Matrix Client-Server v1.11+ library (`Package { name: "matrix" }`) located in `sdk/matrix/` inside the Atrium workspace. It has no dependency on `app/`, UI packages, or macOS FFI.

> **Security note:** Blood's `std.crypto` and `pkg/tls` are pre-alpha and unaudited. Do not rely on this E2EE implementation for high-risk security workloads until audited.

## Namespaces

- `matrix` — High-level `sync` and `get_messages` helpers.
- `matrix.types` — Matrix ID validators, `MxcUri` (v1.11 authenticated + legacy v3 URLs), event/sync/messages JSON codecs, and MSC2545 custom emoji/sticker pack codecs (`im.ponies.user_emotes`, `im.ponies.room_emotes`, `im.ponies.emote_rooms`).
- `matrix.format` — Safe `org.matrix.custom.html` parser (inline `<img data-mx-emoticon>`, spoilers, `matrix.to` mentions, code blocks, `<mx-reply>` stripping, jumbo emoji detection) and Markdown + `:shortcode:` composer serializer with live autocomplete helpers.
- `matrix.api` — Matrix CS API v3 + Authenticated Media v1.11 HTTP client (`discover_homeserver`, login/logout, `/sync`, messaging, replies, edits, MSC3440 threads, Unicode & custom `mxc://` reactions, stickers, typing, receipts, rooms, media upload/download with v1.11→v3 fallback, E2EE key endpoints).
- `matrix.store` — Incremental `/sync` reducer, `bsqlite` SQLite persistence, timeline & thread aggregator, Space hierarchy organizer, fuzzy room search, and MSC2545 `EmoteRegistry`.
- `matrix.crypto` — Pure-Blood Matrix Canonical JSON + Ed25519 signing, FIPS-197 AES-256-CBC/CTR, Olm v1 (3DH + Double Ratchet), Megolm v1 group sessions, encrypted media attachments, and `CryptoMachine`.

## Development

From the workspace root:

```sh
blood check sdk/matrix
blood lint sdk/matrix
blood test sdk/matrix
```
