# Matrix SDK comparison sources

[SDK comparison](../sdk/README.md#sdk-comparison) · [Matrix v1.20 coverage](matrix-coverage.md)

The tables compare public APIs in the [Blood package](../sdk/), [matrix-rust-sdk at `760b1864`](https://github.com/matrix-org/matrix-rust-sdk/tree/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc) (`matrix-sdk` and `matrix-sdk-ui`) and [matrix-js-sdk at `2675f824`](https://github.com/matrix-org/matrix-js-sdk/tree/2675f8248baa189c245cf624463ac98398856a5d). Ratings come from source inspection. The comparison excludes features implemented by client apps or available only through a separate library.

- ✅ A public SDK method or typed event supports the operation. This includes [Ruma event types][r-reexport] that the [Rust SDK re-exports][r-common]. It may require a compatible server, build option or persistent store.
- 🧪 The SDK labels the feature experimental or uses an unstable API or protocol.
- ❌ No dedicated API found. Generic HTTP, JSON and [arbitrary Ruma requests][r-raw] don’t count.

## Sign-in and devices

- **Blood:** [Discovery][b-discover], [registration][b-register], [OpenID tokens][b-openid], [password login][b-password], [login tokens][b-token], [token refresh][b-refresh] and [logout][b-logout]. Build a [loopback SSO redirect][b-sso] or use [native OAuth with PKCE][b-oauth] and [exchange the code][b-exchange]. OAuth requires HTTPS, dynamic registration and endpoints on the issuer’s origin. [Save each rotated grant before verifying the device][b-rotate]. [List and rename devices][b-devices] or [remove another device][b-delete-device] with password authentication when required.
- **Rust:** [Discovery][r-discover], [registration][r-register], [password login][r-password], [login tokens][r-token], [SSO redirects][r-sso], [OAuth][r-oauth], [refresh][r-refresh], [logout][r-logout], [OpenID][r-openid], [device list][r-devices], [rename and delete][r-manage].
- **JS:** [Discovery][j-discover], [registration][j-register], [password login][j-password], [login tokens][j-token], [SSO redirects][j-sso], [OAuth][j-oauth], [refresh][j-refresh], [logout][j-logout], [OpenID][j-openid], [device list][j-devices], [rename and delete][j-manage].

## Sync and search

- **Blood:** Fetch a [single batch][b-sync] or use the [managed sync loop][b-loop] with bounded retries. The loop advances its cursor after the callback succeeds. The app decides when to [apply a batch][b-apply] and persist it. See [filters][b-filter], [history][b-pages], [events and context][b-context], [relations][b-relations] and [timestamp lookup][b-time]. [Local search][b-local] can use an [in-memory index][b-index] of decrypted history. [Server search][b-search] is a separate request.
  - **Sliding Sync:** [Discover the experimental endpoint][b-slide] and [poll a window or subscribe to rooms][b-slide-poll]. The SDK advances its in-memory cursors only after acceptance. Use a separate device and handle partial state in your own store. See [wire compatibility and limits](sliding-sync.md#wire-compatibility-and-limits).
- **Rust:** [Single requests][r-once], [continuous sync][r-loop], [filters][r-filter], [Sliding Sync][r-slide] ([stable and unstable][r-slide-versions]), [history][r-pages], [events][r-event], [context][r-context] and [relations][r-relations]. [Message search][r-search] uses a local index behind [`experimental-search`][r-index]. It does not call `/search`.
- **JS:** [Sync loop][j-loop], [filters][j-filter], [history][j-pages], [events][j-event], [relations][j-relations], [timestamp lookup][j-time] and [server search][j-search]. Enable `timelineSupport` for [`getEventTimeline`][j-context]. Its [initial `/context` request][j-initial-context] uses `limit: 0`. Call [`paginateEventTimeline`][j-paginate] to load neighboring events. [Sliding Sync][j-slide] uses the unstable endpoint.

## Rooms and spaces

- **Blood:** [Public rooms][b-public], [direct rooms][b-dm], [adding a DM to `m.direct`][b-direct-invite], [aliases][b-admin-alias], [state events][b-state], [Space hierarchy][b-space], [tags][b-tag], [replacement room checks][b-upgrade], [upgrading a room][b-room-version] and [history visibility][b-history].
- **Rust:** [Public rooms][r-public], [direct rooms][r-dm], [aliases][r-alias], [state events][r-state], [Space children][r-space], [tags][r-tag], [replacement rooms][r-upgrade] and [history visibility][r-history].
- **JS:** [Public rooms][j-public], [direct rooms][j-dm], [aliases][j-alias], [state events][j-state], [Space hierarchy][j-space], [tags][j-tag], [replacement rooms][j-upgrade], [upgrading a room][j-room-version] and [history visibility][j-history].

## Membership and moderation

- **Blood:** [User search][b-users], [members][b-members], [joining by alias][b-join], [knocking][b-knock], [leaving and forgetting][b-leave], [Matrix ID invitations][b-invite], [email and phone invitations][b-invite-address], [kicks, bans and unbans][b-ban], [power changes][b-power] and [reports][b-report].
- **Rust:** [User search][r-users], [members][r-members], [joining by alias][r-join], [knocking][r-knock], [leaving][r-leave], [forgetting][r-forget], invitations by [Matrix ID][r-invite] or [third-party ID][r-email], [kicks][r-kick], [bans][r-ban], [unbans][r-unban], [power levels][r-power] and [reports][r-report].
- **JS:** [User search][j-users], [members][j-members], [joining by alias][j-join], [knocking][j-knock], [leaving][j-leave], [forgetting][j-forget], invitations by [Matrix ID][j-invite] or [email][j-email], [kicks][j-kick], [bans][j-ban], [unbans][j-unban], [power levels][j-power] and [reports][j-report].

## Messages and calls

- **Blood:** [Markdown formatting][b-markdown], [structured mentions][b-mentions], [replies][b-reply], [thread replies][b-thread], [thread roots][b-roots], [edits][b-edit], [reactions][b-reaction], [redaction][b-redact] and [poll responses][b-poll]. [Schedule a text message][b-delay] within the server’s advertised limits, then [cancel or release it][b-cancel-delay] by ID. Callers must [check room access and encryption][b-delay-room] before scheduling plaintext. If the server [advertises MSC4306][b-subscriptions], callers can [read and change thread subscriptions][b-subscribe]. [MatrixRTC detection][b-rtc] uses the stable v1.20 events and requires an application type. The SDK [encodes and decodes VoIP signals][b-call]. Atrium creates WebRTC offers in its [Linux media adapter](../app/voice.blood).
- **Rust:** [Markdown formatting][r-markdown] requires the `markdown` feature. See [replies, threads and mentions][r-reply], [thread roots][r-roots], [MSC4306 thread subscriptions][r-subscribe], [edits][r-edit], [reactions][r-reaction], [redaction][r-redact], [poll responses][r-poll], [delayed sends][r-delay] and [cancellation][r-cancel-delay]. Rust [detects active MatrixRTC calls][r-rtc] from [membership events][r-rtc-member] using [unstable MSC3401][ruma-rtc], [enabled by the SDK][r-msc]. It also [handles incoming invites][r-incoming-call] and can [decline calls][r-decline]. Its [voice call option][r-widget] configures a [separate widget][r-widget-config].
- **JS:** Callers supply the [formatted HTML][j-html]. [Typed sends][j-send] accept [replies and mentions][j-reply], [edits][j-edit] and [reactions][j-reaction]. See [thread replies][j-thread], [thread roots][j-roots], [redaction][j-redact], [poll responses][j-poll], [delayed sends][j-delay], [cancellation][j-cancel-delay], [MatrixRTC sessions][j-rtc] and [WebRTC calls][j-call]. The [session manager API][j-rtc-status] is unstable.

Poll responses use [MSC3381 events][j-poll-types]. Blood uses the [Matrix v1.20 delayed event endpoints](https://spec.matrix.org/v1.20/client-server-api/#delayed-events). The Rust and JS versions above use MSC4140.

The VoIP row covers creating a [WebRTC offer and sending `m.call.invite`][j-offer] in the SDK. Blood handles [Matrix signalling](../sdk/calls.blood). Atrium creates offers in its [Linux media adapter](../app/voice.blood).

## Receipts and presence

- **Blood:** [Typing][b-typing], [incoming][b-apply] and [outgoing presence][b-presence], [public, private and threaded receipts][b-receipts], [fully read markers][b-marker], [push rule evaluation][b-push] and [pusher registration][b-pusher]. The store reads [unread flags][b-unread] and [ignored users][b-ignore]. Use [`set_marked_unread`][b-set-unread] and [`update_ignored_user`][b-set-ignore] to change them. Matrix replaces the entire [account data event][b-data]; concurrent writes can still overwrite each other.
- **Rust:** [Typing][r-typing], [incoming][r-in-presence] and [outgoing presence][r-presence], [thread receipts][r-receipts], [public and private receipts, fully read markers][r-marker], [unread flags][r-unread], [ignore list checks][r-ignore] and [updates][r-set-ignore], [push actions][r-push] and [pushers][r-pusher].
- **JS:** [Typing][j-typing], [incoming][j-in-presence] and [outgoing presence][j-presence], [public and threaded receipts][j-receipts], [read markers][j-marker], [typed unread flags][j-unread] via [room account data][j-data], [ignored users][j-ignore], [push actions][j-push] and [pushers][j-pusher]. Enable [`threadSupport`][j-threads] for threaded receipts. The SDK labels [private receipts][j-private] experimental and [checks server support][j-marker] when setting read markers.

## Media and emoji

- **Blood:** [Upload][b-upload], [authenticated downloads and thumbnails][b-download], [attachment encryption and decryption][b-file], [stickers][b-sticker], [shortcode expansion][b-shortcode], [room image packs][b-images] and [legacy `im.ponies.*` packs][b-packs]. The registry keeps [recent shortcodes][b-recent] locally. [Account data updates][b-emoji] support Unicode emoji recents and pack subscriptions.
- **Rust:** [Upload][r-upload], [authenticated downloads][r-download], [thumbnails][r-thumb], [attachment encryption][r-file], [decryption][r-decrypt] and [stickers][r-sticker]. The [pack registry][r-packs] uses [stable names][r-pack-names] from the [pinned Ruma version][r-lock]: [`m.room.image_pack`][ruma-state] and [`m.image_pack.rooms`][ruma-account]. Use [`set_account_data`][r-account] with [`RecentEmojiEventContent`][ruma-recent] for `m.recent_emoji`. The [experimental helper][r-recent] writes `io.element.recent_emoji`.
- **JS:** [Upload][j-upload] and [stickers][j-sticker]. The SDK [builds media and thumbnail URLs][j-urls]. The caller [fetches the bytes with authorization][j-fetch] and handles attachment encryption and decryption. The SDK defines [encrypted file metadata][j-file] and accepts [`m.recent_emoji`][j-recent] in [account data][j-account].

## Delivery and storage

A persistent store can restore unsent messages after restart. An SDK that resumes the queue can retry them without a separate call for each message.

- **Blood:** [Local echoes][b-echo] and [transaction matching][b-match] live in the store. `matrix.outbox` supports [one retry after a transient failure][b-retry], [cancellation before dispatch][b-cancel] and [protected snapshots][b-queue] of unsent text, replies and [drafts][b-draft]. [Load the queue][b-resume], reconcile it with sync and [dispatch ready messages][b-dispatch] in room order. The client supplies storage, encryption and transport for each send. Atrium has a [separate attachment journal](../app/journal.blood). The [protected SQLite store][b-db] encrypts [individual records][b-at-rest].
- **Rust:** [Local echoes][r-echo], [transaction matching][r-match], [cancellation][r-cancel] and [room drafts][r-draft]. The [queue][r-queue] retries transient failures. To resume after restart, reopen a room queue or call [`respawn_tasks_for_rooms_with_unsent_requests`][r-resume]. [SQLite and IndexedDB][r-store] are build options. [SQLite encryption][r-at-rest] takes a key or passphrase.
- **JS:** [Local echoes][j-echo], [transaction matching][j-match], [automatic retries][j-retry] with the [default scheduler][j-scheduler] and [cancellation][j-cancel]. For persistence, use `PendingEventOrdering.Detached` and [start the IndexedDB store][j-store]. [Saved messages][j-queue] come back as [`NOT_SENT`][j-restore]. Call [`resendEvent`][j-resend] for each. Without [`pendingEventsKey`][j-pending], pending content can persist in plaintext even in encrypted rooms. See [built-in stores][j-stores].

## Encryption and recovery

- **Blood:** [Megolm room events][b-room] and [Olm encryption][b-device] for [to-device messages][b-send-device]. [Start or accept SAS][b-sas] and [advance the exchange][b-sas-step]. The client displays the comparison and checks the [verified keys][b-sas-result] against the current device. [Save and recheck device evidence][b-trust] separately from account trust. For a new identity, [prepare cross-signing][b-cross], protect the seeds, then [publish and verify the signatures][b-publish].
  - **QR verification:** [Check the session and both devices][b-qr-query] against independently authenticated identity keys, [start or accept a request][b-qr], then [advance the exchange][b-qr-step]. The caller renders or scans a single binary segment and asks for in-person confirmation on the display side. [Record the comparison][b-remember-qr] against freshly checked keys on the same account.
  - **Recovery:** [Prepare secret storage][b-prepare-storage] and [publish after confirmation][b-advance-storage], or [coordinate first-time setup][b-enroll] with a saved recovery key and protected checkpoints. [Select a verified backup version][b-version], [upload encrypted sessions][b-upload-backup] or [resume incremental backup][b-sync-backup]. To restore, [read secret storage][b-secret], decrypt a [downloaded backup][b-restore] or [encrypted export][b-keyfile] and [import the sessions][b-backup-import]. The caller downloads the backup and persists checkpoints.
  - **Existing identity:** [Verify recovery][b-verify-recovery] with a saved recovery key or passphrase. The result reports the signing identity, whether it signed this device and any matching backup. This check leaves the device signatures and room keys unchanged.
  - **Key sharing:** [Request a backup key][b-request-key] from another cross-signed device on the same account. After explicit approval, [prepare the encrypted reply][b-share-key], persist the updated Olm state, then [send the prepared transaction][b-share-send]. On receipt, [save the verified key before accepting it][b-share-receive]. The caller handles replay across restarts.
- **Rust:** [Room encryption][r-room], [custom to-device messages][r-device], [cross-signing][r-cross], [SAS and QR verification][r-verify], [secret storage][r-secret], [backup uploads][r-backup], [backup restoration for one room][r-restore] or [all rooms][r-restore-all], and [encrypted key file import][r-keyfile]. Enable `qrcode` for QR verification and `experimental-send-custom-to-device` for custom encrypted sends. The lower-level `matrix-sdk-crypto` crate also exposes [per-device encryption][r-raw-device]. File import is unavailable on WebAssembly.
- **JS:** [Initialize Rust crypto][j-crypto] for [room encryption][j-room], [to-device messages][j-device], [cross-signing][j-cross], [SAS and QR verification][j-verify], [secret storage][j-secret], [backup uploads][j-backup] and [restoration][j-recover]. The [room-key API][j-keyfile] accepts session objects or plaintext JSON. The caller decrypts exported key files.

[b-admin-alias]: ../sdk/room_admin_api.blood#L40-L75
[b-openid]: ../sdk/identity.blood#L68-L90
[b-invite-address]: ../sdk/identity.blood#L118-L145
[b-subscriptions]: ../sdk/thread_subscriptions.blood#L8-L29
[b-subscribe]: ../sdk/thread_subscriptions.blood#L98-L111
[b-rtc]: ../sdk/rtc_store.blood#L262-L296
[b-call]: ../sdk/calls.blood#L121-L166
[b-cross]: ../sdk/cross_signing.blood#L337-L369
[b-publish]: ../sdk/cross_signing.blood#L484-L555
[b-trust]: ../sdk/peer_trust.blood#L177-L248
[b-remember-qr]: ../sdk/peer_trust.blood#L186-L195
[b-verify-recovery]: ../sdk/verified_recovery.blood#L179-L210
[b-prepare-storage]: ../sdk/secret_storage.blood#L118-L164
[b-advance-storage]: ../sdk/secret_storage.blood#L311-L319
[b-qr-query]: ../sdk/qr_query.blood#L3-L30
[b-qr]: ../sdk/qr_verification.blood#L117-L156
[b-qr-step]: ../sdk/qr_verification.blood#L282-L317
[b-enroll]: ../sdk/recovery_enrollment.blood#L469-L530
[b-request-key]: ../sdk/secret_sharing.blood#L283-L309
[b-share-key]: ../sdk/secret_sharing.blood#L408-L441
[b-share-send]: ../sdk/secret_sharing.blood#L260-L281
[b-share-receive]: ../sdk/secret_sharing.blood#L473-L507
[b-version]: ../sdk/backup.blood#L127-L168
[b-upload-backup]: ../sdk/backup.blood#L274-L306
[b-sync-backup]: ../sdk/backup_sync.blood#L208-L231
[b-apply]: ../sdk/store.blood#L367-L394
[b-at-rest]: ../sdk/secure_store_tests.blood#L48-L81
[b-backup-import]: ../sdk/recovery.blood#L638-L660
[b-ban]: ../sdk/api.blood#L1687-L1715
[b-cancel]: ../sdk/outbox_queue.blood#L6-L20
[b-cancel-delay]: ../sdk/delayed.blood#L102-L111
[b-context]: ../sdk/client.blood#L79-L98
[b-data]: ../sdk/api.blood#L1744-L1769
[b-db]: ../sdk/secure_store.blood#L442-L459
[b-delay]: ../sdk/delayed.blood#L16-L50
[b-delay-room]: ../sdk/delayed.blood#L113-L130
[b-device]: ../sdk/crypto_megolm.blood#L757-L773
[b-direct-invite]: ../sdk/direct.blood#L3-L33
[b-discover]: ../sdk/api.blood#L663-L682
[b-dispatch]: ../sdk/outbox.blood#L83-L120
[b-dm]: ../sdk/api.blood#L1623-L1652
[b-download]: ../sdk/api.blood#L1878-L1919
[b-draft]: ../sdk/outbox_queue.blood#L30-L37
[b-echo]: ../sdk/store.blood#L659-L692
[b-edit]: ../sdk/api.blood#L1429-L1443
[b-file]: ../sdk/crypto_media.blood#L7-L58
[b-filter]: ../sdk/client.blood#L46-L58
[b-history]: ../sdk/room_policy.blood#L48-L56
[b-emoji]: ../sdk/emoji_api.blood#L63-L111
[b-exchange]: ../sdk/oauth_tokens.blood#L74-L89
[b-rotate]: ../sdk/oauth_tokens.blood#L91-L108
[b-ignore]: ../sdk/store.blood#L145-L169
[b-images]: ../sdk/image_registry.blood#L16-L40
[b-loop]: ../sdk/sync_loop.blood#L56-L100
[b-slide]: ../sdk/sliding.blood#L54-L78
[b-slide-poll]: ../sdk/sliding.blood#L184-L211
[b-oauth]: ../sdk/oauth.blood#L110-L177
[b-register]: ../sdk/accounts.blood#L165-L241
[b-invite]: ../sdk/api.blood#L1675-L1685
[b-join]: ../sdk/join.blood#L3-L39
[b-keyfile]: ../sdk/recovery.blood#L545-L634
[b-knock]: ../sdk/room_admin_api.blood#L82-L93
[b-leave]: ../sdk/api.blood#L1606-L1620
[b-index]: ../sdk/local_search.blood#L207-L223
[b-local]: ../sdk/store.blood#L1469-L1503
[b-logout]: ../sdk/api.blood#L829-L835
[b-markdown]: ../sdk/format.blood#L2601-L2628
[b-marker]: ../sdk/api.blood#L1568-L1594
[b-match]: ../sdk/store.blood#L768-L788
[b-members]: ../sdk/client.blood#L68-L77
[b-mentions]: ../sdk/api.blood#L1369-L1393
[b-packs]: ../sdk/emote_registry.blood#L3-L14
[b-pages]: ../sdk/client.blood#L19-L29
[b-sso]: ../sdk/login.blood#L95-L106
[b-devices]: ../sdk/devices.blood#L45-L75
[b-delete-device]: ../sdk/devices.blood#L122-L146
[b-password]: ../sdk/api.blood#L723-L747
[b-power]: ../sdk/room_admin.blood#L175-L200
[b-presence]: ../sdk/presence_api.blood#L9-L26
[b-public]: ../sdk/api.blood#L1956-L1976
[b-push]: ../sdk/push_rules.blood#L224-L241
[b-pusher]: ../sdk/push_api.blood#L236-L264
[b-reaction]: ../sdk/api.blood#L1445-L1463
[b-receipts]: ../sdk/api.blood#L1547-L1565
[b-recent]: ../sdk/emote_registry.blood#L223-L238
[b-redact]: ../sdk/api.blood#L1498-L1523
[b-refresh]: ../sdk/api.blood#L776-L827
[b-relations]: ../sdk/client.blood#L99-L110
[b-reply]: ../sdk/api.blood#L1395-L1407
[b-report]: ../sdk/report.blood#L15-L29
[b-restore]: ../sdk/recovery.blood#L482-L537
[b-room]: ../sdk/crypto_megolm.blood#L1188-L1212
[b-room-version]: ../sdk/room_policy_api.blood#L10-L27
[b-roots]: ../sdk/client.blood#L112-L121
[b-poll]: ../sdk/poll.blood#L124-L181
[b-queue]: ../sdk/outbox_queue.blood#L199-L242
[b-resume]: ../sdk/outbox_queue.blood#L245-L307
[b-retry]: ../sdk/outbox.blood#L129-L145
[b-sas]: ../sdk/sas.blood#L193-L225
[b-sas-result]: ../sdk/sas.blood#L90-L99
[b-sas-step]: ../sdk/sas.blood#L473-L502
[b-search]: ../sdk/client.blood#L228-L237
[b-secret]: ../sdk/recovery.blood#L189-L251
[b-send-device]: ../sdk/api.blood#L2144-L2155
[b-set-ignore]: ../sdk/inbox_api.blood#L38-L59
[b-set-unread]: ../sdk/inbox_api.blood#L3-L9
[b-shortcode]: ../sdk/format_tests.blood#L264-L274
[b-space]: ../sdk/client.blood#L123-L133
[b-state]: ../sdk/api.blood#L1717-L1734
[b-sticker]: ../sdk/api.blood#L1465-L1496
[b-sync]: ../sdk/client.blood#L3-L17
[b-tag]: ../sdk/api.blood#L1771-L1788
[b-thread]: ../sdk/api.blood#L1409-L1427
[b-time]: ../sdk/client.blood#L218-L226
[b-token]: ../sdk/api.blood#L750-L773
[b-typing]: ../sdk/api.blood#L1525-L1545
[b-unread]: ../sdk/store.blood#L3022-L3038
[b-upgrade]: ../sdk/room_policy_store.blood#L114-L123
[b-upload]: ../sdk/api.blood#L1808-L1832
[b-users]: ../sdk/api.blood#L2010-L2026

[r-account]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/account.rs#L1078-L1090
[r-alias]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L1824-L1829
[r-at-rest]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-sqlite/src/state_store.rs#L106-L123
[r-backup]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/encryption/backups/mod.rs#L77-L98
[r-ban]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L2089-L2097
[r-cancel]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/send_queue/mod.rs#L3228-L3249
[r-cancel-delay]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L3392-L3428
[r-common]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/lib.rs#L27-L37
[r-context]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L1051-L1071
[r-cross]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/encryption/mod.rs#L1663-L1682
[r-decline]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/calls.rs#L50-L61
[r-decrypt]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/media.rs#L1031-L1049
[r-delay]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/futures.rs#L229-L252
[r-device]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/encryption/mod.rs#L1027-L1061
[r-devices]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L3451-L3455
[r-discover]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/builder/mod.rs#L229-L249
[r-dm]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L2286-L2316
[r-download]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/media.rs#L1003-L1020
[r-draft]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L4145-L4174
[r-echo]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/send_queue/mod.rs#L374-L393
[r-edit]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-ui/src/timeline/mod.rs#L597-L622
[r-email]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L2179-L2191
[r-event]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L854-L870
[r-file]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/encryption/mod.rs#L707-L722
[r-filter]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L2005-L2023
[r-forget]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L3857-L3871
[r-history]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-base/src/room/mod.rs#L376-L390
[r-ignore]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L4350-L4353
[r-in-presence]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-base/src/sync.rs#L46-L59
[r-incoming-call]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-ui/src/timeline/event_handler.rs#L460-L468
[r-index]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/lib.rs#L72-L79
[r-invite]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L2138-L2147
[r-join]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L2138-L2153
[r-keyfile]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/encryption/mod.rs#L1964-L1984
[r-kick]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L2116-L2131
[r-knock]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L4335-L4347
[r-leave]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L474-L481
[r-lock]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/Cargo.lock#L5532-L5536
[r-logout]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L1938-L1951
[r-loop]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L3931-L3944
[r-manage]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L3680-L3709
[r-markdown]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/utils/mod.rs#L231-L242
[r-marker]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L2344-L2361
[r-match]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-ui/src/timeline/controller/mod.rs#L957-L993
[r-members]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L1290-L1301
[r-msc]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/Cargo.toml#L71-L96
[r-oauth]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/authentication/oauth/mod.rs#L1098-L1126
[r-once]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L3831-L3866
[r-openid]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/account.rs#L163-L171
[r-pack-names]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/account.rs#L1159-L1172
[r-packs]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-ui/src/image_packs.rs#L76-L97
[r-pages]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L619-L636
[r-password]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/authentication/matrix/mod.rs#L174-L180
[r-poll]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-ui/src/timeline/event_handler.rs#L443-L458
[r-power]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L3044-L3066
[r-presence]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L944-L970
[r-public]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L2352-L2388
[r-push]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L3791-L3801
[r-pusher]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/pusher.rs#L36-L44
[r-queue]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/send_queue/mod.rs#L19-L51
[r-raw]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L2390-L2408
[r-raw-device]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-crypto/src/identities/device.rs#L483-L515
[r-reaction]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-ui/src/timeline/mod.rs#L686-L696
[r-receipts]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L2301-L2320
[r-recent]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/account.rs#L1558-L1569
[r-redact]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L3491-L3512
[r-reexport]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-common/src/lib.rs#L25-L28
[r-refresh]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L1915-L1930
[r-register]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/authentication/matrix/mod.rs#L599-L615
[r-relations]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L4580-L4597
[r-reply]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/reply.rs#L121-L144
[r-report]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L3969-L3996
[r-restore]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/encryption/backups/mod.rs#L454-L478
[r-restore-all]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/encryption/backups/mod.rs#L857-L876
[r-resume]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/send_queue/mod.rs#L224-L244
[r-room]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/futures.rs#L400-L422
[r-roots]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L4557-L4576
[r-rtc]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-base/src/room/call.rs#L43-L60
[r-rtc-member]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-base/src/room/room_info.rs#L453-L476
[r-search]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/message_search.rs#L133-L175
[r-secret]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/encryption/mod.rs#L2069-L2077
[r-set-ignore]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/account.rs#L1288-L1303
[r-slide]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/sliding_sync/client.rs#L192-L212
[r-slide-versions]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/sliding_sync/client.rs#L41-L56
[r-space]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-ui/src/spaces/room_list.rs#L262-L290
[r-sso]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/authentication/matrix/mod.rs#L87-L115
[r-state]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L3333-L3348
[r-sticker]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-ui/src/timeline/mod.rs#L454-L471
[r-store]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/builder/mod.rs#L302-L355
[r-subscribe]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L4599-L4634
[r-tag]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L1814-L1827
[r-thumb]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/media.rs#L521-L552
[r-token]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/authentication/matrix/mod.rs#L285-L295
[r-typing]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L2222-L2243
[r-unban]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L2105-L2114
[r-unread]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L4014-L4036
[r-upgrade]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-base/src/room/tombstone.rs#L41-L54
[r-upload]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/media.rs#L225-L250
[r-users]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L911-L925
[r-verify]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-crypto/src/verification/mod.rs#L224-L247
[r-widget]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/widget/settings/element_call.rs#L127-L149
[r-widget-config]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/widget/settings/element_call.rs#L177-L192

[ruma-account]: https://github.com/ruma/ruma/blob/94200a9f6db48a55a235259c3de455942c2f9a5f/crates/ruma-events/src/image_pack/rooms.rs#L11-L26
[ruma-recent]: https://github.com/ruma/ruma/blob/94200a9f6db48a55a235259c3de455942c2f9a5f/crates/ruma-events/src/recent_emoji.rs#L9-L28
[ruma-rtc]: https://github.com/ruma/ruma/blob/94200a9f6db48a55a235259c3de455942c2f9a5f/crates/ruma-events/src/enums.rs#L242-L244
[ruma-state]: https://github.com/ruma/ruma/blob/94200a9f6db48a55a235259c3de455942c2f9a5f/crates/ruma-events/src/room/image_pack.rs#L13-L27

[j-account]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L2346-L2363
[j-alias]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L7587-L7599
[j-backup]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/rust-crypto/backup.ts#L425-L475
[j-ban]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4476-L4483
[j-call]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/webrtc/call.ts#L472-L478
[j-cancel]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L2610-L2634
[j-cancel-delay]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L3911-L3924
[j-context]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4859-L4892
[j-cross]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/crypto-api/index.ts#L372-L385
[j-crypto]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/README.md#end-to-end-encryption-support
[j-data]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L2716-L2727
[j-delay]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L3664-L3688
[j-device]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L8860-L8878
[j-devices]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L8050-L8055
[j-discover]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/autodiscovery.ts#L305-L343
[j-dm]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/@types/requests.ts#L200-L229
[j-echo]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L2947-L2964
[j-edit]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/@types/events.ts#L42-L53
[j-email]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4377-L4396
[j-event]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L7315-L7325
[j-fetch]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/README.md#authenticated-media
[j-file]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/@types/media.ts#L20-L53
[j-filter]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L6050-L6063
[j-forget]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4485-L4503
[j-history]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/models/room.ts#L3630-L3636
[j-html]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L3578-L3598
[j-ignore]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L2461-L2488
[j-in-presence]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/sync.ts#L1131-L1147
[j-initial-context]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4824-L4842
[j-invite]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4352-L4367
[j-join]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L2491-L2505
[j-keyfile]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/crypto-api/index.ts#L146-L185
[j-kick]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4524-L4538
[j-knock]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L2560-L2576
[j-leave]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4419-L4425
[j-logout]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L7143-L7165
[j-loop]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/sync.ts#L867-L892
[j-manage]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L8078-L8106
[j-marker]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L7508-L7530
[j-match]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/models/room.ts#L3197-L3207
[j-members]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L7330-L7355
[j-oauth]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/oauth/index.ts#L184-L233
[j-offer]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/webrtc/call.ts#L2138-L2177
[j-openid]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L6147-L6158
[j-pages]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4736-L4775
[j-paginate]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L5256-L5284
[j-password]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L7062-L7075
[j-pending]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/store/indexeddb.ts#L51-L55
[j-poll]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/models/poll.ts#L111-L124
[j-poll-types]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/@types/polls.ts#L80-L86
[j-power]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L2734-L2765
[j-presence]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4694-L4716
[j-private]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4098-L4110
[j-public]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L7564-L7582
[j-push]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4561-L4571
[j-pusher]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L8151-L8160
[j-queue]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/models/room.ts#L2902-L2927
[j-reaction]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/@types/events.ts#L108-L119
[j-receipts]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4030-L4067
[j-recent]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/@types/event.ts#L485-L493
[j-recover]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/crypto-api/index.ts#L675-L691
[j-redact]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L3354-L3380
[j-refresh]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L7003-L7023
[j-register]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L6923-L6944
[j-relations]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L6740-L6763
[j-reply]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/@types/events.ts#L21-L35
[j-report]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L8971-L8983
[j-resend]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L2586-L2599
[j-restore]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/models/room.ts#L535-L554
[j-retry]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/scheduler.ts#L54-L89
[j-room]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/rust-crypto/RoomEncryptor.ts#L316-L341
[j-room-version]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L7357-L7376
[j-roots]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/models/room.ts#L2205-L2224
[j-rtc]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/matrixrtc/MatrixRTCSessionManager.ts#L164-L177
[j-rtc-status]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/matrixrtc/MatrixRTCSessionManager.ts#L38-L45
[j-scheduler]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/matrix.ts#L120-L134
[j-search]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L5882-L5926
[j-secret]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/crypto-api/index.ts#L408-L425
[j-send]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L2810-L2831
[j-slide]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L9122-L9144
[j-space]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L9012-L9033
[j-sso]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L7093-L7108
[j-state]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L7400-L7428
[j-sticker]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L3537-L3569
[j-store]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/store/indexeddb.ts#L421-L438
[j-stores]: https://github.com/matrix-org/matrix-js-sdk/tree/2675f8248baa189c245cf624463ac98398856a5d/src/store
[j-tag]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L2680-L2693
[j-thread]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L2855-L2885
[j-threads]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L9146-L9152
[j-time]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L9226-L9248
[j-token]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L7111-L7137
[j-typing]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4221-L4242
[j-unban]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4505-L4522
[j-unread]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/@types/event.ts#L452-L459
[j-upgrade]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4311-L4337
[j-upload]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L7692-L7702
[j-urls]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4655-L4681
[j-users]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L7669-L7682
[j-verify]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/crypto-api/verification.ts#L119-L154
