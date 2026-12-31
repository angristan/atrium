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

At 10,000 rooms, the median time to find messages fell from 7.076 to 2.196 ms. The search keeps the newest 30 matches as it scans, borrows message text and skips full aggregation in rooms without edits or redactions. This fixture has a match in every room. A different query, longer histories or many edits can change the result.

The [baseline](https://github.com/angristan/atrium/commit/7a4b7126db265ad9434c5dcf3c8501e76e637e6e) and the [optimized SDK](https://github.com/angristan/atrium/commit/7d38ffc52e8848ca03f5fda696fc74e81c580a69) used identical fixtures and Blood 0.0.28. Both ran on an Intel Core Ultra 7 356H, Linux x86-64, with Clang and LLD 21.1.8. To match the build settings, set these variables before running the commands above:

```sh
export BLOOD_CPU=generic BLOOD_DIRECT_LD=0 BLOOD_CALLS=off BLOOD_JOBS=4
```

Each revision ran three times. Each run calibrated the iteration count, warmed up for three batches, then timed 20 batches per operation. The table shows the median of the three run medians and the median of the three run p95 values, in milliseconds per operation. Each sample averages one batch of iterations. The p95 column describes those samples.

| Operation | Rooms | Before median (ms) | After median (ms) | Before p95 (ms) | After p95 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Organize sidebar | 100 | 0.007 | 0.006 | 0.012 | 0.008 |
| Organize sidebar | 1,000 | 0.116 | 0.104 | 0.117 | 0.105 |
| Organize sidebar | 10,000 | 1.893 | 1.795 | 1.907 | 1.830 |
| Find rooms | 100 | 0.017 | 0.009 | 0.017 | 0.009 |
| Find rooms | 1,000 | 0.175 | 0.079 | 0.177 | 0.080 |
| Find rooms | 10,000 | 2.071 | 0.873 | 2.124 | 0.885 |
| Find messages | 100 | 0.071 | 0.041 | 0.072 | 0.041 |
| Find messages | 1,000 | 0.565 | 0.138 | 0.566 | 0.138 |
| Find messages | 10,000 | 7.076 | 2.196 | 7.163 | 2.336 |
| Sort room members | 100 | 0.011 | 0.004 | 0.011 | 0.004 |
| Sort room members | 1,000 | 0.175 | 0.063 | 0.176 | 0.063 |
| Sort room members | 10,000 | 2.395 | 0.776 | 2.407 | 0.788 |
| List active threads | 100 | 0.038 | 0.028 | 0.039 | 0.028 |
| List active threads | 1,000 | 0.291 | 0.185 | 0.293 | 0.186 |
| List active threads | 10,000 | 3.988 | 2.717 | 4.118 | 2.786 |
| Aggregate timeline | 100 | 0.028 | 0.027 | 0.028 | 0.027 |
| Aggregate timeline | 1,000 | 0.029 | 0.028 | 0.029 | 0.028 |
| Aggregate timeline | 10,000 | 0.029 | 0.028 | 0.029 | 0.028 |

The fastest and slowest run medians for the optimized sidebar at 10,000 rooms were 1.792 and 2.029 ms. That range overlaps the baseline. The clearer gain is the reduction in bytes allocated per call. Timeline aggregation serves as a control: its input stays fixed as the account grows.

### Allocation counters at 10,000 rooms

Blood reports cumulative heap bytes allocated during one operation. These counters exclude fixture construction and do not measure peak process memory.

| Operation | Before (bytes) | After (bytes) |
| --- | ---: | ---: |
| Organize sidebar | 12,736,720 | 7,009,360 |
| Find rooms | 20,139,080 | 757,056 |
| Find messages | 25,686,496 | 26,016 |
| Sort room members | 5,061,360 | 2,000,024 |
| List active threads | 15,469,072 | 9,277,072 |
| Aggregate timeline | 314,376 | 314,376 |
