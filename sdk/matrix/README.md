# matrix (Blood Matrix SDK)

A pure-Blood library for the Matrix Client-Server API (`Package { name: "matrix" }`) located in `sdk/matrix/` inside the Atrium workspace. It has no dependency on `app/`, UI packages, or macOS FFI.

> **Security note:** Blood's `std.crypto` and `pkg/tls` are pre-alpha and unaudited. Do not rely on this E2EE implementation for high-risk security workloads until audited.

## Namespaces

- `matrix` — High-level `sync` and `get_messages` helpers.
- `matrix.types` — Matrix ID validators, `MxcUri` (v1.11 authenticated + legacy v3 URLs), event/sync/messages JSON codecs, and MSC2545 custom emoji/sticker pack codecs (`im.ponies.user_emotes`, `im.ponies.room_emotes`, `im.ponies.emote_rooms`).
- `matrix.format` — Safe `org.matrix.custom.html` parser (inline `<img data-mx-emoticon>`, spoilers, `matrix.to` mentions, code blocks, `<mx-reply>` stripping, jumbo emoji detection) and Markdown + `:shortcode:` composer serializer with live autocomplete helpers.
- `matrix.api` — Matrix CS API v3 + Authenticated Media v1.11 HTTP client (`discover_homeserver`, login/logout, `/sync`, messaging, replies, edits, MSC3440 threads, Unicode & custom `mxc://` reactions, stickers, typing, receipts, rooms, media upload/download with v1.11→v3 fallback, E2EE key endpoints).
- `matrix.store` — Incremental `/sync` reducer, `bsqlite` SQLite persistence, timeline & thread aggregator, Space hierarchy organizer, fuzzy room search, and MSC2545 `EmoteRegistry`.
- `matrix.crypto` — Pure-Blood Matrix Canonical JSON + Ed25519 signing, FIPS-197 AES-256-CBC/CTR, Olm v1 (3DH + Double Ratchet), Megolm v1 group sessions, encrypted media attachments, and `CryptoMachine`.

## Timeline order and persistence

Use `apply_sync` for the live timeline and `prepend_history` for backward `/messages` pages. Use `merge_room_events` for disconnected `/context` windows and thread replies. It places those events by timestamp until the server supplies their position in the timeline. Historical room state must never replace current membership or permissions.

`merge_room_events` returns the number of inserted events. If you also need to refresh a view or save the cache after a redaction, use `merge_room_page` and check `result.changed()`. A page can redact a cached event without adding any rows.

When a room key arrives, pass the newly decrypted events to `apply_decrypted_events`. It updates matching placeholders in place and returns the events it accepted. If the UI has a separate store, forward only that returned list: the worker may already know about a redaction that the UI missed. `save_incremental_to_sqlite` persists the updated events and room previews, including decrypted text.

Give each outgoing message a temporary event ID and a unique transaction ID before calling `add_local_echo`. Call `confirm_local_echo` with the server ID after a successful PUT. `apply_sync` can also confirm the event by transaction ID. To retry a failed send, call `retry_local_echo` with the original transaction ID and the new local timestamp. Reuse that transaction ID for the PUT.

`TimelineEvent.position` distinguishes sends awaiting sync from detached search and thread results. Consecutive sends keep their relative order while the server returns them in separate syncs. A matching `/sync` or `/messages` event takes precedence over a timestamp-based position.

Existing v2 SQLite caches stay readable. The next save adds a `provisional_order` column to `timeline_events` to track positions across restarts. The SDK stores timeline rows; the desktop app keeps unsent payloads in memory.

## Development

Use the Blood version pinned in `workspace.blood`. From the workspace root:

```sh
blood pkg fetch
blood --frozen check sdk/matrix
blood --frozen lint sdk/matrix
blood --frozen test sdk/matrix
```
