# matrix

A [Matrix Client-Server SDK](https://spec.matrix.org/v1.20/client-server-api/) written in [Blood](https://github.com/anomalyco/blood). It runs independently of [Atrium](../../README.md), with no UI or macOS dependencies.

[HTTP API](api.blood) · [Event types](types.blood) · [Formatting](format.blood) · [Emoji packs](emote_registry.blood) · [Store](store.blood) · [Encryption](crypto_megolm.blood)

> **Security:** Blood’s cryptography and TLS libraries are pre-alpha and unaudited. Don’t use this SDK for sensitive conversations.

## Sync

Both examples omit end-to-end encryption. For encrypted sessions, [process `to_device_events` and decrypt the timeline](../../app/worker.blood#L1611-L1655) before [calling `apply_sync`](../../app/worker.blood#L3925-L3939). [Save key changes](../../app/device_storage.blood#L61-L73) before persisting `next_batch`.

Create a store with `matrix.store.MatrixStore.new(session.user_id)`. Set `homeserver` and `access_token` on [`ClientConfig`](api.blood). The first request uses an empty `next_batch`; `apply_sync` sets it for the next one.

```blood
pub fn sync_once(mut store: matrix.store.MatrixStore, client: matrix.api.ClientConfig)
    needs { http.Client } fails { matrix.types.MatrixError } {
    let batch = matrix.sync(client, store.next_batch, 30_000u64, "")?
    store.apply_sync(batch)
}
```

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

[Reuse the writer](../../docs/benchmarks.md#protected-sqlite-writes) across batches. A failed save leaves changes available for retry. Call `writer.reset()` before moving or deleting the database.

The [v3 store](secure_store.blood) encrypts records before they reach SQLite or its write-ahead log. Row counts, positions and ciphertext lengths remain visible. Restoring an older valid database can roll back state undetected.

The v2 store writes plaintext. [Migrate to a new file](../../docs/matrix-store.md#saving-and-reopening) and reopen it before deleting the original.

## Development

From the workspace root with [Blood 0.0.28](https://github.com/anomalyco/blood/releases/tag/v0.0.28):

```sh
blood pkg fetch
blood --frozen check sdk/matrix
blood --frozen lint sdk/matrix
blood --frozen test sdk/matrix
```

[Timeline order](../../docs/matrix-store.md#timeline-order) · [Synapse tests](../../docs/development.md#test-against-synapse) · [Benchmarks](../../docs/benchmarks.md) · [Matrix v1.20 coverage](../../docs/matrix-coverage.md) · [Desktop comparison](../../README.md#desktop-client-comparison)

<a name="matrix-feature-coverage"></a>

## SDK comparison

✓ Yes · ✗ No · ? Unverified · [Sources](../../docs/comparisons.md#sdks)

| Feature                         | matrix (Blood) | matrix-rust-sdk | matrix-js-sdk |
| :------------------------------ | :------------: | :-------------: | :-----------: |
| Classic `/sync`                 |       ✓        |        ✓        |       ✓       |
| Managed sync loop               |       ✗        |        ✓        |       ✓       |
| Create a direct message room    |       ✓        |        ✓        |       ✓       |
| Upload media                    |       ✓        |        ✓        |       ✓       |
| Local echo                      |       ✓        |        ✓        |       ✓       |
| Persistent send queue           |       ✗        |        ✓        |       ✓       |
| Automatic send retries          |       ✗        |        ✓        |       ✓       |
| Threaded read receipts          |       ✓        |        ✓        |       ✓       |
| Private read receipts           |       ✓        |        ✓        |       ✓       |
| Send typing notifications       |       ✓        |        ✓        |       ✓       |
| Check if a user is ignored      |       ✓        |        ✓        |       ✓       |
| Set presence                    |       ✗        |        ✓        |       ✓       |
| Read the replacement room ID    |       ✓        |        ✓        |       ✓       |
| Typed history visibility        |       ✗        |        ✓        |       ✓       |
| Typed `m.mentions`              |       ✗        |        ✓        |       ✓       |
| End-to-end encryption           |       ✓        |        ✓        |       ✓       |
| Matrix secret storage           |       ✗        |        ✓        |       ✓       |
| SAS device verification         |       ✗        |        ✓        |       ✓       |
| QR code device verification     |       ✗        |        ✓        |       ✓       |
| Place a WebRTC voice call       |       ✗        |        ?        |       ✓       |
| SQLite store                    |       ✓        |        ✓        |       ✗       |
| IndexedDB store                 |       ✗        |        ✓        |       ✓       |

The SDK matches [local echoes](../../docs/matrix-store.md#local-echoes) to server events by transaction ID. [Atrium’s outbox](../../app/journal.blood) saves pending sends and retries them.
