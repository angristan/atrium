# Linux desktop benchmarks

Use `scripts/desktop-bench.py` to measure a release executable from process launch to visible content, then replay input on X11. The offline Atrium demo is a smoke test. Use the shared Synapse workload for client comparisons. Both are opt-in and separate from CI and [SDK benchmarks](benchmarks.md).

See [Atrium and Cinny Desktop on Linux](desktop-results.md) for measurements, launch-order effects and the raw data from 160 signed-in launches.

## Run the demo

Run everything below in a **fresh, disposable Linux sandbox** with only loopback, private process and network namespaces, private `/tmp` and home, no host sockets, accounts, credentials or other workloads. The script checks network interfaces, clears inherited desktop session variables, creates Xvfb with TCP disabled and assigns private HOME and XDG directories. It relies on the sandbox to isolate local X sockets and applications. Never point it at a personal profile.

Use the workspace's pinned Blood with frozen dependencies, Linux UI shell/text/wgpu enabled, Python 3.11+, Xvfb, libX11, libXtst, fonts and a software Vulkan driver. Set `VK_DRIVER_FILES` to the actual lavapipe ICD manifest in the sandbox. Configure the same fonts and fixed thread count for every run. Example, from the workspace root with these dependencies already available:

```sh
export LP_NUM_THREADS=4
test -f "$VK_DRIVER_FILES" || exit 1
python3 -B scripts/desktop_bench_tests.py
blood --frozen build --release atrium.main -o /tmp/atrium-release
python3 -B scripts/desktop-bench.py --demo /tmp/atrium-release \
  --runs 3 --settle 2 --idle 5 > /tmp/demo.jsonl
```

For a quick functional run use `--runs 1 --settle 0.4 --idle 0.3`. Add `--frames /tmp/new-directory` with ImageMagick 7 to save the five demo calibration screens. Inspect these before accepting a new build, theme, scale or font configuration. Confirm each rectangle in `DEMO` covers the intended content. A changed layout may invalidate the coordinates even if the script finishes.

## What is timed

Each launch gets a fresh 1320 × 840 × 24 Xvfb display without a window manager. One untimed calibration run records exact pixel values from the memory-mapped XWD framebuffer after 3 seconds (`--calibrate`) at startup and 750 ms after each measured action. The script rejects flat or unchanged targets. Timed runs poll the same rectangles until **all** match, sleeping 1 ms between attempts. Timeouts (default 15 seconds per action), crashes, already-matched interactions and changed process sets at idle endpoints abort the run. Discard incomplete series and report failures. Never count a timeout as a latency.

| Metric | Start → end in the Atrium demo |
| --- | --- |
| `startup_ms` | Immediately before spawning the executable → `atrium-native` header, code in the timeline and composer placeholder visible together |
| `scroll_ms` | One wheel-up event → target lines of the scrolled code block |
| `input_ms` | Inject `x` into the focused composer → glyph visible |
| `search_ms` | Inject `p` into the open quick switcher → Priya visible in the first result |
| `room_ms` | Click `matrix-protocol` → new header and message text visible |

Timing uses a monotonic clock and includes XTest injection and observation overhead. Startup is a visual readiness proxy; the later actions check responsiveness. The framebuffer can update during a read. These times include animation until the target matches, with no physical scanout, compositor, OCR or guarantee the full frame has settled. Scroll measures one displacement, search measures local room filtering. Neither measures throughput.

Pointer placement, composer focus, clearing the draft, opening search and dismissing it each get 350 ms outside the timed interval. The demo allows 750 ms to open search so the switcher animation can finish while the typing indicator runs.

After startup the client stays visible and untouched for `--settle` seconds, then for the `--idle` sample. CPU is the change in user + system ticks divided by elapsed time and ticks per second; 100% means one logical CPU. A zero delta means no ticks observed during that window. One tick is `100 / (ticks_per_s × idle_seconds)` percentage points. RSS and PSS in KiB come from `smaps_rollup` at the end. Descendants include renderer processes. RSS double counts shared pages; PSS depends on other mappings. The harness rejects changes in process identity between endpoints and orphans visible at either endpoint. Short-lived workers that run entirely between snapshots contribute no ticks, so the CPU figure can undercount busy multiprocess clients. Xvfb, Synapse, the private keyring and GPU memory outside process mappings are excluded. Keep `/proc` readable; preserve browser sandboxes and reject missing accounting.

JSON Lines includes executable and plan SHA-256, environment, calibration region hashes, raw paired observations and separate medians and nearest-rank p95 (`ceil(0.95 n)`) for each client and mode. Retain the exact plan with the output. `harness_sha256` covers the driver, fixture, Synapse launcher and keyring helper. Older logs omit this digest, `calibrate_s` and `timeout_s`. Check their revision and command line separately.

Demo cold uses a new home; warm immediately relaunches in that home after exit. The OS page cache, shared font caches and driver state outside HOME can stay warm. No global cache flushing. The demo tries Ctrl+Q for 500 ms before forced teardown (`forced_exit: 1`); this can affect cache persistence. The harness runs as a Linux child subreaper. It terminates the launcher, gives it two seconds, then kills and reaps remaining descendants, including processes that changed session or group. Cleanup runs on normal exit, exceptions, Ctrl+C, HUP and TERM. A sandbox remains essential for hard kills or an unresponsive kernel.

### First observed change

Add `--first-change` to a timed demo or live run without image exports. Rows and summaries gain `scroll_first_change_ms`, `input_first_change_ms`, `search_first_change_ms` and `room_first_change_ms`. Compare each with its existing final match in the same row. For example, `scroll_ms` can include about 200 ms of wheel animation even when the first change appears much earlier.

Before each action the harness takes three identical crop samples or aborts (two extra 25 ms waits outside the timer). It reuses the timed polls to detect the first departure from baseline in **any RGB channel that differs between baseline and target**, across all action probes. Padding and changes elsewhere do not count. The first and final times coincide if the first qualifying sample already matches every crop. The usual exact match and deadline remain mandatory.

Only timings are added. Polling can miss motion, and a partial redraw or unrelated animation overlapping those channels can count. The gap cannot isolate animation duration. Use the same flag across clients: the checks add preparation time and some polling overhead.

## Shared homeserver comparison

Add Synapse, xdotool, D-Bus, `gdbus` and GNOME Keyring to the isolated environment. The following commands verify the shared fixture, inspect a synthetic Atrium session without timing it, then measure the same release against a fresh server:

```sh
python3 -B scripts/desktop-bench.py --check-fixture
python3 -B scripts/desktop-bench.py --atrium /tmp/atrium-release --review /tmp/atrium-probes
python3 -B scripts/desktop-bench.py --atrium /tmp/atrium-release \
  --runs 3 --settle 2 --idle 5 > /tmp/atrium-live.jsonl
```

`scripts/desktop_fixture.py` starts a temporary SQLite Synapse on a dynamically assigned loopback port and verifies the listener belongs to that process. A writer invites each reader to the same eight unencrypted rooms and sends 80 numbered text messages per room. Every reader's history is checked in reverse order. No federation, uploads or real user data. The server and profiles are discarded on exit. This exercises cached text timelines and room search. Initial sync latency, large histories, multimedia and encrypted rooms need separate workloads.

### Verify the workload before timing

Each calibration or cold/warm pair gets a fresh profile and a private D-Bus and Secret Service from `scripts/test-keyring.py`. Sign-in runs once per profile outside the timing window. Random fixture credentials go to xdotool via stdin. The harness requires both a new device on the intended account and a successful classic initial `/sync` since setup began. The latter uses Synapse's `synapse_http_server_response_time_seconds_count` metric with `code="200"`, `servlet="SyncRestServlet"` and `tag="sync_v2:initial_sync"` (tested with Synapse 1.165.0). This counter is server-wide: only the current client may run during sign-in. Clients using only sliding sync or servers with different metrics fail this check.

After sync, the harness presses Escape to close Atrium’s Security panel. It records the workspace, quits cleanly and checks that relaunch restores those same pixels. `--review` then saves **only the measured rectangles** as private PPM files. It never saves sign-in screenshots. Check the `startup` crops for Amber, message 079, the composer and an unobstructed middle line; `scroll` for the newly visible numbered line; `input` for x; `search` for Birch after typing b; and `room` for Birch and its message 079. Keep review output private and delete it when done.

The built-in `ATRIUM` plan pins the reviewed `expected` fingerprint for 1320 × 840, dark theme, DejaVu Sans 2.37, Noto Color Emoji 2.051 and lavapipe. Timed live runs require a matching digest of all calibration crops before any pair. A different font, scale, theme or renderer may need fresh review. Check the visual content before updating the fingerprint; never approve the digest automatically. Each subsequent profile must reproduce the verified workspace before timing. A failed sign-in, missing initial sync, unexpected modal covering a probe, failed session restore or changed calibration invalidates the run.

### Read the live results

`startup_ms` ends when the cached Amber workspace becomes visible. A client can reach that point while it is still offline. `sync_observed_ms` measures from launch until the harness sees a successful classic `/sync` response from Synapse. The harness starts checking after the visual probe, at 250 ms intervals, so this is an **upper bound**. It does not measure when the client applied the response.

Before each launch, the harness waits for the previous process’s long poll to finish and checks the in-flight gauge twice. `--sync-timeout` (45 seconds by default) bounds that wait and the separate wait for a successful response after launch. During untimed calibration only, the second deadline starts after the reference pixels are captured. A timeout, missing counters or abnormal exit invalidates the run. `forced_exit: 0` records a successful foreground exit. It cannot tell whether every worker finished.

`sync_200` and `sync_errors` count completed classic sync responses by HTTP status (200 and all other statuses). `sync_body_bytes` counts their response bodies, including errors. `sync_window_ms` measures the interval from launch through the final counter read after the timeline reset, before quit. The interval varies by client and run. The counters exclude requests, headers, other endpoints and unfinished polls. Only one client may use the server at a time.

Report CPU and memory as **post-sync idle** measurements. The settling period starts after sync observation and, for Cinny, after the connecting banner clears. A long poll can give one client considerably more time to finish background work before the sample and interactions. Report each observation window with its sync totals. Cache state alone cannot explain a difference in timings.

### Cinny Desktop 5.0.1

This version opens an account chooser on relaunch. The `CINNY` plan selects the saved account and then Amber, using the same signed-in profile and device. Install `xprop` in the benchmark environment alongside the shared dependencies. Use a foreground executable with its normal WebKit sandbox.

```sh
python3 -B scripts/desktop-bench.py --cinny /path/to/cinny --review /tmp/cinny-probes
python3 -B scripts/desktop-bench.py --cinny /path/to/cinny \
  --runs 3 --settle 2 --idle 5 > /tmp/cinny-live.jsonl
```

Report the following two times separately from automatic `startup_ms`. Both start immediately before launch and include window placement on Xvfb.

| Metric | End |
| --- | --- |
| `chooser_ms` | The saved account appears, before the first click. |
| `assisted_workspace_ms` | After both clicks, Amber’s header, last message and composer placeholder are visible together. |

During connection, a banner shifts the header and room list by 28 pixels. The plan checks both layouts against reviewed RGB crops and clicks where Amber’s row overlaps in the two layouts. It rejects an already open room, waits for a successful sync and the normal layout before replaying interactions, and checks that the device set is unchanged. A successful response may arrive near the end of the server’s long poll even when the workspace appears quickly. The harness closes the window through `WM_DELETE_WINDOW` and checks for lingering or abnormally terminated descendants it adopts. It cannot see exit statuses already collected by the client.

### Compare multiple clients

Use `--live plans.json` with an array of approved plans. Start with the built-in Atrium and Cinny Desktop plans. Add entries named `element` and `nheko` after inspecting those versions in the isolated environment.

```sh
python3 -B - <<'PY' > /tmp/plans.json
import json, runpy
plans = runpy.run_path("scripts/desktop-bench.py")
print(json.dumps([dict(plans["ATRIUM"], binary="/tmp/atrium-release"),
                  dict(plans["CINNY"], binary="/path/to/cinny")], indent=2))
PY
python3 -B scripts/desktop-bench.py --live /tmp/plans.json --review /tmp/client-probes
```

1. Pin production binaries, runtimes and assets. Use a foreground executable or an `exec` launcher. Check the linked renderer and log its effective backend separately: Atrium can use Vulkan lavapipe while Electron, WebKit and Qt choose different software paths. Record versions, sandbox limits, CPU model, power mode, locale, font files, screen scale, flags and any background activity. Keep sandbox protections enabled. Report incompatible clients and the reason.
2. Keep plans free of secrets. In `login`, numbers wait in seconds. `[x,y,button]` moves and clicks; 0 only moves, 1 clicks, 4/5 scroll up/down. Strings are X keysyms or chords. The placeholders `homeserver`, `username` and `password` type fixture values. Use `select` for clicks or keys after initial sync. Leave Amber open at the bottom, with no draft or dialog. `quit` defaults to `Control_L+q`; live exits must complete successfully within ten seconds. Repeated logins can create device prompts.
3. Choose `[x,y,width,height]` probes in screen pixels. Avoid carets, timestamps, hover controls and avatars. `ready` covers the Amber header, latest text and placeholder. `scrolled` checks the message after one wheel tick, `typed` the `x` glyph, `results` the first Birch result and `switched` the Birch header and latest message. `search` opens the local room switcher. `reset` returns to Amber at the bottom. Inspect each client's review crops and set its `expected` to the corresponding JSON output only after confirming equivalent actions and targets.
4. Run the approved clients together, one at a time. The driver rotates the first client each round. Live cold removes only `XDG_CACHE_HOME` after setup, retaining signed-in state and databases. Warm reuses the same profile. Some clients store caches elsewhere: report that distinction. Run at least 20 pairs (preferably 50+) on a quiet machine. Repeat with reversed client order and report variability, failures and raw samples alongside summaries.

```sh
python3 -B scripts/desktop-bench.py --live /tmp/plans.json \
  --runs 20 --settle 10 --idle 30 --calibrate 10 > /tmp/desktop.jsonl
```

### Check a two-client comparison

Reverse the array in `plans.json` and repeat the timed run with the same options. Save the second output as `/tmp/reversed.jsonl`. After both processes exit successfully, run:

```sh
python3 -IB scripts/desktop_results.py /tmp/desktop.jsonl /tmp/reversed.jsonl
```

The [reader](../scripts/desktop_results.py) checks matching build, plan and calibration hashes, recorded environment, alternating launch order, complete cold/warm pairs and the original summaries. It requires an even pair count in each run, successful sync observations and clean exits. Use the same `--first-change` setting throughout.

Each output line pools one client and cache mode. Median and p95 come from the individual observations. `run_medians` follows file order; `order_medians` separates pairs where this client ran first from pairs where it ran second. Use both to spot drift. Matching metadata cannot rule out changes in background load.

#### Read matched differences

Add `--paired` to the same two validated files:

```sh
python3 -IB scripts/desktop_results.py --paired /tmp/desktop.jsonl /tmp/reversed.jsonl
```

The reader performs the same build, plan, metadata, calibration, order, summary and failure checks before matching by run, pair ID and mode. The first header client in the first file is `left`; the other is `right`. It emits `cold`, `warm` and `both` JSONL rows. For each included metric, `n` is the number of matched observations, `left_median` and `right_median` are the separate medians, and `median_delta` is the median of the raw per-observation `left - right` values, not the difference between the medians. `lower`, `equal` and `higher` count negative, zero and positive deltas. A negative timing delta means the left client was faster in that observation; a negative CPU or memory delta means lower measured use.

Only `startup_ms` when both sides use automatic startup, `scroll_ms`, `input_ms`, `search_ms`, `room_ms`, their optional `*_first_change_ms` fields, `cpu_percent`, `rss_KiB` and `pss_KiB` are compared. Assisted startup steps, process counts and sync/network counters are omitted; sync totals with different `sync_window_ms` windows are not bandwidth comparisons.

`both` pools the already-matched cold and warm observations. Cold and warm observations within a pair are repeated measures on the same profile, not independent replicates. The counts and medians describe this workload; they do not by themselves establish statistical significance or causation.

### Compare two Atrium builds

Use the same toolchain, release flags and libraries for both executables. To compare a proposed change with an earlier revision, create these plans in place of the two-client example:

```sh
python3 -B - <<'PY' > /tmp/plans.json
import json, runpy
plan = runpy.run_path("scripts/desktop-bench.py")["ATRIUM"]
print(json.dumps([dict(plan, name="atrium-base", binary="/tmp/atrium-base"),
                  dict(plan, binary="/tmp/atrium-release")]))
PY
```

The two labels get separate synthetic accounts in the same rooms. The driver requires identical actions, flags and expected pixels. Run the same review, timed comparison and reversed run as above. The reader rejects identical binaries or mismatched crops. If the change intentionally alters a probe, inspect the new layout and measure it separately.
