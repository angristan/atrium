# Sync and search a Matrix room offline

Run the [Blood example](../sdk/getting_started_tests.blood) from the workspace root with Blood 0.0.28. On a fresh checkout, run `blood pkg fetch` once to populate the package cache.

```sh
./scripts/test.sh sdk/getting_started_tests.blood
```

Expect one passing test. The HTTP stub plays the homeserver, so you need no account or network connection. The test saves a message to a temporary SQLite database, finds it after reopening the file, then resumes sync from the saved position.

## Save before accepting a batch

`save_one` handles one successful `/sync` response. It returns `.Continue` on a retry notification so `SyncLoop` can wait and poll again.

```blood
    worker.run(session) { move event =>
        let .Batch(batch) = event else { return .Continue }
        store.apply_sync(batch)
        matrix.store.save_protected_sqlite(mut store, path, key)?
        .Stop
    }?
```

`apply_sync` advances `store.next_batch` in memory. If the save fails, `?` exits before `.Stop` can accept the batch. The loop keeps its previous checkpoint. `save_one` takes ownership of the store, so the caller discards the unsaved changes on failure.

The test first passes a directory as the database path to trigger that failure. Since this is the first batch, it retries with an empty store and a valid file path. After a successful save, `.Stop` accepts `page1` and ends the run.

## Reopen and resume

```blood
let restored = matrix.store.load_protected_sqlite(path, session.user_id, key)?
let hits = restored.search_local_events("compass", .None, 10)
let resumed = matrix.SyncLoop.new(session, restored.next_batch)
```

The search scans all cached rooms for up to ten matches. It finds “Bring a compass” locally. The stub accepts the next request only if it includes `since=page1`.

Use one writer per device cache. The test discards the random key and temporary directory on exit. To reopen across processes, keep the same [storage key](../sdk/README.md#protected-sqlite-storage) in the device credential store. Supply the authenticated session separately.

This example uses an unencrypted room. Protected SQLite encrypts cached records on disk. For encrypted rooms, [process device messages and save key changes](../sdk/README.md#sync) before accepting a batch. Blood’s cryptography and TLS are unaudited. Avoid sensitive conversations.
