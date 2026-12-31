# matrix (Blood Matrix SDK)

A pure-Blood library for the Matrix Client-Server API (`Package { name: "matrix" }`) located in `sdk/matrix/` inside the Atrium workspace. It has no dependency on `app/`, UI packages, or macOS FFI.

> **Security note:** Blood's `std.crypto` and `pkg/tls` are pre-alpha and unaudited. Keep sensitive conversations off clients that use this implementation until it has been audited.

## Matrix feature coverage

The [v1.20 Desktop profile](https://spec.matrix.org/v1.20/client-server-api/#summary) applies to applications. This table maps its 11 required modules to the building blocks in this SDK. The [coverage tracker](../../docs/matrix-coverage.md) links individual tests and covers 36 optional modules, including E2EE, threads, Spaces and image packs.

| Module | SDK support | Application work or gap |
| --- | --- | --- |
| Instant messaging | Event codecs, HTML and Markdown, timeline aggregation and local echoes | Keep pending payloads and schedule retries |
| Content repository | Upload, authenticated media, thumbnails, legacy fallback and encrypted files | Enforce limits and manage local files |
| Direct messaging | `is_direct` on room creation and `m.direct` from sync | Classify invites and update account data |
| Ignoring users | Filter timelines, typing indicators and local search results | Manage the list and suppress notifications |
| Presence | Apply presence updates to room members | No dedicated manual status API |
| Receipts | Public, private and threaded positions | Choose when a message counts as read |
| Typing notifications | Send typing state and process `m.typing` | Manage refresh and expiry |
| Room upgrades | Parse `m.room.tombstone` and the replacement room ID | Resolve the predecessor and navigate |
| Room history visibility | Generic room state only | Missing typed visibility handling |
| User and room mentions | Parse `matrix.to` links | Missing `m.mentions` metadata |
| Voice over IP | No `m.call.*` signalling | Missing call flow |

## SDK comparison

| Capability | `matrix` (Blood) | [matrix-rust-sdk][rust] | [matrix-js-sdk][js] |
| --- | --- | --- | --- |
| Classic `/sync` | Call `sync`, then `apply_sync` on the store | [Single request, loop, callback or stream][rust-sync] | [`startClient` and sync events][js-sync] |
| Room state | Explicit `MatrixStore` updates and optional [protected SQLite storage](#protected-sqlite-storage) | [SQLite or IndexedDB builders][rust-store] | [`MemoryStore` by default for received events][js-store] |
| Sending | Local echo and transaction reconciliation; the caller owns the queue | [Room send queue with retries and persisted requests][rust-queue] | [Local echo, queueing and retries for network errors and rate limits][js-queue] |
| Attachment delivery | Upload and send APIs; Atrium persists the steps | [Media uploads as dependencies of queued events][rust-media] | [Upload API][js-media] |
| Encryption | Blood Olm and Megolm; Atrium handles secret storage recovery | [Rust crypto library][rust-crypto] | [`initRustCrypto()` with WebAssembly and browser IndexedDB][js-crypto] |
| Interactive verification | No interactive verification flow | [Short authentication strings and optional QR codes][rust-verify] | [Verification requests to existing devices][js-verify] |

These are API and storage choices in the linked revisions. For the user-facing features see the [desktop client comparison](../../README.md#desktop-client-comparison). The [benchmarks](../../docs/benchmarks.md) measure this SDK only.

[rust]: https://github.com/matrix-org/matrix-rust-sdk/tree/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc
[rust-sync]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L3831-L4000
[rust-store]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/builder/mod.rs#L302-L360
[rust-queue]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/send_queue/mod.rs#L21-L54
[rust-media]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/send_queue/mod.rs#L76-L128
[rust-crypto]: https://github.com/matrix-org/matrix-rust-sdk/tree/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-crypto
[rust-verify]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-crypto/src/verification/mod.rs#L18-L48
[js]: https://github.com/matrix-org/matrix-js-sdk/tree/2675f8248baa189c245cf624463ac98398856a5d
[js-sync]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/README.md#L57-L88
[js-store]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/README.md#L102-L112
[js-queue]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/README.md#L145-L163
[js-media]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts
[js-crypto]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/README.md#L319-L347
[js-verify]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/README.md#L407-L415

## Namespaces

- `matrix` — High-level `sync` and `get_messages` helpers.
- `matrix.types` — Matrix ID validators, `MxcUri` (v1.11 authenticated + legacy v3 URLs), event/sync/messages JSON codecs, and MSC2545 custom emoji/sticker pack codecs (`im.ponies.user_emotes`, `im.ponies.room_emotes`, `im.ponies.emote_rooms`).
- `matrix.format` — Safe `org.matrix.custom.html` parser (inline `<img data-mx-emoticon>`, spoilers, `matrix.to` mentions, code blocks, `<mx-reply>` stripping, jumbo emoji detection) and Markdown + `:shortcode:` composer serializer with live autocomplete helpers.
- `matrix.api` — Matrix CS API v3 + Authenticated Media v1.11 HTTP client (`discover_homeserver`, login/logout, `/sync`, messaging, replies, edits, MSC3440 threads, Unicode & custom `mxc://` reactions, stickers, typing, receipts, rooms, media upload/download with v1.11→v3 fallback, E2EE key endpoints).
- `matrix.store` — Incremental `/sync` reducer, `bsqlite` SQLite persistence, timeline & thread aggregator, Space hierarchy organizer, fuzzy room search, and MSC2545 `EmoteRegistry`.
- `matrix.vault` — Authenticated local records using AES-256-GCM and a fresh HKDF-SHA256 key per record.
- `matrix.crypto` — Pure-Blood Matrix Canonical JSON + Ed25519 signing, FIPS-197 AES-256-CBC/CTR, Olm v1 (3DH + Double Ratchet), Megolm v1 group sessions, encrypted media attachments, and `CryptoMachine`.

## Timeline order and persistence

Use `apply_sync` for the live timeline and `prepend_history` for backward `/messages` pages. Use `merge_room_events` for disconnected `/context` windows and thread replies. It places those events by timestamp until the server supplies their position in the timeline. Historical room state must never replace current membership or permissions.

`merge_room_events` returns the number of inserted events. If you also need to refresh a view or save the cache after a redaction, use `merge_room_page` and check `result.changed()`. A page can redact a cached event without adding any rows.

When a room key arrives, pass the newly decrypted events to `apply_decrypted_events`. It updates matching placeholders in place and returns the events it accepted. If the UI has a separate store, forward only that returned list: the worker may already know about a redaction that the UI missed. Both SQLite formats persist those changes.

Give each outgoing message a temporary event ID and a unique transaction ID before calling `add_local_echo`. Call `confirm_local_echo` with the server ID after a successful PUT. `apply_sync` can also confirm the event by transaction ID. To retry a failed send, call `retry_local_echo` with the original transaction ID and the new local timestamp. Reuse that transaction ID for the PUT.

`TimelineEvent.position` distinguishes sends awaiting sync from detached search and thread results. Consecutive sends keep their relative order while the server returns them in separate syncs. A matching `/sync` or `/messages` event takes precedence over a timestamp-based position.

### Protected SQLite storage

For a new device, create a `matrix.vault.Key` from 32 random bytes. Keep those bytes in a credential store, separate from the database. Use the same key and the authenticated Matrix user ID on every reopen. The example below assumes an existing cache and a sequence of sync responses called `updates`.

For a one-time import, call `matrix.store.save_protected_sqlite(mut store, path, key)?`. For a sync loop, keep a `ProtectedWriter` on the task that owns the store. [Reusing the connection](../../docs/benchmarks.md#protected-sqlite-writes) avoids opening, validating and closing the database on every change.

```blood
let store = matrix.store.load_protected_sqlite(path, user_id, key)?
let writer = matrix.store.ProtectedWriter.new()
defer writer.close()
for response in updates {
    store.apply_sync(response)
    writer.save(mut store, path, key)?
}
```

The [v3 store](secure_store.blood) encrypts records before they reach SQLite, including the write-ahead log (WAL). The authenticated index covers room metadata, timeline order and the expected record count on load. The file still exposes row counts, positions and ciphertext lengths. A complete rollback to an older valid database can go undetected.

- Save after applying updates. After the first save, keep the same store instance or reload it. Incremental writes use a transaction and reject stale writers. A failed save keeps unsaved changes available for retry. Call `writer.reset()` before deleting or moving the files.
- The [v2 APIs](store.blood) store plaintext, including decrypted messages. For migration, load a v2 cache with `load_from_sqlite`, verify its owner and save to a **new** file with `save_protected_sqlite`. Reopen the protected file before retiring the original. The APIs reject mixing the two formats in one file.
- The store holds timeline events. The application owns the key lifecycle, credentials, crypto sessions and pending send payloads. Atrium’s [device storage](../../app/device_storage.blood) and [outbox](../../app/journal.blood) show how it coordinates these writes.

## Development

Use the Blood version pinned in `workspace.blood`. From the workspace root:

```sh
blood pkg fetch
blood --frozen check sdk/matrix
blood --frozen lint sdk/matrix
blood --frozen test sdk/matrix
```

For a real homeserver, run the [isolated Synapse scenario](../../README.md#test-against-synapse) from the Atrium workspace. The scenario also exercises the desktop outbox and persistence code.
