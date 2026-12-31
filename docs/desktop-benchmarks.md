# Linux desktop benchmarks

Use `scripts/desktop-bench.py` to measure a release executable from process launch to visible content, then replay input on X11. The offline Atrium demo is a smoke test. Use the shared Synapse workload for client comparisons. Both are opt-in and separate from CI and [SDK benchmarks](benchmarks.md).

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

Timing uses a monotonic clock and includes XTest injection and observation overhead. Startup is a visual readiness proxy; the later actions check responsiveness. The framebuffer can update during a read. These times include animation until the target matches, with no physical scanout, compositor, OCR or guarantee the full frame has settled. Scroll measures one displacement, search measures local room filtering. Neither measures throughput. Pointer placement, composer focus, clearing the draft, opening and dismissing search each get 350 ms outside the corresponding timing.

After startup the client stays visible and untouched for `--settle` seconds, then for the `--idle` sample. CPU is the change in user + system ticks divided by elapsed time and ticks per second; 100% means one logical CPU. RSS and PSS in KiB come from `smaps_rollup` at the end. Descendants include renderer processes. RSS double counts shared pages; PSS depends on other mappings. Processes that start and exit between snapshots, detached services, Xvfb, Synapse and GPU memory outside process mappings are unaccounted for. Keep `/proc` readable; preserve browser sandboxes and reject missing accounting.

JSON Lines includes executable and plan SHA-256, environment, calibration region hashes, raw paired observations and separate medians and nearest-rank p95 (`ceil(0.95 n)`) for each client and mode. Retain the exact plan with the output. Demo cold uses a new home; warm immediately relaunches in that home after exit. The OS page cache, shared font caches and driver state outside HOME can stay warm. No global cache flushing. The demo tries Ctrl+Q for 500 ms, then terminates its own process group and escalates after two seconds (`forced_exit: 1`). A forced exit can affect cache persistence.

## Shared homeserver comparison

Add Synapse and xdotool to the same isolated environment. Verify the fixture independently with:

```sh
python3 -B scripts/desktop-bench.py --check-fixture
```

`scripts/desktop_fixture.py` starts a temporary SQLite Synapse on a dynamically assigned loopback port, verifies the listener belongs to that process and creates random credentials. A writer invites each reader to the same eight unencrypted rooms and sends 80 numbered text messages per room. Every reader's history is checked in reverse order. No federation, uploads or real user data. The server and profiles are discarded on exit. This exercises cached text timelines and room search; large histories, initial sync, multimedia and encrypted rooms need separate workloads.

For Atrium, Element Desktop, Cinny Desktop and Nheko use `--live plans.json`. **Version-specific login steps and probes require calibration.** Only the demo driver and shared fixture have been exercised here. The following illustrates the JSON shape; replace the executable, setup steps and coordinates after observing each approved build in the sandbox. Keep plans free of secrets. Use unique names `atrium`, `element`, `cinny`, `nheko` in one array.

```json
[
  {
    "name": "atrium",
    "binary": "/tmp/atrium-release",
    "args": [],
    "login": [3, [500, 300, 1], "Control_L+a", "homeserver", "Tab",
              "username", "Tab", "password", "Return", 10, [160, 280, 1], 2],
    "ready": [[402, 8, 52, 18], [405, 690, 180, 17], [410, 785, 125, 18]],
    "scroll": [700, 400, 4], "scrolled": [[410, 330, 180, 18]],
    "composer": [600, 790, 1], "typed": [[402, 786, 7, 16]],
    "search": "Control_L+k", "results": [[451, 180, 90, 30]],
    "room": [160, 310, 1], "switched": [[402, 8, 50, 18], [405, 690, 180, 17]],
    "reset": [[160, 280, 1], [700, 400, 5]],
    "quit": "Control_L+q"
  }
]
```

1. Pin production binaries, runtimes and assets. Use the actual foreground executable or an `exec` launcher. Check the linked renderer and log its effective backend separately: Atrium can use Vulkan lavapipe while Electron, WebKit and Qt choose different software paths. Record versions, sandbox limits, CPU model, power mode, locale, font files, screen scale, flags and any background activity. Keep sandbox protections enabled. If a client requires unavailable credential storage, a session bus, TLS or a window manager, record the blocker.
2. In `login`, numbers wait in seconds. `[x,y,button]` moves and clicks; 0 only moves, 1 clicks, 4/5 scroll up/down. Strings are X keysyms or chords. The three reserved strings type fixture values via xdotool stdin. Finish setup signed in, fully synced, focused at the bottom of Amber, with no modal, active draft or animation near a probe. Login and initial sync are untimed. Use a fresh profile per pair, the same account per client and clean exit within ten seconds throughout. Repeated logins can create device prompts; resolve them consistently during setup or exclude that run.
3. Record `[x,y,width,height]` probes in screen pixels for the Amber header, latest text and placeholder. Use text away from carets, timestamps, hover controls and avatars. Check the scrolled message after one wheel tick, the `x` glyph, Birch in results after `b`, then Birch's header and latest message after a sidebar click. `search` opens the local room switcher. `reset` returns to Amber at the bottom; the driver checks the original startup pixels. Review each transition visually in an isolated rehearsal. Calibration checks repeatability; a wrong but repeatable target can still pass.
4. Run all four together, one client at a time. The driver rotates the first client each round. Live cold removes only `XDG_CACHE_HOME` after setup, retaining signed-in state and databases. Warm reuses the same profile. Some clients store caches elsewhere: report that distinction and avoid interpreting this as a cold machine boot. Run at least 20 pairs (preferably 50+) on a quiet machine. Repeat with reversed client order and report variability, failures and raw samples alongside summaries.

```sh
python3 -B scripts/desktop-bench.py --live plans.json \
  --runs 20 --settle 10 --idle 30 --calibrate 10 > /tmp/desktop.jsonl
```

## Demo smoke baseline

Atrium `e52cd6c`, Blood 0.0.28 `--release`, generic CPU, LLVM 21, wgpu-native 29.0.1.1, Mesa 26.3.1 lavapipe (four threads), DejaVu Sans and Noto Color Emoji, Xvfb 21.1.25, Python 3.14.10, Linux 7.3.8 x86-64, Intel Core Ultra 7 356H, 16 logical CPUs available. Executable SHA-256 `cf1c950d42b0626566a387304405c0400be993bdf7a20be6ac63d287e0d67248`.

Three pairs, 2 s settle, 5 s visible idle. Values are median / p95; here p95 is simply the maximum.

| Metric | Fresh demo profile | Relaunch |
| --- | ---: | ---: |
| Startup (ms) | 554 / 757 | 207 / 224 |
| Scroll (ms) | 261 / 281 | 260 / 287 |
| Input (ms) | 32 / 37 | 34 / 56 |
| Search (ms) | 53 / 55 | 45 / 79 |
| Room switch (ms) | 40 / 49 | 29 / 52 |
| CPU (%) | 350 / 362 | 354 / 362 |
| RSS (KiB) | 195028 / 195840 | 175344 / 177692 |
| PSS (KiB) | 148845 / 177176 | 156100 / 156756 |

The visible demo includes animated emotes and a typing indicator. Software rendering consumed several CPU cores without user input. This shared machine had other work in progress. All six launches required teardown because Ctrl+Q hid the window on this revision. These observations establish that the driver ran; they cannot establish a client ranking or predict hardware-accelerated, signed-in performance.
