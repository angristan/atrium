# Development

The [Blood workspace](../workspace.blood) contains three packages. The [desktop app](../app/) and [benchmarks](../bench/) depend on the [Matrix SDK](../sdk/README.md). The SDK has no dependency on either. The app’s [native code](../app/native/) handles macOS notifications and Linux desktop services.

## Local tests

Use [Blood 0.0.28](https://github.com/anomalyco/blood/releases/tag/v0.0.28), Clang 16+ and Git on macOS or Linux x86-64. From the repository root, run `blood pkg fetch` after checkout or a lockfile change. The regular suite then runs offline with fixtures and a loopback homeserver.

```sh
blood --frozen check                       # Type-check all packages
./scripts/test.sh                          # Select tests for local edits
./scripts/test.sh --changed-tests          # Only edited *_tests.blood files
./scripts/test.sh --changed-tests HEAD^    # Include the latest commit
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

For quick feedback, keep the same checkout and Blood cache. Pass a test file directly and add `-k` with part of a test name if needed. This also works without Git. Selecting a widely used source file can take as long as running the full suite.

`--changed-tests` compares the current checkout with a commit (default `HEAD`) and includes untracked test files. It prints each selected path and fails on an empty selection, a missing file or a Git error. It skips caller discovery and tests embedded in production files. Use `./scripts/check.sh` before pushing.

If a sandbox hides `.git`, pass it a fresh list of tracked test edits from the same checkout. Replace `sandbox` with your launcher. The `-` reads one workspace-relative path per line.

```sh
paths=$(git diff --name-only --no-renames HEAD^ -- '*_tests.blood') &&
  printf '%s\n' "$paths" | sandbox ./scripts/test.sh --changed-tests -
```

### Focused desktop checks

Pass a linked Blood test file to `./scripts/test.sh`, for example `./scripts/test.sh app/sharing_panel_tests.blood`.

- [Enrollment controls](../app/enrollment_tests.blood) cover readback, uncertain writes and sign-out. [Worker tests](../app/enrollment_worker_tests.blood) check password authorization, resume and refusal to overwrite existing recovery data.
- [QR controls](../app/qr_controls_tests.blood) cover expiry and clearing input. [Raster tests](../app/qr_raster_tests.blood) exercise screenshot limits and malformed images. [Comparison tests](../app/compare_tests.blood) cover QR requests before recovery setup.
- [Sharing permissions](../app/sharing_trust_tests.blood), [approval controls](../app/sharing_panel_tests.blood) and [delivery](../app/sharing_approval_tests.blood) cover revocation, expired consent and retries. Separate tests check [protected receipt](../app/sharing_receive_tests.blood) and [explicit history import](../app/sharing_import_tests.blood).
- [Typing](../app/typing_tests.blood) uses a simulated clock: an edit after five seconds renews a ten-second indicator. Switching rooms stops the old one. [Worker fixtures](../app/typing_worker_tests.blood) reject stale sessions. These tests have no remote observer.
- [Pin checks](../app/message_pin_worker_tests.blood) cover redacted targets, changed authority, rejoins and a single retry after credential renewal and sync. [Cache fixtures](../sdk/pin_preview_tests.blood) keep optimistic pins out of both stores. [History visibility fixtures](../app/room_policy_worker_tests.blood) check an uncertain write without repeating it.
- [Fallback tests](../sdk/body_fallback_tests.blood) cover unknown message types, empty and bundled edits, redaction and summary repair in plain and protected SQLite caches. Check [literal rendering, notifications and spoilers](../app/body_fallback_tests.blood), [search cards](../app/body_fallback_search_tests.blood), [quote suppression across gaps and restart](../app/quote_lifetime_tests.blood) and [public snapshot filtering](../app/body_fallback_worker_tests.blood) separately.
- [Media edit tests](../sdk/edit_media_tests.blood) check the winning URL, encryption metadata, poster and voice marker. [Gallery](../app/edited_gallery_tests.blood), [queued download](../app/edited_gallery_worker_tests.blood) and [desktop handoff](../app/edited_transfer_tests.blood) fixtures cover stale sources, including a changed key at the same URL.
- [Profile review tests](../app/profile_query_view_tests.blood) cover English and French controls. [Expiry and local editing](../app/profile_query_tests.blood), [workspace continuity](../app/profile_consent_tests.blood), [socket deadlines](../app/profile_wire_tests.blood) and [delivery acknowledgements](../app/profile_forward_tests.blood) exercise the [running-profile search](messaging.md#send-a-search-to-another-running-profile) without Synapse.
- [Inbox controls](../app/inbox_accounts_view_tests.blood) and [local socket tests](../app/inbox_accounts_wire_tests.blood) check that both windows approve the same pair, pending dismissals take effect before replies and an expired snapshot cannot switch windows. [Totals](../app/inbox_totals_tests.blood) share the SDK’s activity filters.
- [Session fixtures](../app/interaction_auth_tests.blood) distinguish an explicit HTTP 401 `M_UNKNOWN_TOKEN` on the current access token from ordinary errors. A rejection [interrupts capture before queued actions](../app/late_consent_tests.blood). Check [sends and key sharing](../app/send_auth_tests.blood), [delayed sync](../app/send_barrier_tests.blood) and [one-use preview consent](../app/link_preview_worker_tests.blood) across recovery.
- [Gallery navigation](../app/gallery_tests.blood), [encrypted downloads](../app/gallery_worker_tests.blood), [visible media](../app/media_viewport_tests.blood) and [texture limits](../app/media_tests.blood) use fixtures. Check desktop file handlers separately.
- [Download controls](../app/transfer_tests.blood), [worker tests](../app/transfer_worker_tests.blood) and [cache recovery](../app/transfer_cache_tests.blood) check cancellation, late results, source changes and cleanup. See [desktop integration tests](#desktop-integration-tests) for process interruption.
- [Thread windows](../app/thread_window_tests.blood) and [reading positions](../app/thread_position_tests.blood) cover draft ownership, explicit reads and missing replies after limited sync.
- [Keyboard menus](../app/keyboard_tests.blood) and [batched input](../app/menu_batch_tests.blood) check focus and action targets. [Profile shortcuts](../app/bindings_tests.blood), [diagnostic copy](../app/platform_shortcuts_tests.blood) and [local collections](../app/room_library_tests.blood) cover swaps, clipboard contents and journal recovery.
- [Sync backoff](../app/sync_wait_tests.blood) checks that an idle worker waits for input or the earliest deadline, including calls, backup and sharing session expiry. [Typing tests](../app/typing_idle_tests.blood) check that hidden indicators don’t schedule animation frames.
- [Split view tests](../app/split_tests.blood) check keyboard and pointer navigation, draft preservation and spoiler handling. They also check that browsing the side pane queues no receipts, downloads or history requests.
- [Message selection](../app/message_selection_tests.blood), [mixed-direction text](../app/reading_tests.blood), [caret movement](../app/reading_editor_tests.blood), [language switching](../app/language_tests.blood) and [motion preferences](../app/motion_tests.blood) cover specific interactions. Check native text input and screen readers on each desktop.

### Local timings

These baseline measurements predate the Linux graphical client and the expanded protocol suite.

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

The [media scenario](../app/synapse_media.blood) uploads exactly 64 KiB, checks rejection one byte over the limit, and verifies thumbnails, download limits and missing or expired credentials. Its local HTTP provider buffers responses. The [Reactor loopback test](../sdk/integration_tests.blood#L2352-L2390) checks incremental delivery and cancellation.

The [Synapse scenario](../app/synapse.blood) runs separately from the regular suite. Two disposable accounts and three devices exercise direct invitations and `m.direct`, encrypted messages and threads, transaction replay, key rotation, offline recovery, key delivery after a member leaves and single-device sign-out. The scenario also [compares device keys](../app/compare_synapse.blood) and [exchanges poll events](../app/poll_synapse.blood) between Atrium instances.

The default and federated runs exercise these paths through the worker and simulated desktop state:

- [Presence](../app/synapse_presence.blood): another account sees the initial offline state, Online and Away with status messages, then withdrawal. It checks both sync and direct reads. The single-server run also restarts Synapse with presence disabled. An acknowledged but ignored update must leave sync offline.
- [Typing](../app/synapse_typing.blood): Bob sees Alice start, then sees only himself after her explicit stop. Alice starts again and renews a ten-second indicator by editing every five seconds. Each edit must receive HTTP 200. After Bob’s 21-second indicator expires, he must see a fresh update with just Alice, then an empty list after she stops editing. The timings include server scheduling and sync. Federated servers have independent timers, so these observations cannot establish exact expiry or uninterrupted visibility.
- [History visibility](../app/synapse_visibility.blood): two devices review the same state. The [worker](../app/room_policy_worker.blood) rechecks permission and the reviewed event ID before writing. One device saves `invited`. The other’s queued `world_readable` change fails, as does a member’s attempt without permission. All three devices then observe a fresh `joined` change.
- [Message pins](../app/synapse_pins.blood): a second device adds a pin before the first syncs. A stale unpin rolls back; after sync the first device can remove each pin separately. Pinning [checks the target](../app/dispatch.blood) first. Pin and unpin both [recheck authority and the full list](../sdk/server_state.blood#L235-L259). Matrix offers no atomic conditional write for pins or visibility.

The [receipt scenario](../app/synapse_receipts.blood) runs on one server and across federation. The reader’s second device and another account see public room and thread reads. Only the second device sees private reads. A local-only thread read advances neither observer. The second device marks the room unread and the first clears the flag.

The single-server run also checks:

- [Account lifecycle](../app/synapse_registration.blood): register a disposable local user, change the password and sign in again. The fixture checks the homeserver, user and device before calling the SDK’s account deactivation API once with `erase: false`. Synapse must acknowledge the change and reject the session’s next `/whoami` with `401 M_UNKNOWN_TOKEN`. Atrium has no desktop deactivation control.
- [Direct messages](../app/synapse_direct.blood): two devices create encrypted chats with the same person in sequence. The second device has yet to sync the first change. Both devices must receive the original room and both new associations in `m.direct`. Matrix replaces this whole account-data event, so truly concurrent writes can still lose updates.
- [Ignoring users](../app/synapse_ignore.blood): Alice ignores Bob on one device and removes him from the list on another. Both devices hide a previously visible message. Bob’s topic change still arrives, and Alice sees his new message after Unignore. Synapse can omit messages sent during the ignore period.
- [Search](../app/synapse_search.blood): typing queues no server request. An explicit submission fetches the first page, then the test requests a second page and opens an uncached hit through `/context`.

The default run also exercises [interrupted enrollment](../app/synapse_enrollment.blood) and [cleanup after saving the verified identity](../app/synapse_enrollment_cleanup.blood). The [QR scenario](../app/synapse_qr.blood) uses a signed display and an unsigned reader. It converts the displayed modules to PNG in memory, bypassing the desktop file picker. The [sharing scenario](../app/synapse_sharing.blood) signs the second device separately, grants access on both sides, cancels and repeats a request, approves delivery, reopens the vault, restores history and forgets the key. It checks that replacement keys cannot inherit a grant.

A separate [upgrade check](../app/synapse_upgrade.blood) reopens a saved cursor with missing notice tags, MatrixRTC slots and pin identifiers. It sends a message during recovery and checks the worker, the desktop and the reopened database. [Startup tests](../app/rtc_upgrade_tests.blood) cover the fallback to incremental sync when the server cannot return full state.

The [attachment test](../app/synapse.blood) delays an encrypted upload acknowledgement until the sender cancels. It then sends a second attachment and reloads the sender’s state from disk after upload and again after discarding the room event response. Sync must clear the outbox. The recipient must decrypt exactly one copy of the second file and see no message for the cancelled upload. Both reloads happen in one client process.

On Linux, use a fresh network namespace with only loopback, Python 3 and `synapse_homeserver` on `PATH`. Fetch the locked Blood packages first. With unprivileged user namespaces and `iproute2`:

```sh
unshare --user --map-root-user --net -- sh -ec '
  ip link set lo up
  exec python3 -IB scripts/test-synapse.py
'
```

The [launcher](../scripts/test-synapse.py) refuses other interfaces, runs Synapse on `127.0.0.1` and removes the temporary homeserver and client files on exit. The default scenario uses Atrium on both ends and keeps credentials in memory. It also checks device revocation, queued work through token rotation and refresh expiry. To check a different boundary, replace the `exec` line above with one of these commands.

| Command inside the namespace | What it checks |
| --- | --- |
| `exec python3 -PB scripts/test-synapse.py --sliding` | A fresh device [opens a Sliding Sync window](../app/synapse_sliding.blood), subscribes to a room and expands the timeline. See [protocol limits](sliding-sync.md). The desktop uses classic sync. |
| `exec python3 -IB scripts/test-synapse.py --interop` | A [separate Python peer](../scripts/synapse_peer.py) exchanges messages, edits, mentions, reactions and thread replies with [Atrium’s worker and reducer](../app/interop.blood). Also checks unknown message types and offline reopen as described below. |
| `exec python3 -PB scripts/test-synapse.py --vodozemac` | The same exchange in an encrypted room, followed by a same-account SAS comparison. Use a private environment containing [python-vodozemac 0.10.0](../scripts/synapse_vodozemac.py). |
| `exec python3 -IB scripts/test-federation.py` | Two [Synapse servers](../scripts/test-federation.py) federate over TLS. The test covers v12 joins by remote alias and invitation, encrypted messaging, key delivery and a [v11 → v12 upgrade](../app/synapse_upgrade_alias.blood). Both servers resolve the transferred alias. The remote client observes the tombstone, fails to join by bare ID, then joins by alias and verifies the predecessor and canonical alias. Requires OpenSSL 3. |

The [federation ACL check](../app/synapse_server_acl.blood) uses distinct loopback addresses (`127.0.0.1` and `127.0.0.2`) because room ACLs match hosts without ports. The remote user joins a public v12 room and leaves. When the origin excludes the remote server, the alias still resolves but the join returns `403 M_FORBIDDEN`. The same user can join again after the origin changes the rule. The SDK reads back each ACL and checks its event ID.

In both peer modes, the Python client edits text into an unknown subtype and sends replies with misleading media fields and spoilers. [Atrium checks](../app/interop.blood) literal bodies, edited quotes, hidden spoilers and empty media fields live and again when a new worker opens the cache with Synapse stopped. After restart, incremental sync must deliver the new event without replaying prior events. The Atrium process stays running.

The [peer](../scripts/synapse_peer.py) also replaces one file and removes the source from another. Atrium checks both original event IDs, including after offline reopen and a further edit on incremental sync. Only the current URL, filename, size and encryption metadata may reach the transfer lookup. The encrypted fixture checks descriptor selection using opaque bytes. The separate [attachment test](../app/synapse.blood) downloads and decrypts a real payload.

In the encrypted run, [a second Python device](../scripts/synapse_vodozemac.py) signs in to the worker’s account and initiates verification. [Atrium](../app/interop.blood) compares all three decimal values and all seven emoji indices over a private pipe before confirming. Both sides check the device keys and exchange `done`. The account’s cross-signing status must stay unchanged.

The peers also exchange `m.sticker` events with different uploaded PNG URLs. Both check the exact fallback text and metadata. The encrypted case protects the room events; the two one-pixel PNG uploads are ordinary sticker assets. With automatic media loading off, the test rejects any queued network download command.

The Python peer requires five distinct event IDs. The message, edit, thread reply and sticker must keep their order. A [queued sync](../app/reaction_lifetime_tests.blood) can delay the reaction until the worker has checked room membership, so the peer checks its target and key independently.

Tested with Synapse 1.165.0 and Blood 0.0.28. These command-line scenarios use local HTTP for client connections. The peer exercises a specific set of Matrix operations; testing other desktop clients is a separate step.

## Optional Linux voice calls

On x86-64 Linux, build the voice package from the repository root:

```sh
nix build --offline -f . voice
./result/bin/atrium
```

Offline builds require the pinned inputs in the Nix store. Run the wrapper in `bin` so GStreamer finds the packaged plugins and scanner. The default Nix package and Flatpak omit voice. A generic Blood build without GStreamer headers still links and explains the missing support when you choose **Voice**.

In an invite-only room with two joined members, choose **Voice** and check the full Matrix ID and encryption status. **Listen for calls** watches only that room while it stays open. **Call** or **Accept** permits a peer connection and microphone use. A connection can expose your IP address. In a plaintext room, homeservers can read call details. Encrypted rooms do not establish that the other device is trusted.

The [keyboard tests](../app/voice_keyboard_tests.blood) cover Shift+F9, focus return and new invitations while typing. The [call](../app/voice_guard_tests.blood) and [voice message](../app/note_guard_tests.blood) tests check that queued input cannot authorize a new review. On Wayland, a review needs two successful submissions of the same controls across a compositor callback. [Frame tests](../app/profile_query_view_tests.blood) cover skipped submissions and retries. A callback establishes compositor progress; it cannot tell us when someone saw the frame.

The [audio device picker](voice-devices.md) lists direct ALSA endpoints on request. [Synthetic device tests](../app/voice_tests.blood) exercise removal, cancellation and muting while a microphone or output opens. They leave physical driver behavior untested.

The voice package uses GStreamer 1.28.9, the base, good and bad plugin sets, and libnice. Its check phase enables the [two-peer Opus test](../app/voice_tests.blood). To repeat just that test in a media-enabled build environment with an isolated loopback interface:

```sh
ATRIUM_VOICE_LOOPBACK=1 BLOOD_NO_VERDICT_CACHE=1 \
  ./scripts/test.sh app/voice_tests.blood -k 'voice loopback'
```

The test exchanges audio in both directions using synthetic sources and fake sinks. It needs no account, homeserver or audio device. [Worker tests](../app/call_worker_tests.blood) exercise Matrix signalling separately.

To run both together, add Synapse and Python to the isolated voice build environment:

```sh
ATRIUM_VOICE_LOOPBACK=1 python3 -IB scripts/test-voice-synapse.py
```

The [call scenario](../scripts/test-voice-synapse.py) creates two accounts on a temporary Synapse server. It repeats a call in a plaintext room and a Megolm room, checking consent, early and late ICE candidates, decoded Opus audio in both directions, hangup and the event types stored by Synapse. It drives the [two workers](../app/synapse_voice_worker.blood) one poll at a time and uses [synthetic audio](../app/synapse_voice_media.blood). The desktop controls and concurrent polling need separate tests.

To run the [X11 desktop call scenario](../scripts/test-desktop-calls.py) in the isolated [desktop test environment](#desktop-integration-tests) with GStreamer 1.28.9, Synapse and Python (loopback only, no displays, buses, audio/video/GPU device nodes or real audio endpoints):

```sh
python3 -IB scripts/test-desktop-audio.py calls
```

The [audio fixture driver](../scripts/test-desktop-audio.py) copies `workspace.blood`, `package.lock`, `app/`, `bench/` and `sdk/` source files (excluding caches, non-regular entries and symlinks) into a temporary directory, adds `-DATRIUM_TEST_CALL_X11` to the copied `app/package.blood`, builds a release binary offline with a fresh sibling `BLOOD_CACHE_DIR`, clears `BLOOD_DB` and `BLOOD_OBJ_CACHE`, runs `scripts/test-desktop-calls.py` and removes the temporary directory on exit. It keeps the prefetched package cache as a read-only input (`BLOOD_PKG_CACHE`, or the original `BLOOD_CACHE_DIR/v1/pkgs`, absolute `XDG_CACHE_HOME/blood/v1/pkgs`, or `HOME/.cache/blood/v1/pkgs`); run `blood pkg fetch` first. The manual entrypoint `python3 -IB scripts/test-desktop-calls.py /path/to/atrium-test-calls` stays available for a separately built `ATRIUM_TEST_CALL_X11` binary. `ATRIUM_TEST_CALL_X11` and `ATRIUM_TEST_VOICE_X11` are mutually exclusive; both fixtures reject ordinary binaries and binaries carrying the other fixture's marker.

[Call history tests](../app/call_history_tests.blood) cover missed calls, interrupted saves and ignore changes. [Membership tests](../app/call_membership_tests.blood) check that a detected rejoin invalidates old entries and active controls. The X11 fixture covers only two Atrium peers on loopback with synthetic audio, no TURN traversal, no hardware devices and no independent client; encrypted-room checks inspect only Synapse signaling envelope metadata, never plaintext SDP or candidates. An earlier intermittent worker failure (`Native call worker failed before teardown`) remains undiagnosed; report it rather than treating a rerun as a root-cause fix.

## Voice messages on Linux

The [voice package](#optional-linux-voice-calls) also supports voice messages. In an empty room composer, choose the waveform, check the room and encryption status, then choose **Record** to turn on the microphone. **Stop** opens the review. Choose **Play** to listen, **Cancel** to discard, or **Send** to queue the upload. Opening the recorder never starts capture. Listening for calls, calling and recording are mutually exclusive.

Recording stops at two minutes. Clips shorter than half a second or larger than 4 MiB are rejected. Unsent recordings stay in memory and are discarded when you leave the room, change sessions, hide the window or quit. After **Send**, the protected attachment journal handles retries and restarts. In an unencrypted room the media server receives the audio in plaintext.

Recorded previews and received clips use a single player. **Pause** keeps your position. **Resume** continues from there and **Stop** ends playback. Playback also stops after five minutes of accumulated pause time. The [native tests](../app/voice_note_tests.blood) cover pause, resume and cancellation with synthetic audio.

The [SDK](../sdk/attachment.blood) sends `m.room.message` with `msgtype: m.audio`, `info.duration` in milliseconds, `org.matrix.msc3245.voice: {}` and an `org.matrix.msc1767.audio` object containing duration and waveform. Clients without voice-specific rendering can read the audio attachment. Atrium plays Ogg Opus directly in memory when you click a voice card. It checks encrypted attachments before playback. Other codecs and longer recordings are outside the current player’s limits. Generic builds and Flatpak show voice messages without recording or playback controls.

To test in the same isolated media environment as the call tests:

```sh
ATRIUM_VOICE_LOOPBACK=1 BLOOD_NO_VERDICT_CACHE=1 \
  ./scripts/test.sh app/voice_note_tests.blood app/note_runtime_tests.blood \
  app/note_download_tests.blood app/note_guard_tests.blood sdk/voice_note_tests.blood
```

The native test uses `audiotestsrc` and `fakesink`. The other tests use headless controls, fixture bytes and stubbed HTTP. They require no devices, account or homeserver.

To run the [X11 voice scenario](../scripts/test-desktop-voice.py) using the same isolated media environment and [audio fixture driver](#optional-linux-voice-calls):

```sh
python3 -IB scripts/test-desktop-audio.py voice
```

The manual entrypoint `python3 -IB scripts/test-desktop-voice.py /path/to/atrium-test-voice` stays available for a separately built `ATRIUM_TEST_VOICE_X11` binary. `ATRIUM_TEST_VOICE_X11` forces synthetic voice messages, disables real call devices and cannot be combined with `ATRIUM_TEST_CALL_X11`. Keep both test macros out of distributed packages.

The scenario records and discards a clip, then previews a second recording, pauses, resumes and stops it while paused. Synapse must show no upload before **Send**, then exactly one matching the `m.audio` event. A second account downloads the Ogg Opus bytes and checks the advertised duration. This run uses a plaintext room, synthetic audio and no physical audio devices or independent client.

## macOS builds

[Build the app](../README.md#build-and-run) on an Apple Silicon Mac with the Xcode Command Line Tools. The [build script](../scripts/build-app.sh) signs and verifies both bundles. For release builds it also checks arm64 and the macOS 15 deployment target. For distribution, follow the [Developer ID packaging and notarization guide](macos-release.md).

```sh
./scripts/build-app.sh --dev
./atrium --login
./atrium --demo --dark --width 1360 --height 860 --frames 6 --screenshot /tmp/atrium.png
./scripts/build-app.sh --release
```

## Linux builds

On x86-64 Linux, the [Nix package](../default.nix) builds the native Wayland and X11 client with the pinned Blood toolchain, wgpu-native and Vulkan. It includes both Unifont emoji faces and the clipboard helpers. Use a graphical session with a Vulkan driver, a desktop portal backend and an unlocked Secret Service keyring. Demo mode works without a keyring.

```sh
nix build --no-link --print-out-paths -f .
nix build --no-link -f . tests.graphics
```

The [graphics test](../scripts/test-graphics.py) uses software Vulkan, Xvfb and headless Weston. It checks deterministic 1× and 2× captures, input, window identity, redraw and shutdown. It runs without a logged-in desktop. Generic Linux CI checks that the program links; the Nix test exercises the graphical build. See the [Flatpak instructions and runtime checks](flatpak.md) and [desktop benchmarks](desktop-benchmarks.md).

The [search field test](../app/search_consent_tests.blood) checks logical text after paste, IME input, selection, copy and submission. The [Linux editor tests](../app/search_editor_tests.blood) exercise dragging across mixed scripts, caret movement, deletion and preedit cancellation. The graphics test changes one digit at a time and compares pixels. It requires `12345`, `١٢٣٤٥` and `۱۲۳۴۵` to keep their order beside Arabic text. Caret positions within complex ligatures remain approximate.

### Desktop integration tests

Run these separately from the fast Blood tests. Use a disposable Linux environment with only loopback, the compiler and dependencies from the [Linux package](../nix/atrium.nix). Set `binary` to the absolute path of the graphical executable. With Nix, build it before entering the isolated environment:

```sh
binary="$(nix build --no-link --print-out-paths -f .)/bin/atrium"
```

| Command | What it checks |
| --- | --- |
| `python3 -IB scripts/test-graphics.py "$binary"` | Offscreen scenes, including English and French at 160% zoom in a 960×640 window, and X11 and Wayland presentation. Add `--offscreen-only` for snapshots alone. |
| `python3 -IB scripts/test-clipboard.py "$binary"` | External owners, Unicode, copy, cut, PNG attachments and file confirmation on X11 and Wayland. |
| `python3 -IB scripts/test-zoom.py "$binary"` | Interface zoom and saved display settings. |
| `ATRIUM_MEDIA_RENDER=1 BLOOD_NO_VERDICT_CACHE=1 ./scripts/test.sh app/inline_cache_tests.blood app/avatar_gpu_tests.blood` | Offscreen texture uploads: distinguish square avatars, ordinary images and encrypted attachments sharing one URL. |
| `python3 -IB scripts/test-keyring.py` | Save, restore and remove binary credentials with an isolated GNOME Keyring. |
| `python3 -PB scripts/test-keyring-bus.py` | Dismissed and stalled prompts on a private D-Bus. |
| `python3 -PB scripts/test-services.py` | Desktop portals and notifications with test services on a private D-Bus. |
| `python3 -IB scripts/test-desktop.py "$binary"` | Graphical sign-in, room navigation, replies, sign-out and bidirectional encrypted messages between two desktops. Checks offline restoration after shutdown. |
| `python3 -IB scripts/test-thread-window.py "$binary"` | [Demo thread](../scripts/test-thread-window.py) on X11 and Wayland: detach, edit, dock, reopen and check clipboard ownership. |
| `python3 -IB scripts/test-desktop.py "$binary" --thread-window` | Separate [X11 Synapse scenario](../scripts/test-desktop.py): a second account receives the detached reply with the correct `m.thread` root, then the original room draft as an ordinary message. |
| `python3 -IB scripts/test-desktop-transfer.py "$binary"` | [X11 Synapse download](../scripts/test-desktop-transfer.py): cancel with Shift+F8, retry, kill the client mid-request, restart and retry. A stand-in for `xdg-open` checks the complete file at handoff. |
| `python3 -IB scripts/test-desktop-link.py "$binary"` | [X11 link consent](../scripts/test-desktop-link.py): cancel, select the second URL, authorize one authenticated request, then verify that redaction closes the preview. The HTTPS proxy forwards ordinary traffic to Synapse and supplies preview capability and content. No site lookup, image request or browser launch. Requires Clang, `dbus-monitor` and Python `cryptography`. |
| `python3 -IB scripts/test-desktop-search.py "$binary"` | [Two X11 profiles](../scripts/test-desktop-search.py) on Synapse: cancel, decline, accept and compare separate local results. A restart or account switch invalidates earlier consent. The offer leaves focus unchanged and saves nothing automatically. A closed target stays closed. The test fails on `/search`, URL previews or room message sends. |
| `python3 -IB scripts/test-desktop-inbox.py "$binary"` | [Two X11 Inboxes](../scripts/test-desktop-inbox.py) on Synapse: verify refusal, reciprocal approval, different counts, idle expiry after 30 seconds, account replacement, explicit switching and a closed peer. The fixture checks that an invitation stays pending. |
| `python3 -IB scripts/test-desktop-wayland.py "$binary"` | [Two Wayland kiosks](../scripts/test-desktop-wayland.py): Weston emits the review and approval key presses while Atrium is stopped. The panel must still need approval on resume. Check unchanged counts before manual refresh, different peer totals and revocation on dismissal. |

Run the Wayland scenario only in a private environment with trusted processes. It enables Weston’s debug protocol and subscribes with `weston-debug` after login. The test checks key delivery at the compositor and samples the visible result. [Headless tests](../app/profile_query_view_tests.blood) control when Atrium consumes input relative to each frame.

The display tests use Xvfb, `xvfb-run`, `xdotool`, `xprop`, Weston, Mesa’s Vulkan driver, ImageMagick, `wl-clipboard` and `xclip`. The service tests build probes with Blood. Install D-Bus, GNOME Keyring and Python with Jeepney for the private services. The signed-in desktop tests also require Synapse. Check native macOS window and clipboard behavior separately. Use synthetic profiles only.

To sample idle cost, run `ATRIUM_THREAD_IDLE=1 python3 -IB scripts/test-desktop.py "$binary" --thread-window`. With the thread docked and again with it detached, the script waits four seconds, then samples Linux `/proc` for ten seconds. It reports process CPU use and voluntary context switches per second on the main thread. These X11 timings are specific to this workload.

The Synapse download test pauses after the client acknowledges half the response. It checks private staging, cleanup on restart and the exact bytes passed to the stand-in viewer. The loopback client buffers responses, so the temporary file can still be empty. To check that partial bytes reach disk and a second writer cannot interfere, run the [native Linux test](../app/transfer_integration_tests.blood) with stubbed HTTP:

```sh
ATRIUM_TRANSFER_INTEGRATION=1 BLOOD_NO_VERDICT_CACHE=1 \
  ./scripts/test.sh app/transfer_integration_tests.blood --engine native
```

For a repeatable CPU measurement of room and timeline layout, run `blood --frozen run --release atrium.list_bench.main` in the same graphical build environment. This uses synthetic headless scenes and excludes GPU presentation and server activity. Use the [desktop workload](desktop-benchmarks.md) to measure visible changes.

## Desktop support

| Service | macOS 15+ on Apple Silicon | Linux x86-64 |
| --- | --- | --- |
| Rendering | Metal | Vulkan on Wayland or X11 |
| Account data | `~/Library/Application Support/Atrium` | `$XDG_STATE_HOME/Atrium` |
| Preferences | Same directory as account data | `$XDG_CONFIG_HOME/Atrium` |
| Credentials | Keychain | Secret Service via libsecret |
| Notifications | User Notifications | Desktop Notifications over D-Bus |
| Attachments | Native file panels, open or reveal | File chooser and open or reveal through desktop portals |

On Linux the default state and configuration roots are `~/.local/state` and `~/.config`. Atrium blocks sign-in if it cannot open protected storage. The Linux desktop entry registers `matrix:` links. Atrium asks before navigating and requires a separate confirmation to join a room.

## CI

[Linux](../.github/workflows/ci.yml) runs checks and release linking in parallel on pull requests and pushes to `main`, skipping documentation-only changes. Both jobs verify the compiler archive and fetch locked dependencies before going offline. Owner pushes to `main` save compiler objects. Pull requests can reuse them. CI runs every test afresh.

[macOS](../.github/workflows/macos.yml) runs on `main` for changes to platform integration, build and packaging scripts, the app icon or package inputs. It runs [offline packaging tests](../scripts/test-package-macos.py) with mock Apple tools, runs the Blood suite and verifies the ad hoc signatures on development and release bundles. CI never submits a release to Apple. Manual runs offer macOS 26 (default) or 15.

Both workflows run on `v*` tags. Use **Run workflow** to check a branch with a cold cache.
