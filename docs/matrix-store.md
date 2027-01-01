# Matrix store

The [SDK](../sdk/README.md#sync) keeps room state and timelines in `matrix.store.MatrixStore`. The application owns the sync loop, credentials, device keys and pending requests.

## Timeline order

Choose the update method by where the events came from:

| Input | `MatrixStore` method | Effect |
| --- | --- | --- |
| `/sync` | `apply_sync` | Advances `next_batch` and applies current room state and timeline events. |
| `/messages?dir=b` | `prepend_history` | Reverses the page and fills in missing profiles without overwriting current room state. |
| `/context` | `merge_room_page` | Places detached events by timestamp until sync or pagination establishes their order. |
| `/threads` and thread `/relations` | `merge_thread_page` | Updates existing summaries and places replies in server order within a thread. Pass `older: true` for a continuation. |
| Events decrypted with a newly received key | `apply_decrypted_events` | Replaces matching encrypted placeholders in place. |

`merge_room_events` returns only the number of inserted events. A page can redact a cached message, decrypt a placeholder or refresh a bundled edit without inserting anything. Use `merge_room_page` and check `result.changed()` to decide whether to save or redraw.

If the worker and UI have separate stores, forward only the events returned by `apply_decrypted_events`. The worker may have already seen a redaction that the UI missed.

Both SQLite formats retain the IDs of [redacted events](../sdk/redaction_history_tests.blood) when a limited sync replaces the timeline. This keeps older pages from restoring removed messages or edits. Reopening an older cache discards replacement text that has no event ID. The original remains visible until an identifiable edit arrives.

Use `resolved_message(room_id, event_id)` to get one cached message with the same edits, redactions and mentions as the timeline. Check visibility before displaying it. An [explicitly empty replacement](../sdk/replacement_order_tests.blood) clears the previous text. Falling back to the original whenever the body is empty can expose text the sender removed.

For a compact list, [`recent_messages(room_id, limit)`](../sdk/recent.blood) returns summaries of confirmed `m.room.message` events in reverse main timeline order for a joined room. It resolves [confirmed edits across the cache](../sdk/recent_tests.blood) before applying the limit. It skips thread replies, local echoes, detached results, redacted or unreadable events and ignored senders. It neither fetches history nor moves read positions. Both body formats can contain legacy reply quotations. [Split view](../app/split.blood) removes the plain-text fallback and hides spoiler previews.

After a successful redaction request, call `record_redaction(room_id, target_id, redaction_id)` and save the store before waiting for sync. If the store has a matching optimistic redaction, `confirm_local_echo` does this for you. The [restart test](../app/dispatch_tests.blood) covers both messages and reactions.

Track [receipts](../sdk/thread_store_tests.blood) by scope. An unthreaded receipt can cover the whole timeline, `main` covers the main timeline, and a thread root ID covers that thread. Older cache rows that cannot distinguish the first two count as `main`, so reopening a cache cannot silently mark thread replies read.

For preferences that expire on departure, compare `join_stamp(room_id)` only within the same account and room. `None` gives no confirmed join; `Some("")` identifies a legacy joined cache. A [recorded leave and rejoin](../sdk/join_stamp_tests.blood) changes the stamp. Atrium uses it to reject stale [thread mutes](../app/thread_alerts.blood) and [call history](../app/call_history.blood). A fresh leave and rejoin in one continuous incremental timeline can change the stamp. Full state, limited timelines and backfilled history alone cannot establish that transition.

## Sticky events

A [sticky event](https://spec.matrix.org/v1.20/client-server-api/#sticky-events) is a message the homeserver keeps including in relevant syncs for a limited time. **Expiry does not delete the message.** For example, a shared whiteboard could use `{"sticky_key":"pen","x":12,"y":4}` to publish one participant’s cursor.

1. Call `matrix.api.get_versions` for the target homeserver. [`supports_sticky_events`](../sdk/sticky.blood) requires an advertised Matrix v1.20 or later v1 release. An older server could silently ignore the duration.
2. Verify membership and room encryption. Supply the final event type and JSON in `matrix.api.StickySend`. For encrypted rooms, encrypt the content first and send `m.room.encrypted`. The SDK sends those bytes as supplied.
3. `send_sticky_event` returns an event ID. For scheduled delivery, obtain [`delay_limits`](../sdk/delayed.blood) first. `delay_sticky_event` returns a delay ID and the sticky period starts on release. Neither function retries as an ordinary message. See the [request examples](../sdk/sticky_tests.blood).

Pass the receipt time in milliseconds to `store.apply_sync(batch, received_ms)`. Read `store.sticky_events(room_id, event_type, now_ms)` with the same clock. The [in-memory map](../sdk/rtc_store.blood) groups by sender, decrypted type and string `sticky_key` within each joined room. Among competing updates, the latest intended expiry wins, then the lexicographically greatest event ID. A winning event containing only a key can clear a cursor. Your application interprets the content and checks its encryption status.

Local expiry uses the server’s remaining duration at receipt. Decrypting an event later does not extend it. For [key recovery outside sync](../app/rtc_worker_tests.blood), call `advance_sticky_clock(now_ms)` before applying the decrypted batch. Forward the returned cutoff to any second store before delivering the updates. The cutoff never moves backward, so a large forward clock error can suppress otherwise live entries. History and SQLite reloads do not recreate this map.

Each room has separate limits of 256 general keys, 256 pending encrypted events and 256 MatrixRTC bodies. Each raw body is limited to 64 KiB. That permits up to 48 MiB of raw content per room per store, excluding metadata and timeline copies. There is no global byte limit. [`rtc_sessions`](../sdk/rtc_store.blood) can still track memberships beyond the RTC body limit. A full pending queue can miss encrypted updates.

The [map tests](../sdk/sticky_store_tests.blood) cover replacement, expiry, redaction and late keys. Our Synapse 1.165.0 fixture advertises versions through v1.17 with `org.matrix.msc4354` disabled. Stable sticky delivery still needs a compatible homeserver.

## Local echoes

1. Give the event a temporary event ID and a unique transaction ID. Call `add_local_echo` to display it immediately.
2. On a successful PUT, pass the server’s event ID to `confirm_local_echo`. If the response is lost, `apply_sync` can match the transaction ID.
3. On failure, call `mark_local_echo_failed`. To retry, pass the original transaction ID and the new local timestamp to `retry_local_echo`. Reuse that transaction ID for the PUT.

[`TimelineEvent.position`](../sdk/types.blood) distinguishes pending sends (`AwaitingSync`), search results (`Detached`) and replies with a known order only within their thread (`ThreadOrdered`). Once the server supplies the event in `/sync` or `/messages`, its position in that response takes precedence over its timestamp.

See the [timeline tests](../sdk/store_tests.blood) for ordering across retries, redactions and late room keys. [Atrium’s journal](../app/journal.blood) stores the payloads needed to resume sends after a restart.

### Durable text queue

Use [`matrix.outbox.Queue`](../sdk/outbox_queue.blood) for formatted text, replies, thread messages and room or thread drafts. Use one writer, a dedicated protected timeline and a separate queue file for each homeserver, user, device and queue context.

1. Before the first sync, load the queue and its protected timeline together. For a fresh store, create a queue and save it to bind the two. A transaction ID from another device cannot confirm a send.
2. Call `enqueue` with a unique transaction ID. For replies and threads, wait for the parent’s server event ID. Save the queue before dispatch and after changes, including cancellations, retries and acknowledgements.
3. After a successful sync, call `reconcile` to drop sends that reached the server. Call [`matrix.outbox.dispatch`](../sdk/outbox.blood) to select ready entries. Save again before sending so a restart resumes the outstanding transaction ahead of earlier retries in the same room. Stop on a storage error.
4. Check current membership and encryption in each room. The caller encrypts and submits each event, keeps the transaction ID for retries and records the outcome.

The snapshot holds up to 256 sends and 256 drafts, with up to 32 KiB of text per entry and 4 MiB total encoded size. Keep attachments separately. The [queue tests](../sdk/outbox_queue_tests.blood) show the save and recovery sequence.

## Saving and reopening

For a fresh cache, call `matrix.store.save_protected_sqlite(mut store, path, key)?` once. For subsequent writes, keep the same store instance or reload it with `load_protected_sqlite`. Reuse a [protected writer](../sdk/README.md#protected-sqlite-storage) on the task that owns the store. A stale writer must reload before saving again.

The [v3 loader](../sdk/secure_store.blood) checks the authenticated index, room metadata, timeline order and record count before returning any state. If it rejects a database, check the device key, user ID and file. Never fall back to the plaintext reader on error.

To migrate a known v2 database:

1. Stop all writers, then back up the original and its write-ahead log.
2. Call `matrix.store.load_from_sqlite(path, "")`. Stop if `store.me_user_id` is empty or differs from `session.user_id`. Passing the session ID into the loader can [mask a missing owner](../sdk/secure_store_tests.blood#L277-L291).
3. Save to a **new file** with `save_protected_sqlite`. The two formats cannot share a file.
4. Reopen the protected copy with the same user ID and key. Check that the rooms, history and sync token survived before retiring the plaintext copy.

The [storage tests](../sdk/secure_store_tests.blood) cover stale writers, interrupted writes and recovery. The [benchmarks](benchmarks.md#protected-sqlite-writes) compare keeping a writer open with reopening the database on each save.
