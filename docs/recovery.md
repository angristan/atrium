# Account recovery and device keys

Open **Settings → Security & E2EE**. These steps apply only to devices on your own Matrix account.

> **Security:** Blood’s cryptography and TLS libraries are pre-alpha and unaudited. Don’t use Atrium for sensitive conversations. Keep your recovery key private and store a copy separately from this device.

## Set up recovery for the first time

If the account already has signing keys, secret storage or a backup, use [Unlock History](messaging.md#history). If you paused setup on this device, resume it here.

1. Under **Account recovery**, choose **Check eligibility**. Wait for Atrium to check the account.
2. Choose **Reveal recovery key**. Save all 12 groups in order. Choose **I saved it · Hide key**, enter the key from your copy and choose **Confirm saved key**.
3. Choose **Continue setup**. If prompted, enter your Matrix password and choose **Authorize**. Atrium publishes signing keys, signs this device, creates the first encrypted backup and saves encrypted secrets.
4. Wait for **Recovery configured on this device.** To upload room keys, [enable automatic encrypted backup](messaging.md#back-up-room-keys) separately.

**Cancel** pauses publication after the current step. Reopen **Account recovery** on the same device, enter your saved key and choose **Resume**. If a write is uncertain, choose **Check status only**, including after a restart. Wait if the server accepted the write but it is still missing from the account. Once it appears, choose **Continue setup**. Use **Retry missing write and continue** only when Atrium offers it. If cleanup was interrupted, resume to finish removing the setup files.

If you lose the saved key, keep any device that can still read your history signed in. **Stay signed in** preserves unfinished setup. **Delete setup and sign out** removes this device’s setup and can cost you access to encrypted history. It cannot undo records already published to the server. A Matrix password alone cannot resume setup.

## Compare by QR

Keep both screens in front of you. A comparison saves a local record of the other device’s keys. It leaves device signatures, sharing permissions and history unchanged.

1. On both devices, open **Compare device keys → Find my devices**. Where offered, choose **Set up QR…**, enter the recovery key or security passphrase and choose **Check recovery**. This checks the signing identity and a matching backup. Atrium saves the public keys and backup version locally.
2. On a signed device, choose **Show QR** beside the other device. A device that has checked recovery but is still unsigned can read the code. Without a local recovery check or completed setup, Atrium declines QR-only requests. You can still [compare emoji or numbers](messaging.md#compare-device-keys).
3. On the other device, choose **Accept QR request**, then **Choose PNG…**. Use a private, cropped screenshot of the complete code on white. Keep it straight and opaque. The reader accepts a single static PNG up to 2 MiB, 2,048 pixels per side and 2,097,152 pixels total. There is no camera scan. Never use a code sent in a message.
4. Check that the reading device says **Device keys match**. Only then choose **I see the match** on the screen showing the code. Otherwise cancel. Delete the screenshot and any transfer copies yourself.

## Share a backup key

On each device, complete setup or use [Check recovery](#compare-by-qr) to verify the same signing identity and backup. That identity must have signed both devices. On an unsigned device, use **Unlock History → Recovery Key → Verify & Unlock** if the self-signing key is available in secret storage. A saved comparison alone cannot authorize sharing.

1. **On each device**, open **Share a backup key → Find devices online**. Check the other device’s ID and Ed25519 key, then choose **Allow requests**. This grants permission to ask. Every reply still needs approval.
2. **On the receiving device**, choose **Request backup key… → Request and save key**. Confirm only if you want to keep the reply in this device’s protected vault across restarts.
3. **On the sending device**, check the request and device details. Choose **Decline** for an unexpected request. To approve, enter the Matrix recovery key and choose **Send backup key**. This field accepts no passphrase. Atrium sends only the encrypted backup key, which lets the recipient read backed-up history.
4. **On the receiving device**, choose **Check local access and key**. Once the key is saved, choose **Restore history** to fetch and import room keys. Receiving the key alone imports nothing. Restore stops if the backup version or public key has changed.

Approval expires after two minutes, including time spent waiting in the queue. Leaving Security or switching away from the window clears the approval input. If the request expires, start a new one. **Cancel request** attempts to notify the other device. **Dismiss cancellation** stops those attempts. **Stop retrying** cannot recall a reply that may already have arrived.

**Revoke locally** removes permission on this device, even offline. Repeat on the other device to remove both grants. **Forget comparison** and deleting the other device also revoke its local permission. If a device’s keys change, verify the cause before revoking the old grant and allowing the new keys. Revocation cannot erase a delivered key. To remove the local copy, choose **Forget saved key… → Delete saved key**. Imported history remains.
