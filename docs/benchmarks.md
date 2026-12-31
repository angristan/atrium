# Matrix SDK benchmarks

Run these commands from the workspace root with the Blood version pinned in `workspace.blood`:

```sh
blood pkg fetch
blood --frozen test bench
blood --frozen run --release atrium_bench.main > metrics.jsonl
```

The executable prints 18 JSON lines, one for each operation and room count. It exits with an error if a result count changes during calibration, warmup or measurement. Each report includes `name`, `checksum` (the result count), `stats.median_ns_per_iter` and `stats.p95_ns_per_iter`.

## What the numbers cover

[The fixture](../bench/main.blood) builds an in-memory account with 100, 1,000 or 10,000 rooms. It varies recency, direct messages, tags and unread counts. The first room has 240 events, a member list the size of the account’s room count, 20 thread roots and two replies per root. Every tenth room after that has 24 events. The remaining rooms have two each.

| Operation | Query or result |
| --- | --- |
| Organize sidebar | Group and sort all rooms across tags and direct messages. |
| Find rooms | Fuzzy search for `engprj`, returning up to 30 rooms. |
| Find messages | Search all cached histories for `update 1.`, returning up to 30 matches. |
| Sort room members | List every member of the first room. |
| List active threads | Build a cross-room list of 38, 218 or 2,018 threads. |
| Aggregate timeline | Build 180 visible rows from the same 240 events at every account size. |

These measurements exclude fixture construction, network requests, sync, decryption, SQLite, rendering and input handling. Use them to compare SDK changes on the same machine. They cannot establish UI frame rates or performance on another platform.

## Release measurements

At 10,000 rooms, the median time to find messages fell from 7.076 to 2.080 ms. The search keeps the newest 30 matches as it scans, borrows message text and skips full aggregation in rooms without edits or redactions. This fixture has a match in every room. A different query, longer histories or many edits can change the result.

The [baseline](https://github.com/angristan/atrium/commit/7a4b7126db265ad9434c5dcf3c8501e76e637e6e) and the [optimized SDK](https://github.com/angristan/atrium/commit/eb6d16498ce296394940d1359e930b1647da8956) used identical fixtures and Blood 0.0.28. Both ran on an Intel Core Ultra 7 356H, Linux x86-64, with Clang and LLD 21.1.8. To match the build settings, set these variables before running the commands above:

```sh
export BLOOD_CPU=generic BLOOD_DIRECT_LD=0 BLOOD_CALLS=off BLOOD_JOBS=4
```

Each revision ran three times. Each run calibrated the iteration count, warmed up for three batches, then timed 20 batches per operation. The table shows the median of the three run medians and the median of the three run p95 values, in milliseconds per operation. Each sample averages one batch of iterations. The p95 column describes those samples.

| Operation | Rooms | Before median (ms) | After median (ms) | Before p95 (ms) | After p95 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Organize sidebar | 100 | 0.007 | 0.006 | 0.012 | 0.010 |
| Organize sidebar | 1,000 | 0.116 | 0.101 | 0.117 | 0.102 |
| Organize sidebar | 10,000 | 1.893 | 1.796 | 1.907 | 1.819 |
| Find rooms | 100 | 0.017 | 0.009 | 0.017 | 0.009 |
| Find rooms | 1,000 | 0.175 | 0.078 | 0.177 | 0.079 |
| Find rooms | 10,000 | 2.071 | 0.870 | 2.124 | 0.876 |
| Find messages | 100 | 0.071 | 0.041 | 0.072 | 0.041 |
| Find messages | 1,000 | 0.565 | 0.140 | 0.566 | 0.140 |
| Find messages | 10,000 | 7.076 | 2.080 | 7.163 | 2.169 |
| Sort room members | 100 | 0.011 | 0.004 | 0.011 | 0.005 |
| Sort room members | 1,000 | 0.175 | 0.062 | 0.176 | 0.063 |
| Sort room members | 10,000 | 2.395 | 0.772 | 2.407 | 0.784 |
| List active threads | 100 | 0.038 | 0.024 | 0.039 | 0.024 |
| List active threads | 1,000 | 0.291 | 0.162 | 0.293 | 0.163 |
| List active threads | 10,000 | 3.988 | 2.500 | 4.118 | 2.533 |
| Aggregate timeline | 100 | 0.028 | 0.028 | 0.028 | 0.029 |
| Aggregate timeline | 1,000 | 0.029 | 0.029 | 0.029 | 0.029 |
| Aggregate timeline | 10,000 | 0.029 | 0.029 | 0.029 | 0.029 |

The optimized sidebar’s run medians ranged from 1.775 to 2.073 ms at 10,000 rooms. That range overlaps the baseline. The clearer gain is the reduction in bytes allocated per call.

Timeline aggregation uses the same 240 events at each account size. At 10,000 rooms it took 28.6 microseconds in both revisions. Reserving space for event IDs reduced allocations from 426 to 411 per call. Listing active threads also uses that index, once for each room with replies.

### Allocation counters at 10,000 rooms

Blood reports cumulative heap bytes allocated during one operation. These counters exclude fixture construction and do not measure peak process memory.

| Operation | Before (bytes) | After (bytes) |
| --- | ---: | ---: |
| Organize sidebar | 12,736,720 | 7,009,360 |
| Find rooms | 20,139,080 | 757,056 |
| Find messages | 25,686,496 | 26,016 |
| Sort room members | 5,061,360 | 2,000,024 |
| List active threads | 15,469,072 | 9,023,432 |
| Aggregate timeline | 314,376 | 300,496 |

## Repeated local searches

Use the [history workload](../bench/history.blood) to decide when to call `store.prepare_local_search(.None)`. For a single room, pass `.Some(room_id)` instead.

```sh
blood --frozen run --release atrium_bench.search.main > search.jsonl
```

The five records compare two searches. Each measurement checks the hit count. Before measuring the warm path, the workload checks that the indexed search returns exactly the same results in the same order as the scan.

| Workload | Query | Measurements |
| --- | --- | --- |
| 12,000 decrypted events across 20 rooms, including edits, reactions and thread replies | `deploy` · 60 results | Scan, rebuild index and search, reuse index and search |
| 42,216 events across 10,000 rooms with short and long histories | `update 1.` · 30 results | Scan, reuse index and search |

On the decrypted fixture, one warm query allocated **55,140 bytes** compared with **2,958,632 bytes** for a scan. Building the index and searching once allocated **3,996,412 bytes**. These Blood counters measure cumulative allocations per operation. They exclude fixture creation and decryption. Use `stats.median_ns_per_iter` and `stats.p95_ns_per_iter` to compare latency on your machine.

The [index](../sdk/local_search.blood) stays in memory. It covers up to 131,072 events and 16,384 rooms; the search scans any remaining history. These limits apply to the index. They do not truncate the store.

## Protected SQLite writes

For a sync loop, keep one [`ProtectedWriter`](../sdk/secure_store.blood) open on the task that owns the store. On a timeline with 10,000 events, saving a new message took a median of **2.418 ms** with the retained writer and **17.537 ms** when reopening the database for each change. The retained writer pays a separate cost when the task closes the connection.

Run the [storage benchmark](../bench/cache.blood) from the workspace root on the filesystem you want to measure:

```sh
blood --frozen run --release atrium_bench.cache.main > cache.jsonl
```

Both modes use a fresh database for each sample, the same authenticated records and the same SQLite settings (`journal_mode=WAL`, `synchronous=FULL`, `fullfsync=ON`). Each sample creates a cache, records one read receipt, appends one event, closes the writer and reloads the cache. It checks the room count, sync token, receipt and event position. Timings include encryption and disk flushes, and exclude fixture creation and applying the updates in memory.

| Cache | Operation | Reopen median (ms) | Retain median (ms) | Reopen p95 (ms) | Retain p95 (ms) |
| --- | --- | ---: | ---: | ---: | ---: |
| 1,000 rooms × 1 event | Create | 40.833 | 34.772 | 47.638 | 37.718 |
| | Receipt | 10.122 | 2.109 | 10.587 | 2.388 |
| | Append | 10.234 | 2.128 | 12.159 | 2.343 |
| | Close | Included | 6.421 | Included | 6.998 |
| | Reload | 20.786 | 20.790 | 27.671 | 20.968 |
| 1 room × 10,000 events | Create | 92.047 | 90.559 | 103.503 | 94.658 |
| | Receipt | 17.648 | 2.021 | 19.952 | 2.253 |
| | Append | 17.537 | 2.418 | 21.020 | 2.760 |
| | Close | Included | 3.150 | Included | 3.564 |
| | Reload | 27.604 | 27.996 | 30.389 | 32.310 |

Each run emits 80 JSON lines with nanosecond timings. After one warmup per mode and cache size, the benchmark alternates which mode runs first for 20 pairs. The table reports the median of three run medians and the median of three run p95 values (the 19th of 20 sorted samples). The reopen columns include closing the connection in each write. The retained columns measure the final close separately.

These runs used Btrfs on the [Linux machine and release settings above](#release-measurements). Filesystem, storage hardware and automatic checkpoint frequency affect these numbers. The short runs do not measure sustained write throughput or macOS flush latency.
