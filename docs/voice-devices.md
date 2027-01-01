# Choosing audio devices for Linux calls

The [optional voice build](development.md#optional-linux-voice-calls) uses your system microphone and output by default. To choose a device for one call:

1. Open **Voice** in an invite-only room with two joined members. Check the Matrix ID and room encryption.
2. Select **List audio devices**. Atrium reads Linux audio device metadata in the background. Listing devices does not record or play audio.
3. Click **Change mic** or **Change output** to cycle through the available choices. Each control wraps back to **System default**. You can leave either side at its default.
4. Choose **Call** or **Listen for calls**. Listening waits for an invitation. You still need to choose **Accept** before an incoming call can use your microphone.

Choices last until you close the panel, stop listening, leave the room, end the call or change sessions. Reopen **Voice** to refresh the list or choose again. Voice messages have separate controls.

## Which devices appear?

Atrium lists up to 12 direct ALSA endpoints per direction. The numbers before the name identify the sound card and PCM device. A card can have separate analog and HDMI outputs. Some devices only appear through the system sound server. Use **System default** for those and choose the route in your desktop audio settings.

A direct ALSA device may be busy, inaccessible or incompatible with the call. If a selected device fails or disappears during a call, Atrium stops the call. It does not switch to a different microphone. System defaults follow desktop routing policy and can change.

## Testing without audio hardware

In the media-enabled build environment, use an isolated Linux network namespace with only loopback up:

```sh
ATRIUM_VOICE_LOOPBACK=1 BLOOD_NO_VERDICT_CACHE=1 \
  ./scripts/test.sh app/voice_tests.blood app/voice_runtime_tests.blood
ATRIUM_VOICE_LOOPBACK=1 python3 -IB scripts/test-voice-synapse.py
```

The first command covers the panel and synthetic audio, including simulated device removal. The second needs Synapse and exercises Matrix signalling with synthetic default devices. Neither validates a physical sound card.
