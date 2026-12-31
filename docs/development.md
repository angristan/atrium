# Development

The [Blood workspace](../workspace.blood) contains three packages. The [desktop app](../app/) and [benchmarks](../bench/) depend on the [Matrix SDK](../sdk/README.md). The SDK has no dependency on either. The app’s [native code](../app/native/) handles macOS notifications.

## Local tests

Use [Blood 0.0.28](https://github.com/anomalyco/blood/releases/tag/v0.0.28), Clang 16+ and Git on macOS or Linux x86-64. From the repository root, run `blood pkg fetch` after checkout or a lockfile change. The regular suite then runs offline with fixtures and a loopback homeserver.

```sh
blood --frozen check                       # Type-check all packages
./scripts/test.sh                          # Select tests for local edits
./scripts/test.sh app/dispatch_tests.blood -k 'late Megolm'
./scripts/test.sh sdk/store.blood -k 'bounded message search'
./scripts/test.sh sdk/store.blood --list
./scripts/test.sh --last                   # Show the previous result
./scripts/test.sh --failed                 # Rerun failures
./scripts/test.sh --all                    # Run all tests
./scripts/check.sh                         # Check, lint and run all tests
BLOOD_NO_VERDICT_CACHE=1 ./scripts/check.sh # Rerun every test
```

With no arguments, [test.sh](../scripts/test.sh) selects staged, unstaged and untracked Blood files. It falls back to the full suite when Git is unavailable, no Blood files changed, a source disappeared or package or native inputs changed.

Explicit arguments override Git selection. A source file selects sibling tests and direct callers. Add `--all-reaching` for indirect callers or `--list` to preview the selection. A filter that matches nothing exits with status 2.

For quick feedback, keep the same checkout and Blood cache. Use `-k` with part of a test name. Selecting a widely used file can take as long as running the full suite.

### Local timings

These medians used four workers on the [Linux benchmark machine](benchmarks.md#release-measurements). The two filtered runs included an edit on each iteration. The other runs reused a warm checkout without edits.

| Command or filter | Median | Runs |
| --- | ---: | ---: |
| `blood --frozen check` | 66 ms | 3 |
| `late Megolm` after a test message edit | 1.30 s | 3 |
| `bounded message search` after a search threshold edit | 1.48 s | 3 |
| `./scripts/test.sh app/journal_tests.blood` | 1.16 s | 3 |
| `./scripts/test.sh sdk/secure_store_tests.blood` | 1.01 s | 3 |
| `./scripts/check.sh` (294 executed, 102 cached) | 3.69 s | 5 |

## Test against Synapse

The [Synapse scenario](../app/synapse.blood) runs separately from the regular suite. It uses two disposable accounts and three devices. It checks direct invitation acceptance against the server’s `m.direct` data, encrypted messages and threads, transaction replay, key rotation, offline recovery, key delivery after a member leaves and single-device sign-out.

The attachment test reloads the sender’s state from disk twice: after the upload, then after sending the event and discarding the response. Sync must clear the outbox, and the recipient must decrypt exactly one copy. Both reloads happen in one client process.

On Linux, use a fresh network namespace with only loopback, Python 3 and `synapse_homeserver` on `PATH`. Fetch the locked Blood packages first. With unprivileged user namespaces and `iproute2`:

```sh
unshare --user --map-root-user --net -- sh -ec '
  ip link set lo up
  exec python3 -IB scripts/test-synapse.py
'
```

The [launcher](../scripts/test-synapse.py) refuses other interfaces, runs Synapse on `127.0.0.1` and removes the temporary homeserver and client files on exit. The default scenario uses Atrium on both ends and keeps credentials in memory. To check a different boundary, replace the `exec` line above with one of these commands.

| Command inside the namespace | What it checks |
| --- | --- |
| `exec python3 -IB scripts/test-synapse.py --interop` | A [separate Python peer](../scripts/synapse_peer.py) exchanges messages, edits, mentions, reactions and thread replies with [Atrium’s worker and reducer](../app/interop.blood). Checks ordering after offline restore and resumed sync. |
| `exec python3 -PB scripts/test-synapse.py --vodozemac` | The same exchange with encrypted rooms and [python-vodozemac 0.10.0](../scripts/synapse_vodozemac.py) in the peer. Use a private environment containing that module. |
| `exec python3 -IB scripts/test-federation.py` | Two [local Synapse servers](../scripts/test-federation.py) federate over TLS with temporary certificates. Checks joins by remote alias and invitation in v12 rooms, then encrypted messaging and key delivery. Requires OpenSSL 3. |

Tested with Synapse 1.165.0 and Blood 0.0.28. All client connections use local HTTP. The peer exercises a specific set of Matrix operations; testing other desktop clients is a separate step.

## macOS builds

[Build the app](../README.md#build-and-run) on an Apple Silicon Mac with the Xcode Command Line Tools. The [build script](../scripts/build-app.sh) signs and verifies both bundles. For release builds it also checks arm64 and the macOS 15 deployment target.

```sh
./scripts/build-app.sh --dev
./atrium --login
./atrium --demo --dark --width 1360 --height 860 --frames 6 --screenshot /tmp/atrium.png
./scripts/build-app.sh --release
```

## Desktop support

Atrium supports macOS 15+ on Apple Silicon. CI links the Linux executable, which can run headlessly. Unit tests cover Windows paths and wakeups. The Windows build and graphical sessions on Linux and Windows remain unverified.

| Service | macOS | Linux | Windows |
| --- | --- | --- | --- |
| Account data | `~/Library/Application Support/Atrium` | `$XDG_STATE_HOME/Atrium` | `%LOCALAPPDATA%\Atrium` |
| Preferences | Same directory as account data | `$XDG_CONFIG_HOME/Atrium` | `%APPDATA%\Atrium` |
| Worker wakeup | Unix socket | Unix socket | Poll at most 16 ms apart while idle |
| Attachments | Open or reveal | `xdg-open` for recognized file types | Reveal in Explorer |

On Linux the default state and config roots are `~/.local/state` and `~/.config`. Atrium blocks sign-in if it cannot create or locate the account directory. Live sign-in also requires a credential provider. [Blood 0.0.28](https://github.com/anomalyco/blood/blob/c3b7430d145ebedb7248e0b92a86780d14c8c211/pkg/ui/desktop/README.md) provides credentials and notifications only on macOS. Its Linux host also lacks file reveal.

## CI

[Linux](../.github/workflows/ci.yml) runs checks and release linking in parallel on pull requests and pushes to `main`, skipping documentation-only changes. Both jobs verify the compiler archive and fetch locked dependencies before going offline. Owner pushes to `main` save compiler objects. Pull requests can reuse them. CI runs every test afresh.

[macOS](../.github/workflows/macos.yml) runs on `main` for changes to platform integration, build scripts, the app icon or package inputs. It runs the suite and verifies the ad hoc signatures on development and release bundles. Manual runs offer macOS 26 (default) or 15.

Both workflows run on `v*` tags. Use **Run workflow** to check a branch with a cold cache.
