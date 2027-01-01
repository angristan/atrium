# matrix

A [Matrix Client-Server SDK](https://spec.matrix.org/v1.20/client-server-api/) written in [Blood](https://github.com/anomalyco/blood). It runs independently of [Atrium](../README.md), with no UI or macOS dependencies.

[HTTP API](api.blood) · [Event types](types.blood) · [Formatting](format.blood) · [Emoji packs](emote_registry.blood) · [Store](store.blood) · [Encryption](crypto_megolm.blood)

> **Security:** Blood’s cryptography and TLS libraries are pre-alpha and unaudited. Don’t use this SDK for sensitive conversations.

[Get started offline: sync a room, reopen the cache and search messages](../docs/sdk-getting-started.md)

For OAuth sessions, save the replacement from [`matrix.api.rotate_oauth`](oauth_tokens.blood) in protected storage before calling `matrix.api.verify_oauth`. Wait for verification before using the bearer for sync or other requests. After a temporary network failure, retry verification with the saved grant.

## Sync

Both examples omit end-to-end encryption. For encrypted sessions, [process `to_device_events` and decrypt the timeline](../app/worker.blood#L1922-L1969) before [calling `apply_sync`](../app/worker.blood#L4983-L5000). [Save key changes](../app/device_storage.blood#L61-L73) before persisting `next_batch`.

Create a store with `matrix.store.MatrixStore.new(session.user_id)`. Set `homeserver` and `access_token` on [`ClientConfig`](api.blood). The first request uses an empty `next_batch`; `apply_sync` sets it for the next one.

```blood
pub fn sync_once(mut store: matrix.store.MatrixStore, client: matrix.api.ClientConfig)
    needs { http.Client } fails { matrix.types.MatrixError } {
    let batch = matrix.sync(client, store.next_batch, 30_000u64, "")?
    store.apply_sync(batch)
}
```

For continuous polling use [`matrix.SyncLoop`](sync_loop.blood). Process and save each batch before returning `.Continue` or `.Stop`. A failed callback leaves that batch available for replay. See the [stop and resume example](../app/synapse.blood) and [retry tests](sync_loop_tests.blood).

For [sticky events](../docs/matrix-store.md#sticky-events), pass the receipt time in milliseconds as the second argument to `apply_sync`. Use the same clock for expiry and late decryption.

To try [Simplified Sliding Sync](../docs/sliding-sync.md), use a separate device. `matrix.api.open_sliding_sync` checks the homeserver’s experimental API. Pages contain partial room state. Keep them separate from `MatrixStore.apply_sync` and save device messages before accepting a page.

## Media downloads

Use [`matrix.api.download_media_to`](media_stream.blood) to receive chunks and cumulative byte counts. `total` is optional. [Stage file writes](media_stream_tests.blood#L143-L174) and commit only after `.Some(progress)`. Discard partial data on cancellation (`.None`) or error.

Blood’s `Client.Reactor` streams as data arrives. `ClientFetch` buffers the response first. Cancellation is cooperative and cannot interrupt blocked I/O. Encrypted attachments still require authentication and decryption before use.

## Protected SQLite storage

Keep a separate [32-byte random key](vault.blood) in each device’s credential store. Reopen the cache with the same key and authenticated user ID. The loop saves each processed sync response in `updates`.

```blood
let key = matrix.vault.Key.from_bytes(key_bytes)?
let store = matrix.store.load_protected_sqlite(path, user_id, key)?
let writer = matrix.store.ProtectedWriter.new()
defer writer.close()
for batch in updates {
    store.apply_sync(batch)
    writer.save(mut store, path, key)?
}
```

[Reuse the writer](../docs/benchmarks.md#protected-sqlite-writes) across batches. A failed save leaves changes available for retry. Call `writer.reset()` before moving or deleting the database.

The [v3 store](secure_store.blood) encrypts records before they reach SQLite or its write-ahead log. Row counts, positions and ciphertext lengths remain visible. Restoring an older valid database can roll back state undetected.

The v2 store writes plaintext. [Migrate to a new file](../docs/matrix-store.md#saving-and-reopening) and reopen it before deleting the original.

For offline text and drafts, use [one protected queue per device](../docs/matrix-store.md#durable-text-queue). To speed up repeated searches of decrypted messages, [prepare the local index](../docs/benchmarks.md#repeated-local-searches).

## Development

From the workspace root with [Blood 0.0.28](https://github.com/anomalyco/blood/releases/tag/v0.0.28):

```sh
blood pkg fetch
blood --frozen check sdk
blood --frozen lint sdk
blood --frozen test sdk
```

[Timeline order](../docs/matrix-store.md#timeline-order) · [Synapse tests](../docs/development.md#test-against-synapse) · [Benchmarks](../docs/benchmarks.md) · [Matrix v1.20 coverage](../docs/matrix-coverage.md)

<a name="matrix-feature-coverage"></a>

## SDK comparison

[Blood: `matrix`](package.blood) · [Rust: `matrix-rust-sdk`](https://github.com/matrix-org/matrix-rust-sdk/tree/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc) · [JS: `matrix-js-sdk`](https://github.com/matrix-org/matrix-js-sdk/tree/2675f8248baa189c245cf624463ac98398856a5d)

✅ Supported · 🧪 Experimental · ❌ No dedicated API · [Sources and options](../docs/comparisons.md)

| [Sign-in and devices][auth]            | Blood | Rust  |  JS   |
| :------------------------------------- | :---: | :---: | :---: |
| Discover a homeserver                  |  ✅   |  ✅   |  ✅   |
| Register an account                    |  ✅   |  ✅   |  ✅   |
| Sign in with a password                |  ✅   |  ✅   |  ✅   |
| Exchange a login token                 |  ✅   |  ✅   |  ✅   |
| Build an SSO redirect URL              |  ✅   |  ✅   |  ✅   |
| OAuth authorization code flow          |  ✅   |  ✅   |  ✅   |
| Refresh an access token                |  ✅   |  ✅   |  ✅   |
| Sign out of the current session        |  ✅   |  ✅   |  ✅   |
| Request an OpenID token                |  ✅   |  ✅   |  ✅   |
| List devices                           |  ✅   |  ✅   |  ✅   |
| Rename a device                        |  ✅   |  ✅   |  ✅   |
| Delete a device                        |  ✅   |  ✅   |  ✅   |

| [Sync and search][sync]                | Blood | Rust  |  JS   |
| :------------------------------------- | :---: | :---: | :---: |
| Classic `/sync`                        |  ✅   |  ✅   |  ✅   |
| Managed sync loop                      |  ✅   |  ✅   |  ✅   |
| Upload a sync filter                   |  ✅   |  ✅   |  ✅   |
| Sliding Sync                           |  🧪   |  ✅   |  🧪   |
| Paginate room history                  |  ✅   |  ✅   |  ✅   |
| Fetch an event by ID                   |  ✅   |  ✅   |  ✅   |
| Load surrounding events                |  ✅   |  ✅   |  ✅   |
| Fetch related events                   |  ✅   |  ✅   |  ✅   |
| Find an event by timestamp             |  ✅   |  ❌   |  ✅   |
| Search messages locally                |  ✅   |  🧪   |  ❌   |
| Search messages on the server          |  ✅   |  ❌   |  ✅   |

| [Rooms and spaces][rooms]              | Blood | Rust  |  JS   |
| :------------------------------------- | :---: | :---: | :---: |
| Search public rooms                    |  ✅   |  ✅   |  ✅   |
| Create a direct message room           |  ✅   |  ✅   |  ✅   |
| Add an alias to an existing room       |  ✅   |  ✅   |  ✅   |
| Send a room state event                |  ✅   |  ✅   |  ✅   |
| List child rooms in a Space            |  ✅   |  ✅   |  ✅   |
| Set room tags                          |  ✅   |  ✅   |  ✅   |
| Read the replacement room ID           |  ✅   |  ✅   |  ✅   |
| Upgrade a room to a new version        |  ✅   |  ❌   |  ✅   |
| Read room history visibility           |  ✅   |  ✅   |  ✅   |

| [Membership and moderation][members]   | Blood | Rust  |  JS   |
| :------------------------------------- | :---: | :---: | :---: |
| Search the user directory              |  ✅   |  ✅   |  ✅   |
| List room members                      |  ✅   |  ✅   |  ✅   |
| Join a room by alias                   |  ✅   |  ✅   |  ✅   |
| Knock to join                          |  ✅   |  ✅   |  ✅   |
| Leave a room                           |  ✅   |  ✅   |  ✅   |
| Forget a room after leaving            |  ✅   |  ✅   |  ✅   |
| Invite by Matrix ID                    |  ✅   |  ✅   |  ✅   |
| Invite by email                        |  ✅   |  ✅   |  ✅   |
| Kick a member                          |  ✅   |  ✅   |  ✅   |
| Ban a user                             |  ✅   |  ✅   |  ✅   |
| Unban a user                           |  ✅   |  ✅   |  ✅   |
| Change a member’s power level          |  ✅   |  ✅   |  ✅   |
| Report an event                        |  ✅   |  ✅   |  ✅   |

| [Messages and calls][messages]         | Blood | Rust  |  JS   |
| :------------------------------------- | :---: | :---: | :---: |
| Convert Markdown to Matrix HTML        |  ✅   |  ✅   |  ❌   |
| Reply to a message                     |  ✅   |  ✅   |  ✅   |
| Reply in a thread                      |  ✅   |  ✅   |  ✅   |
| List thread roots                      |  ✅   |  ✅   |  ✅   |
| Subscribe to a thread                  |  🧪   |  🧪   |  ❌   |
| Edit a message                         |  ✅   |  ✅   |  ✅   |
| Send a reaction                        |  ✅   |  ✅   |  ✅   |
| Redact an event                        |  ✅   |  ✅   |  ✅   |
| Send structured `m.mentions`           |  ✅   |  ✅   |  ✅   |
| Read poll responses                    |  🧪   |  🧪   |  🧪   |
| Schedule a delayed message             |  ✅   |  🧪   |  🧪   |
| Cancel a delayed message               |  ✅   |  🧪   |  🧪   |
| Detect an active MatrixRTC call        |  ✅   |  🧪   |  🧪   |
| Place a VoIP call (`m.call.invite`)    |  ❌   |  ❌   |  ✅   |

| [Receipts and presence][receipts]      | Blood | Rust  |  JS   |
| :------------------------------------- | :---: | :---: | :---: |
| Send typing notifications              |  ✅   |  ✅   |  ✅   |
| Read presence from sync                |  ✅   |  ✅   |  ✅   |
| Set presence                           |  ✅   |  ✅   |  ✅   |
| Send public read receipts              |  ✅   |  ✅   |  ✅   |
| Send private read receipts             |  ✅   |  ✅   |  🧪   |
| Send threaded read receipts            |  ✅   |  ✅   |  ✅   |
| Set the fully read marker              |  ✅   |  ✅   |  ✅   |
| Set the room’s unread flag             |  ✅   |  ✅   |  ✅   |
| Check whether a user is ignored        |  ✅   |  ✅   |  ✅   |
| Update the account’s ignore list       |  ✅   |  ✅   |  ✅   |
| Evaluate push rules                    |  ✅   |  ✅   |  ✅   |
| Register a pusher                      |  ✅   |  ✅   |  ✅   |

| [Media and emoji][media]               | Blood | Rust  |  JS   |
| :------------------------------------- | :---: | :---: | :---: |
| Upload media                           |  ✅   |  ✅   |  ✅   |
| Download authenticated media           |  ✅   |  ✅   |  ❌   |
| Download thumbnails                    |  ✅   |  ✅   |  ❌   |
| Encrypt attachment bytes               |  ✅   |  ✅   |  ❌   |
| Decrypt attachment bytes               |  ✅   |  ✅   |  ❌   |
| Send a sticker                         |  ✅   |  ✅   |  ✅   |
| Expand custom emoji shortcodes         |  ✅   |  ❌   |  ❌   |
| Read `im.ponies.*` emoji packs         |  ✅   |  ❌   |  ❌   |
| Read `m.room.image_pack`               |  ✅   |  ✅   |  ❌   |
| Save `m.recent_emoji` to account data  |  ✅   |  ✅   |  ✅   |

| [Delivery and storage][delivery]       | Blood | Rust  |  JS   |
| :------------------------------------- | :---: | :---: | :---: |
| Local echo                             |  ✅   |  ✅   |  ✅   |
| Match echoes by transaction ID         |  ✅   |  ✅   |  ✅   |
| Retry sends after network errors       |  ✅   |  ✅   |  ✅   |
| Cancel a queued message                |  ✅   |  ✅   |  ✅   |
| Save unsent messages for retry         |  ✅   |  ✅   |  ✅   |
| Resume a send queue after restart      |  ✅   |  ✅   |  ❌   |
| Save room drafts                       |  ✅   |  ✅   |  ❌   |
| SQLite store                           |  ✅   |  ✅   |  ❌   |
| Encrypt SQLite records                 |  ✅   |  ✅   |  ❌   |
| IndexedDB store                        |  ❌   |  ✅   |  ✅   |

| [Encryption and recovery][crypto]      | Blood | Rust  |  JS   |
| :------------------------------------- | :---: | :---: | :---: |
| Encrypt room messages (Megolm)         |  ✅   |  ✅   |  ✅   |
| Send custom Olm to-device events       |  ✅   |  🧪   |  ✅   |
| Set up cross-signing                   |  ✅   |  ✅   |  ✅   |
| Verify a device with SAS               |  ✅   |  ✅   |  ✅   |
| Verify a device by QR code             |  ✅   |  ✅   |  ✅   |
| Matrix secret storage                  |  ✅   |  ✅   |  ✅   |
| Back up room keys to the server        |  ✅   |  ✅   |  ✅   |
| Restore room keys from a backup        |  ✅   |  ✅   |  ✅   |
| Import an encrypted key file           |  ✅   |  ✅   |  ❌   |

SAS and [QR verification](qr_verification.blood) compare devices on one account. The caller handles QR display or scanning. Use [`verify_recovery`](verified_recovery.blood) to authenticate the signing identity with a saved recovery key or passphrase. [`PeerTrust`](peer_trust.blood) records comparisons separately from cross-signing trust.

The SDK can [recover keys](recovery.blood) from secret storage, a downloaded backup or an encrypted export. For [backup-key sharing](../docs/comparisons.md#encryption-and-recovery), save the updated Olm state before sending an approved reply and store the verified key before accepting it.

[auth]: ../docs/comparisons.md#sign-in-and-devices
[sync]: ../docs/comparisons.md#sync-and-search
[rooms]: ../docs/comparisons.md#rooms-and-spaces
[members]: ../docs/comparisons.md#membership-and-moderation
[messages]: ../docs/comparisons.md#messages-and-calls
[receipts]: ../docs/comparisons.md#receipts-and-presence
[media]: ../docs/comparisons.md#media-and-emoji
[delivery]: ../docs/comparisons.md#delivery-and-storage
[crypto]: ../docs/comparisons.md#encryption-and-recovery
