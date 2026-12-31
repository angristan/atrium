# Feature comparison sources

The tables compare features in the linked source revisions. **✓** includes features that require a build option, a compatible server or a configured store. **?** means the source was inconclusive.

## Desktop clients

[Desktop comparison](../README.md#desktop-client-comparison) · [Atrium’s Matrix coverage and tests](matrix-coverage.md)

Desktop support requires a graphical client that can sign in. Atrium’s [Linux build and Windows tests](development.md#desktop-support) cover only parts of that path. A native UI renders the main window without an embedded browser. Atrium uses [Blood’s UI toolkit](../app/package.blood) with Metal.

Atrium [encrypts](../app/local.blood) its [drafts and pending sends](../app/journal.blood) and [restores them on restart](../app/journal_tests.blood). In [Settings](../app/settings.blood) you can unignore a user. The emoji preview uses local keys only.

### Element Desktop

[Element Desktop][e-os] runs [Element Web in Electron][e-host]. The same code handles [direct messages][e-dm], [encrypted attachments][e-file], [thread replies][e-threads] and the [cross-room list of unread threads][e-unread].

The composer [saves room drafts][e-draft] as [plain JSON in local storage][e-draft-test]. An [encrypted-room test][e-queue] shows two unsent messages reappearing after reload. The user clicks **Retry all** to send them.

- [Private receipts][e-receipts], [typing][e-typing] and [presence][e-presence]. Element falls back to public receipts on servers without private receipt support.
- [Stickers][e-sticker] and [structured mentions][e-mentions]. Element [renders custom emoji][e-emoji]; sending from an MSC2545 pack is unverified.
- [Ignore and unignore][e-ignore], [room upgrades][e-upgrade] and [history visibility][e-history].
- [Emoji verification][e-sas] and [voice calls][e-call].

### Nheko

Nheko ships [desktop packages][n-os] using [Qt Quick][n-ui]. Its [feature list][n-chat] covers encryption, presence, typing and calls. See also [private chats][n-dm] and [encrypted uploads][n-file].

Nheko [saves pending messages][n-save] and [retries failed sends][n-retry]. When sync returns a nonempty, limited timeline for a room, Nheko [clears that room’s pending queue][n-clear]. Recovery on restart is unverified.

The [composer history][n-draft] doesn’t establish whether Nheko persists or encrypts drafts. Nheko supports [individual threads][n-thread]; a cross-room unread view is unverified.

- [Hidden receipts][n-private] use the [read receipt setting][n-receipts].
- [Stickers][n-sticker], [custom emoji from packs][n-pack] with [inline image markup][n-emoji], and [structured mentions][n-mentions].
- [Ignore and unignore][n-ignore], [room upgrades][n-upgrade] and [history visibility][n-history].
- [Emoji verification][n-sas]. Calls [require GStreamer][n-gst] and [default to off on macOS and Windows][n-call].

## SDKs

[SDK comparison](../sdk/matrix/README.md#sdk-comparison) · [Blood API](../sdk/matrix/api.blood) · [Store tests](../sdk/matrix/store_tests.blood)

A managed sync loop issues successive requests and advances the token. A persistent send queue retains enough data to resend after restart. Atrium implements [the sync loop](../app/worker.blood), [the outbox](../app/journal.blood) and [secret storage recovery](../app/recovery.blood) outside the `matrix` package.

### matrix-rust-sdk

- [One `/sync` request][r-once], [continuous sync][r-loop], [direct rooms][r-dm] and [media uploads][r-upload].
- [Local echoes][r-echo] and [send queue][r-queue]. The queue retries transient failures and can reload persisted requests.
- [Thread receipts][r-thread], [private receipts][r-rr], [typing][r-typing], [ignored users][r-ignore] and [presence][r-presence].
- [Replacement rooms][r-upgrade], [history visibility][r-history] and [mentions in replies][r-mentions].
- [Encryption][r-crypto], [secret storage][r-secret] and [SAS and QR verification][r-verify]. QR support requires the `qrcode` feature.
- [SQLite and IndexedDB][r-store] are separate build options.
- The [call API][r-call] can decline a MatrixRTC notification. Placing a WebRTC voice call through the SDK is unverified.

### matrix-js-sdk

- [Sync loop][j-loop], [direct room creation][j-dm], [media uploads][j-upload], [local echoes and automatic retries][j-send].
- [Detached pending events][j-restore] can [survive reload][j-queue]. The [IndexedDB store][j-pending] encrypts them at rest only when configured with `pendingEventsKey`, even in encrypted rooms.
- [Thread receipts][j-receipts], [private receipts][j-private], [typing][j-typing], [ignored users][j-ignore] and [presence][j-presence].
- [Replacement rooms][j-upgrade], [history visibility][j-history] and [structured mentions][j-mentions].
- [Encryption][j-crypto], [secret storage][j-secret], [SAS and QR verification][j-verify] and [WebRTC voice calls][j-call].
- The [built-in stores][j-stores] include [IndexedDB][j-store] and memory. Applications can supply other backends.

[e-os]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/README.md#L20-L27
[e-host]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/README.md#L70-L76
[e-dm]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/createRoom.ts#L187-L189
[e-file]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/ContentMessages.ts#L309-L347
[e-threads]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/components/structures/ThreadView.tsx#L442-L464
[e-unread]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/components/views/spaces/threads-activity-centre/ThreadsActivityCentre.tsx#L41-L67
[e-draft]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/components/views/rooms/SendMessageComposer.tsx#L526-L583
[e-draft-test]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/components/views/rooms/SendMessageComposer.test.tsx#L231-L263
[e-queue]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/playwright/e2e/room/room-status-bar.spec.ts#L136-L169
[e-receipts]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/components/structures/TimelinePanel.tsx#L972-L996
[e-typing]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/stores/TypingStore.ts#L52-L103
[e-presence]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/components/views/rooms/PresenceLabel.tsx#L34-L58
[e-sticker]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/ContentMessages.ts#L404-L416
[e-emoji]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/renderer/emoticon.tsx#L13-L21
[e-mentions]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/utils/messages.ts#L54-L126
[e-ignore]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/components/viewmodels/right_panel/user_info/UserInfoIgnoreButtonViewModel.tsx#L31-L54
[e-upgrade]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/components/views/rooms/MessageComposer.tsx#L634-L651
[e-history]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/components/views/settings/tabs/room/SecurityRoomSettingsTab.tsx#L222-L235
[e-sas]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/components/views/right_panel/VerificationPanel.tsx#L157-L181
[e-call]: https://github.com/element-hq/element-web/blob/a54100448e47af8fac256523e7b0b3d76e5a68f5/apps/web/src/components/views/rooms/RoomHeader/RoomHeader.tsx#L213-L257

[n-os]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/README.md#L61-L67
[n-ui]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/resources/qml/MessageView.qml#L5-L18
[n-chat]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/README.md#L41-L54
[n-dm]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/src/ChatPage.cpp#L1569-L1618
[n-file]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/src/timeline/InputBar.cpp#L1331-L1360
[n-thread]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/CHANGELOG.md#L380-L385
[n-draft]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/src/timeline/InputBar.cpp#L310-L364
[n-save]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/src/Cache.cpp#L3974-L3990
[n-clear]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/src/Cache.cpp#L4068-L4089
[n-retry]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/src/timeline/EventStore.cpp#L158-L182
[n-private]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/CHANGELOG.md#L726-L735
[n-receipts]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/src/timeline/TimelineModel.cpp#L1403-L1420
[n-sticker]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/src/timeline/InputBar.cpp#L850-L885
[n-pack]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/src/CombinedImagePackModel.cpp#L11-L27
[n-emoji]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/src/CombinedImagePackModel.cpp#L77-L86
[n-mentions]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/src/timeline/InputBar.cpp#L498-L566
[n-ignore]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/src/ui/UserProfile.cpp#L242-L275
[n-upgrade]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/src/timeline/TimelineModel.cpp#L2937-L2961
[n-history]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/resources/qml/dialogs/RoomSettingsDialog.qml#L477-L520
[n-sas]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/src/encryption/DeviceVerificationFlow.cpp#L210-L224
[n-call]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/CMakeLists.txt#L73-L78
[n-gst]: https://github.com/Nheko-Reborn/nheko/blob/b15dcd137e5384e0aabfd35583b5a6eba5f71ed9/CMakeLists.txt#L639-L644

[r-once]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L3831-L3866
[r-loop]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L3931-L3944
[r-dm]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L2286-L2316
[r-upload]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/media.rs#L225-L250
[r-echo]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/send_queue/mod.rs#L374-L393
[r-queue]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/send_queue/mod.rs#L19-L51
[r-thread]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L2283-L2326
[r-rr]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L5041-L5047
[r-typing]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/mod.rs#L2222-L2243
[r-ignore]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L4350-L4353
[r-presence]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/mod.rs#L944-L970
[r-upgrade]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-base/src/room/tombstone.rs#L41-L54
[r-history]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-base/src/room/mod.rs#L376-L390
[r-mentions]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/reply.rs#L121-L144
[r-crypto]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-crypto/README.md#L1-L15
[r-secret]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/encryption/mod.rs#L2069-L2077
[r-verify]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk-crypto/src/verification/mod.rs#L229-L247
[r-call]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/room/calls.rs#L50-L65
[r-store]: https://github.com/matrix-org/matrix-rust-sdk/blob/760b18645c2f97d95d2c878ecf7e2cdea8ce04bc/crates/matrix-sdk/src/client/builder/mod.rs#L302-L355

[j-loop]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/sync.ts#L867-L890
[j-dm]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/@types/requests.ts#L200-L229
[j-upload]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L7692-L7702
[j-send]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/README.md#L143-L164
[j-queue]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/models/room.ts#L2902-L2927
[j-restore]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/models/room.ts#L535-L554
[j-pending]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/store/indexeddb.ts#L486-L496
[j-receipts]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4030-L4067
[j-private]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L7502-L7530
[j-typing]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4221-L4242
[j-ignore]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L2481-L2488
[j-presence]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4694-L4716
[j-upgrade]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/client.ts#L4311-L4337
[j-history]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/models/room.ts#L3630-L3636
[j-mentions]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/@types/events.ts#L21-L27
[j-crypto]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/README.md#L321-L344
[j-secret]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/README.md#L346-L354
[j-verify]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/crypto-api/verification.ts#L119-L154
[j-call]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/webrtc/call.ts#L472-L478
[j-store]: https://github.com/matrix-org/matrix-js-sdk/blob/2675f8248baa189c245cf624463ac98398856a5d/src/store/indexeddb.ts#L142-L158
[j-stores]: https://github.com/matrix-org/matrix-js-sdk/tree/2675f8248baa189c245cf624463ac98398856a5d/src/store
