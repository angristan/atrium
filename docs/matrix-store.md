# Matrix store

The [SDK](../sdk/matrix/README.md#sync) keeps room state and timelines in `matrix.store.MatrixStore`. The application owns the sync loop, credentials, device keys and pending requests.

## Timeline order

Choose the update method by where the events came from:

| Input | `MatrixStore` method | Effect |
| --- | --- | --- |
| `/sync` | `apply_sync` | Advances `next_batch` and applies current room state and timeline events. |
| `/messages?dir=b` | `prepend_history` | Reverses the page and fills in missing profiles without overwriting current room state. |
| `/context` or thread replies | `merge_room_page` | Places events by timestamp until sync or pagination establishes their order. |
| Events decrypted with a newly received key | `apply_decrypted_events` | Replaces matching encrypted placeholders in place. |

`merge_room_events` returns only the number of inserted events. If a redaction changes a cached message, a page can change the timeline without inserting anything. Use `merge_room_page` and check `result.changed()` to decide whether to save or redraw.

If the worker and UI have separate stores, forward only the events returned by `apply_decrypted_events`. The worker may have already seen a redaction that the UI missed.

## Local echoes

1. Give the event a temporary event ID and a unique transaction ID. Call `add_local_echo` to display it immediately.
2. On a successful PUT, pass the server’s event ID to `confirm_local_echo`. If the response is lost, `apply_sync` can match the transaction ID.
3. On failure, call `mark_local_echo_failed`. To retry, pass the original transaction ID and the new local timestamp to `retry_local_echo`. Reuse that transaction ID for the PUT.

[`TimelineEvent.position`](../sdk/matrix/types.blood) distinguishes pending sends (`AwaitingSync`) from search results and thread replies outside the current timeline (`Detached`). Once the server supplies the event in `/sync` or `/messages`, its position in that response takes precedence over its timestamp.

See the [timeline tests](../sdk/matrix/store_tests.blood) for ordering across retries, redactions and late room keys. [Atrium’s journal](../app/journal.blood) stores the payloads needed to resume sends after a restart.

## Saving and reopening

For a fresh cache, call `matrix.store.save_protected_sqlite(mut store, path, key)?` once. For subsequent writes, keep the same store instance or reload it with `load_protected_sqlite`. Reuse a [protected writer](../sdk/matrix/README.md#protected-sqlite-storage) on the task that owns the store. A stale writer must reload before saving again.

The [v3 loader](../sdk/matrix/secure_store.blood) checks the authenticated index, room metadata, timeline order and record count before returning any state. If it rejects a database, check the device key, user ID and file. Never fall back to the plaintext reader on error.

To migrate a known v2 database:

1. Stop all writers, then back up the original and its write-ahead log.
2. Call `matrix.store.load_from_sqlite(path, "")`. Stop if `store.me_user_id` is empty or differs from `session.user_id`. Passing the session ID into the loader can [mask a missing owner](../sdk/matrix/secure_store_tests.blood#L276-L290).
3. Save to a **new file** with `save_protected_sqlite`. The two formats cannot share a file.
4. Reopen the protected copy with the same user ID and key. Check that the rooms, history and sync token survived before retiring the plaintext copy.

The [storage tests](../sdk/matrix/secure_store_tests.blood) cover stale writers, interrupted writes and recovery. The [benchmarks](benchmarks.md#protected-sqlite-writes) compare keeping a writer open with reopening the database on each save.
