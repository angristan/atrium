# Atrium and Cinny Desktop on Linux

On this X11 workload, the pooled matched (`both`) observations give Atrium a lower room-switch time in **77 of 80** and lower CPU, RSS and PSS in **80 of 80** for each measure. Cinny has a lower scroll time in **80 of 80** and a lower room-filter time in **77 of 80**. The pooled median typing times are **25.78 ms for Atrium** and **26.32 ms for Cinny**. These are descriptive results for these runs, not a universal ranking.

The `both` row combines 40 cold and 40 warm matched observations. Cold and warm observations within a pair reuse the same profile and are not independent replicates; these counts are not a significance test.

We measured [Atrium `bbe0f5f`](https://github.com/angristan/atrium/tree/bbe0f5f5ff29871346d6edfd5fa4e0dd46040044) and [Cinny Desktop 5.0.1](https://github.com/cinnyapp/cinny-desktop/releases/tag/v5.0.1) on one machine. Both used the same eight rooms on a local Synapse server. Each had its own synthetic account. The test covers signed-in, unencrypted text chats with 80 messages per room.

## What appeared on screen

Each cell is **median / p95 in milliseconds** over 40 launches. Cold clears the profile’s XDG cache after sign-in. Warm reopens that profile after a clean exit. Both keep the local database and the OS page cache.

| Action | Atrium cold | Cinny cold | Atrium warm | Cinny warm |
| --- | ---: | ---: | ---: | ---: |
| Automatic return to the room | 570 / 743 | — | 246 / 324 | — |
| Saved account visible | — | 560 / 786 | — | 558 / 675 |
| Room visible after two clicks | — | 1,380 / 2,180 | — | 1,082 / 1,503 |
| Switch from Amber to Birch | 41.9 / 61.2 | 105.3 / 149.2 | 66.1 / 107.1 | 107.9 / 140.7 |
| Type `x` in the composer | 25.7 / 38.6 | 26.3 / 48.3 | 27.2 / 56.9 | 26.4 / 38.1 |
| Type `b` in the open room switcher | 30.6 / 42.3 | 19.6 / 30.8 | 34.6 / 46.3 | 18.8 / 26.0 |
| Scroll up one wheel notch | 258 / 282 | 101 / 120 | 262 / 276 | 100 / 120 |

All three launch rows start just before spawning the client. Cinny shows an account chooser. The harness selects the saved account and then Amber, so the third row **includes** the second. Dashes indicate steps the client skipped. Sign-in and initial sync happened before timing.

The four interactions end when the target pixels match the reviewed reference. Scrolling includes animation, and each client chooses its own distance per notch. This run did not time first motion, frame rate or physical display latency. Search here filters room names. Encrypted history search has [separate SDK measurements](benchmarks.md#repeated-local-searches).

## Post-sync idle cost

| Metric, median / p95 | Atrium cold | Cinny cold | Atrium warm | Cinny warm |
| --- | ---: | ---: | ---: | ---: |
| CPU, % of one logical CPU | 0.317 / 0.367 | 1.799 / 2.465 | 0.000 / 0.033 | 1.866 / 2.566 |
| RSS, MiB | 194 / 201 | 460 / 463 | 179 / 186 | 459 / 461 |
| PSS, MiB | 144 / 180 | 328 / 331 | 135 / 159 | 327 / 330 |
| Processes | 1 / 1 | 3 / 3 | 1 / 1 | 3 / 3 |

Each client settled for 10 seconds after a successful sync was observed and, for Cinny, the connecting banner cleared. CPU covers the following 30 seconds; memory comes from the end of that interval. At 100 ticks per second, one tick contributes about 0.033 percentage points. Atrium recorded zero ticks in 29 of 40 warm launches. Short-lived processes between samples can escape accounting. RSS counts shared pages repeatedly. PSS apportions them among users of the mapping, which can include unrelated processes.

## What Synapse observed

| Median | Atrium cold | Cinny cold | Atrium warm | Cinny warm |
| --- | ---: | ---: | ---: | ---: |
| First successful sync observed, seconds from launch | 0.60 | 30.90 | 0.28 | 1.12 |
| Observation window, seconds | 43.12 | 73.66 | 42.81 | 43.91 |
| Completed HTTP 200 sync responses | 8 | 4 | 7 | 4 |
| Sync response body bytes | 2,175 | 804 | 1,897 | 1,162 |

The harness starts checking after the workspace appears. This gives an upper bound on when the first response completed. Cinny’s cold results split into 10 observations at 1.04–1.64 seconds and 30 at 30.75–31.54 seconds. Nine of the ten faster observations occurred when Cinny ran first. The logs do not establish why. A completed long poll can arrive well after the room is visible.

The different delays gave the clients different amounts of time to finish background work before the idle and interaction samples. Traffic covers completed classic `/sync` bodies from launch through the final timeline reset. It excludes requests, headers, other endpoints and unfinished polls. The unequal windows rule out comparing these totals as bandwidth.

## Reproduce and inspect

The [first run](benchmarks/bbe0f5f-ac.jsonl) calibrated Atrium first and measured Cinny first in pair 1. The [second run](benchmarks/bbe0f5f-ca.jsonl) reversed both orders. Each run alternated clients over 20 pairs; each client always ran cold before warm. All 160 timed launches passed the visual and sync checks with zero sync errors or forced exits. An earlier calibration failed to observe a new sign-in device. That aborted attempt produced no timing series; its cause is unknown.

Recompute the table from both raw files in this checkout:

```sh
python3 -IB scripts/desktop_results.py \
  docs/benchmarks/bbe0f5f-ac.jsonl docs/benchmarks/bbe0f5f-ca.jsonl
```

The reader checks the original per-run summaries before pooling individual observations. The p95 is the 38th sorted observation out of 40. Divide KiB by 1,024 for MiB. `run_medians` and `order_medians` show the two runs and the two positions within a pair. The room switch, scroll, room filter and memory rankings held in both runs. The faster cold typing median changed hands.

For matched left-right differences, add `--paired`:

```sh
python3 -IB scripts/desktop_results.py --paired \
  docs/benchmarks/bbe0f5f-ac.jsonl docs/benchmarks/bbe0f5f-ca.jsonl
```

Here `left` is Atrium and `right` is Cinny. The cold and warm rows each have 40 matched observations per included metric; `both` has 80. These `both` values are rounded for display, but the counts are exact. `lower / equal / higher` count negative, zero and positive Atrium-minus-Cinny deltas.

| Metric | `left_median` | `right_median` | `median_delta` | lower / equal / higher |
| --- | ---: | ---: | ---: | ---: |
| `scroll_ms` (ms) | 258.817 | 100.111 | +156.647 | 0 / 0 / 80 |
| `input_ms` (ms) | 25.784 | 26.319 | +0.320 | 36 / 0 / 44 |
| `search_ms` (ms) | 31.574 | 18.842 | +12.123 | 3 / 0 / 77 |
| `room_ms` (ms) | 46.134 | 107.060 | -57.258 | 77 / 0 / 3 |
| `cpu_percent` (%) | 0.033 | 1.849 | -1.733 | 80 / 0 / 0 |
| `rss_KiB` (KiB) | 193,938 | 470,840 | -278,860 | 80 / 0 / 0 |
| `pss_KiB` (KiB) | 143,854 | 335,006.5 | -191,305 | 80 / 0 / 0 |

For CPU, the delta is in percentage points. The cold/warm lower-equal-higher counts are 40/0/0 and 37/0/3 for room switch, 0/0/40 and 0/0/40 for scroll, and 2/0/38 and 1/0/39 for search. Positive scroll and search deltas mean Cinny was lower; negative room and resource deltas mean Atrium was lower. Atrium's CPU, RSS and PSS were lower in all 40 cold and all 40 warm matches for each metric.

No startup delta is emitted for these files: Cinny's assisted chooser/workspace steps are not comparable with Atrium's automatic startup. The logs also predate first-change metrics. Sync and network counters remain unpaired because their observation windows differ.

This host also ran development builds. One-minute load averages at the start and end were 3.87 → 10.15 and 9.96 → 7.19. Atrium’s median cold launch moved from 541 to 629 ms; Cinny’s median warm assisted launch moved from 968 to 1,164 ms. Repeat on a quiet machine before attributing small changes to the clients.

To repeat the experiment, use the [isolated setup and review procedure](desktop-benchmarks.md#shared-homeserver-comparison) and the [pinned plans and driver](https://github.com/angristan/atrium/blob/bbe0f5f5ff29871346d6edfd5fa4e0dd46040044/scripts/desktop-bench.py#L292-L338). Run the two plans together, then reverse the array and repeat with the same options:

```sh
python3 -B scripts/desktop-bench.py --live /tmp/plans.json \
  --runs 20 --settle 10 --idle 30 --calibrate 10 --timeout 21 --sync-timeout 45
```

- Intel Core Ultra 7 356H, 16 logical CPUs, `powersave`, Linux 7.3.8, Python 3.14.10, Synapse 1.165.0. Xvfb at 1320 × 840, dark theme, DejaVu Sans 2.37 and Noto Color Emoji 2.051.
- Atrium: Blood 0.0.28 release build, Clang and LLD 21.1.8, wgpu-native 29.0.1.1, Mesa 26.3.1 lavapipe with four threads. [Cinny package](https://github.com/NixOS/nixpkgs/blob/4d32be5ef474bfdd57d7074c70e61e1f029b62af/pkgs/by-name/ci/cinny-desktop/package.nix): WebKitGTK 2.54.3. Both ran without GPU devices. We did not independently identify WebKit’s rendering path or measure hardware GPU usage.
- The files record executable, plan and calibration hashes. The plan includes the resolved executable path: `/tmp/atrium-release` and `/nix/store/ijq1n750qxk3ay7h87pyphigac65qr2q-cinny-desktop-5.0.1/bin/cinny`. Cinny’s executable hash identifies its launcher. The Nix output hash was `sha256-QQwqU899+q4fuZ4OObTJ9WJzFJ1byOhTAUbr2EdWU2M=`.
- These runs predate automatic recording of the calibration duration, action deadline and harness hash. The command above includes both timings. Applying the [current digest procedure](../scripts/desktop-bench.py) to the four files checked before both runs gives `a74e5fb8462d037e9e5ded2e1948d6944b06fdec5c969ecdc37beb60796cc08f`.

### Clients without qualifying results

- [Element Desktop 1.12.33](https://github.com/NixOS/nixpkgs/blob/4d32be5ef474bfdd57d7074c70e61e1f029b62af/pkgs/by-name/el/element-desktop/package.nix#L30-L35) exited before measurement. Electron 44.11.5 could use neither [nested user namespaces nor the setuid sandbox helper](https://github.com/chromium/chromium/blob/92a6f15143569cf59b340472d0b5030465d95722/content/browser/zygote_host/zygote_host_impl_linux.cc#L114-L130) in this environment. Chromium’s sandbox stayed enabled.
- [Nheko 0.12.1](https://github.com/NixOS/nixpkgs/blob/4d32be5ef474bfdd57d7074c70e61e1f029b62af/pkgs/by-name/nh/nheko/package.nix#L65-L73) requires [libolm 3.2.16](https://github.com/NixOS/nixpkgs/blob/4d32be5ef474bfdd57d7074c70e61e1f029b62af/pkgs/by-name/ol/olm/package.nix#L50-L84). The pinned package set marks it insecure following [Matrix’s deprecation](https://matrix.org/blog/2024/08/libolm-deprecation/). We did not enable it.
