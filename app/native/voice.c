#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <stdint.h>
#include <stddef.h>

#if defined(ATRIUM_TEST_CALL_X11) && defined(ATRIUM_TEST_VOICE_X11)
#error "ATRIUM_TEST_CALL_X11 and ATRIUM_TEST_VOICE_X11 are mutually exclusive"
#endif

#if defined(__linux__) && __has_include(<gst/webrtc/webrtc.h>) && \
    __has_include(<gst/sdp/sdp.h>) && __has_include(<glib.h>)
#include <gst/gstversion.h>
#if GST_CHECK_VERSION(1,28,9)
#define ATRIUM_WEBRTC
#endif
#endif

#ifndef ATRIUM_WEBRTC
uint64_t atrium_voice_list(uint32_t synthetic) { return 0; }
int32_t atrium_voice_test_resume(void) { return -1; }
int32_t atrium_voice_row(uint64_t id, uint32_t side, uint32_t index, char *out, size_t cap) { return -1; }
void atrium_voice_forget(uint64_t id) {}
void atrium_voice_test_remove(uint64_t id, uint32_t side, uint32_t index, uint32_t on_open) {}
int32_t atrium_voice_test_state(uint64_t id, uint32_t field) { return -1; }
void atrium_voice_test_pause(uint64_t id, int32_t stage) {}
uint64_t atrium_voice_open_selected(uint32_t synthetic, uint64_t list, uint32_t input, uint32_t output) { return 0; }
int32_t atrium_voice_available(void) { return 0; }
uint64_t atrium_voice_open(uint32_t synthetic) { return 0; }
int32_t atrium_voice_send(uint64_t id, uint32_t kind, const char *a, size_t na,
                          const char *b, size_t nb, const char *c, size_t nc) { return 0; }
int32_t atrium_voice_poll(uint64_t id, char *out, size_t cap, uint64_t *len) { return -1; }
void atrium_voice_close(uint64_t id) {}
int32_t atrium_voice_test_wait(uint64_t id) { return -1; }
#else
#define GST_USE_UNSTABLE_API
#include <gst/webrtc/webrtc.h>
#include <gst/sdp/sdp.h>
#include <string.h>

// Blood's ELF linker reads these only in builds with the development headers.
#define LIB(name, lib) static const char name[] \
    __attribute__((used, section(".blood.deplibs"), aligned(1))) = lib
LIB(webrtc, "gstwebrtc-1.0");
LIB(sdp, "gstsdp-1.0");
LIB(gstreamer, "gstreamer-1.0");
LIB(gobject, "gobject-2.0");
LIB(glib, "glib-2.0");

#include "voice_devices.h"

enum { TURN = 1, BEGIN, ANSWER, ICE, DEVICES = 8 };
enum { FAILED = -1, IDLE, DESCRIPTION, CANDIDATE, COMPLETE, CONNECTED, AUDIO };
typedef struct {
    int kind;
    char *text;
} Message;

typedef struct {
    uint64_t id;
    gboolean synthetic;
    DeviceList *list;
    Endpoint *input, *output;
    GAsyncQueue *commands, *events;
    gint stopped, failed, devices, frames;
    gint applied, starts, pause, mic_state;
#ifdef ATRIUM_TEST_CALL_X11
    gint resumed_frames;
    gboolean drop_resumed;
#endif
    // Owned by the session thread. Signal handlers only touch atomic fields,
    // the event queue and the element passed to them.
    GstElement *pipe, *peer, *mic, *speaker, *receive;
    char *mid;
    GQueue turns;
} Voice;

// Never expose an address as a handle. A late close, command or poll cannot
// operate on the next call, even when the allocator reuses memory.
static GMutex lock;
static Voice *slots[2];
static uint64_t serial;
static unsigned workers;
static gboolean note_busy;
static GCond drained;

static void discard(gpointer data) {
    Message *m = data;
    if (m->text) {
        volatile char *p = m->text;
        while (*p) *p++ = 0;
    }
    g_free(m->text);
    g_free(m);
}

static void destroy(gpointer data) {
    Voice *v = data;
    g_async_queue_unref(v->commands);
    g_async_queue_unref(v->events);
    g_queue_clear_full(&v->turns, discard);
    g_free(v->mid);
    drop_list(v->list);
}

static void release(Voice *v) { g_atomic_rc_box_release_full(v, destroy); }
static void disconnect_voice(gpointer data, GClosure *closure) { release(data); }

static Voice *lookup(uint64_t id) {
    for (unsigned i = 0; i < G_N_ELEMENTS(slots); ++i)
        if (slots[i] && slots[i]->id == id) return slots[i];
    return NULL;
}

static gboolean live(Voice *v) {
    return !g_atomic_int_get(&v->stopped) && !g_atomic_int_get(&v->failed);
}

enum { GENERAL_FAILURE = 1, INPUT_LOST, OUTPUT_LOST, IDENTITY_FAILURE };

static void fail(Voice *v) { g_atomic_int_compare_and_exchange(&v->failed, 0, GENERAL_FAILURE); }

static gboolean endpoints_live(Voice *v) {
    if (!present(v->input)) g_atomic_int_compare_and_exchange(&v->failed, 0, INPUT_LOST);
    if (!present(v->output)) g_atomic_int_compare_and_exchange(&v->failed, 0, OUTPUT_LOST);
    return live(v);
}

static void enqueue(GAsyncQueue *queue, int kind, char *text) {
    Message *m = g_new(Message, 1);
    *m = (Message){kind, text};
    g_async_queue_push(queue, m);
}

static void emit(Voice *v, int kind, const char *text) {
    if (!live(v)) return;
    if (g_async_queue_length(v->events) >= 270 || (text && strlen(text) > 65536)) {
        fail(v);
        return;
    }
    enqueue(v->events, kind, g_strdup(text));
}

static void candidate(GstElement *peer, guint line, gchar *text, Voice *v) {
    if (!line && text && *text) emit(v, CANDIDATE, text);
}

static void gathering(GstElement *peer, GParamSpec *prop, Voice *v) {
    GstWebRTCICEGatheringState state;
    g_object_get(peer, "ice-gathering-state", &state, NULL);
    if (state == GST_WEBRTC_ICE_GATHERING_STATE_COMPLETE) emit(v, COMPLETE, NULL);
}

static void connection(GstElement *peer, GParamSpec *prop, Voice *v) {
    GstWebRTCPeerConnectionState state;
    g_object_get(peer, "connection-state", &state, NULL);
    if (state == GST_WEBRTC_PEER_CONNECTION_STATE_CONNECTED) emit(v, CONNECTED, NULL);
    if (state == GST_WEBRTC_PEER_CONNECTION_STATE_FAILED ||
        state == GST_WEBRTC_PEER_CONNECTION_STATE_DISCONNECTED ||
        state == GST_WEBRTC_PEER_CONNECTION_STATE_CLOSED) fail(v);
}

static void incoming(GstElement *peer, GstPad *pad, Voice *v) {
    if (GST_PAD_DIRECTION(pad) != GST_PAD_SRC || !live(v)) return;
    GstObject *parent = gst_object_get_parent(GST_OBJECT(peer));
    if (!parent) return;
    GstElement *receive = gst_bin_get_by_name(GST_BIN(parent), "receive");
    if (receive) {
        GstPad *sink = gst_element_get_static_pad(receive, "sink");
        if (gst_pad_link(pad, sink) != GST_PAD_LINK_OK) fail(v);
        gst_object_unref(sink);
        gst_object_unref(receive);
    }
    gst_object_unref(parent);
}

// Synthetic sink only. Count decoded, non-silent S16LE frames, never RTP,
// connection notifications or the source's own buffers.
static void heard(GstElement *sink, GstBuffer *buf, GstPad *pad, Voice *v) {
    GstMapInfo info;
    if (!gst_buffer_map(buf, &info, GST_MAP_READ)) return;
#ifdef ATRIUM_TEST_CALL_X11
    // Only the restarted synthetic source sends 1600 Hz. Count full cycles
    // across both amplitude thresholds on one decoded channel. The RTP
    // receiver may negotiate stereo even though the source sends mono.
    // Queued 440 Hz audio from before mute cannot satisfy this check.
    GstCaps *caps = gst_pad_get_current_caps(pad);
    gint channels = 0, rate = 0;
    if (caps) {
        const GstStructure *format = gst_caps_get_structure(caps, 0);
        gst_structure_get_int(format, "channels", &channels);
        gst_structure_get_int(format, "rate", &rate);
        gst_caps_unref(caps);
    }
    if (channels < 1 || channels > 2 || rate != 48000) {
        gst_buffer_unmap(buf, &info);
        fail(v);
        return;
    }
    guint cycles = 0;
    gboolean low = FALSE;
    for (gsize i = 0; i + 1 < info.size; i += 2 * channels) {
        gint16 sample = GST_READ_UINT16_LE(info.data + i);
        if (sample < -4096) low = TRUE;
        if (low && sample > 4096) { cycles++; low = FALSE; }
    }
    gsize samples = info.size / (2 * channels);
    if (samples >= 480 && cycles * rate >= 1400 * samples && cycles * rate <= 1800 * samples) {
        if (g_atomic_int_add(&v->resumed_frames, 1) == 4) g_print("atrium-test-call-x11:resumed\n");
    }
#endif
    for (gsize i = 0; i + 1 < info.size; i += 2) {
        gint16 sample = GST_READ_UINT16_LE(info.data + i);
        if (sample > 512 || sample < -512) {
            if (g_atomic_int_add(&v->frames, 1) == 4) emit(v, AUDIO, NULL);
            break;
        }
    }
    gst_buffer_unmap(buf, &info);
}

static void watch(Voice *v, GstElement *e, const char *name, GCallback cb) {
    g_signal_connect_data(e, name, cb, g_atomic_rc_box_acquire(v), disconnect_voice, 0);
}

// A promise can outlive cancellation. Its callback owns only a completion
// flag, never a pointer into this stack or the session.
static void ready(GstPromise *p, gpointer data) { g_atomic_int_set((gint *)data, 1); }

static GstPromise *request(Voice *v, const char *action, gpointer input) {
    gint *done = g_new0(gint, 1);
    GstPromise *p = gst_promise_new_with_change_func(ready, done, g_free);
    g_signal_emit_by_name(v->peer, action, input, p);
    gint64 deadline = g_get_monotonic_time() + 10 * G_TIME_SPAN_SECOND;
    while (!g_atomic_int_get(done) && live(v) && g_get_monotonic_time() < deadline)
        g_usleep(5000);
    if (g_atomic_int_get(done) && gst_promise_wait(p) == GST_PROMISE_RESULT_REPLIED) {
        const GstStructure *r = gst_promise_get_reply(p);
        if (!r || !gst_structure_has_field(r, "error")) return p;
    }
    gst_promise_unref(p);
    return NULL;
}

static gboolean describe(Voice *v, gboolean local, GstWebRTCSessionDescription *desc) {
    GstPromise *p = request(v, local ? "set-local-description" : "set-remote-description", desc);
    if (!p) return FALSE;
    gst_promise_unref(p);
    return TRUE;
}

// One audio transceiver. Match the remote Opus payload number instead of
// assuming that every browser assigns the same dynamic RTP type.
static int opus_payload(GstSDPMessage *msg) {
    if (gst_sdp_message_medias_len(msg) != 1) return -1;
    const GstSDPMedia *m = gst_sdp_message_get_media(msg, 0);
    if (g_strcmp0(gst_sdp_media_get_media(m), "audio") ||
        g_strcmp0(gst_sdp_media_get_proto(m), "UDP/TLS/RTP/SAVPF") ||
        !gst_sdp_media_get_port(m) || !gst_sdp_media_get_attribute_val(m, "mid")) return -1;
    for (guint i = 0; i < gst_sdp_media_formats_len(m); i++) {
        guint64 pt;
        if (!g_ascii_string_to_unsigned(gst_sdp_media_get_format(m, i), 10, 96, 127, &pt, NULL)) continue;
        GstCaps *caps = gst_sdp_media_get_caps_from_media(m, pt);
        if (!caps) continue;
        const GstStructure *s = gst_caps_get_structure(caps, 0);
        const char *codec = gst_structure_get_string(s, "encoding-name");
        int rate;
        gboolean match = codec && !g_ascii_strcasecmp(codec, "opus") &&
            gst_structure_get_int(s, "clock-rate", &rate) && rate == 48000;
        gst_caps_unref(caps);
        if (match) return pt;
    }
    return -1;
}

static GstWebRTCSessionDescription *remote(Voice *v, const char *text, gboolean offer, int *pt) {
    GstSDPMessage *msg = NULL;
    if (gst_sdp_message_new_from_text(text, &msg) != GST_SDP_OK) return NULL;
    int payload = opus_payload(msg);
    if (payload < 0 || (!offer && payload != *pt)) {
        gst_sdp_message_free(msg);
        return NULL;
    }
    *pt = payload;
    v->mid = g_strdup(gst_sdp_media_get_attribute_val(gst_sdp_message_get_media(msg, 0), "mid"));
    return gst_webrtc_session_description_new(offer ? GST_WEBRTC_SDP_TYPE_OFFER :
                                              GST_WEBRTC_SDP_TYPE_ANSWER, msg);
}

// Keep a mute pending until the worker has closed the old mic, even if a
// subsequent unmute arrives before the worker sees the changed flags.
enum { CAPTURE = 1, PLAYBACK = 2, CLOSE_MIC = 4 };

static gboolean requested_device(Voice *v, int bit) {
    int request = g_atomic_int_get(&v->devices);
    return (request & bit) && (bit != CAPTURE || !(request & CLOSE_MIC));
}

// Revoke buffer flow synchronously with a mute or close, including while
// the worker is still changing device state.
static GstPadProbeReturn allow_audio(GstPad *pad, GstPadProbeInfo *info, gpointer data) {
    Voice *v = data;
    int bit = GST_PAD_DIRECTION(pad) == GST_PAD_SRC ? CAPTURE : PLAYBACK;
#ifdef ATRIUM_TEST_CALL_X11
    if (bit == CAPTURE && v->drop_resumed && g_atomic_int_get(&v->starts) > 1) return GST_PAD_PROBE_DROP;
#endif
    return endpoints_live(v) && requested_device(v, bit) ? GST_PAD_PROBE_OK : GST_PAD_PROBE_DROP;
}

static void release_probe(gpointer data) { release(data); }

static gboolean guard(Voice *v, GstElement *element, const char *name) {
    GstPad *pad = gst_element_get_static_pad(element, name);
    if (!pad) return FALSE;
    gulong probe = gst_pad_add_probe(pad, GST_PAD_PROBE_TYPE_BUFFER | GST_PAD_PROBE_TYPE_BUFFER_LIST,
                                     allow_audio, g_atomic_rc_box_acquire(v), release_probe);
    gst_object_unref(pad);
    return probe != 0;
}

static gboolean negotiate(Voice *v, const char *offer) {
    int pt = 111;
    GstWebRTCSessionDescription *desc = NULL;
    if (*offer && !(desc = remote(v, offer, TRUE, &pt))) return FALSE;
    guint32 ssrc = g_random_int_range(1, G_MAXINT32);
    // Only constants and bounded integers enter the launch grammar.
    char *pipeline = g_strdup_printf(
        "webrtcbin name=peer bundle-policy=max-bundle "
        "%s name=mic ! audioconvert ! audioresample ! audio/x-raw,rate=48000,channels=1 "
        "! opusenc ! rtpopuspay pt=%d ssrc=%u "
        "! application/x-rtp,media=audio,encoding-name=OPUS,clock-rate=48000,payload=%d,ssrc=(uint)%u "
        "! peer. queue name=receive ! rtpopusdepay ! opusdec ! audioconvert ! audioresample "
        "! audio/x-raw,format=S16LE ! valve name=gate drop=true ! %s name=speaker",
        v->synthetic ? "audiotestsrc is-live=true" : v->input ? "alsasrc" : "autoaudiosrc", pt, ssrc, pt, ssrc,
        v->synthetic ? "fakesink signal-handoffs=true sync=false async=false" : v->output ? "alsasink" : "autoaudiosink");
    GError *error = NULL;
    v->pipe = gst_parse_launch_full(pipeline, NULL, GST_PARSE_FLAG_FATAL_ERRORS, &error);
    g_free(pipeline);
    g_clear_error(&error);
    gboolean ok = FALSE;
    if (!v->pipe || !GST_IS_PIPELINE(v->pipe)) goto end;
    v->peer = gst_bin_get_by_name(GST_BIN(v->pipe), "peer");
    v->mic = gst_bin_get_by_name(GST_BIN(v->pipe), "mic");
    v->speaker = gst_bin_get_by_name(GST_BIN(v->pipe), "speaker");
    v->receive = gst_bin_get_by_name(GST_BIN(v->pipe), "gate");
    if (!v->peer || !v->mic || !v->speaker || !v->receive) goto end;
    if (!v->synthetic && (!bind_pcm(v->mic, v->input) || !bind_pcm(v->speaker, v->output))) goto end;
    if (!guard(v, v->mic, "src") || !guard(v, v->speaker, "sink")) goto end;
    while (!g_queue_is_empty(&v->turns)) {
        Message *turn = g_queue_pop_head(&v->turns);
        gboolean added = FALSE;
        g_signal_emit_by_name(v->peer, "add-turn-server", turn->text, &added);
        discard(turn);
        if (!added) goto end;
    }
    gst_element_set_locked_state(v->mic, TRUE);
    gst_element_set_locked_state(v->speaker, TRUE);
    if (v->synthetic) {
        GstWebRTCICE *ice = NULL;
        gboolean added = FALSE;
        g_object_get(v->peer, "ice-agent", &ice, NULL);
        if (!ice) goto end;
        g_signal_emit_by_name(ice, "add-local-ip-address", "127.0.0.1", &added);
        gst_object_unref(ice);
        if (!added) goto end;
        watch(v, v->speaker, "handoff", G_CALLBACK(heard));
    }
    watch(v, v->peer, "on-ice-candidate", G_CALLBACK(candidate));
    watch(v, v->peer, "notify::ice-gathering-state", G_CALLBACK(gathering));
    watch(v, v->peer, "notify::connection-state", G_CALLBACK(connection));
    watch(v, v->peer, "pad-added", G_CALLBACK(incoming));
    if (!live(v) || gst_element_set_state(v->pipe, GST_STATE_PLAYING) == GST_STATE_CHANGE_FAILURE) goto end;
    if (desc) {
        if (!describe(v, FALSE, desc)) goto end;
        gst_webrtc_session_description_free(desc);
        desc = NULL;
    }
    GstPromise *p = request(v, *offer ? "create-answer" : "create-offer", NULL);
    if (!p) goto end;
    const GstStructure *reply = gst_promise_get_reply(p);
    if (reply) gst_structure_get(reply, *offer ? "answer" : "offer",
                                 GST_TYPE_WEBRTC_SESSION_DESCRIPTION, &desc, NULL);
    gst_promise_unref(p);
    if (!desc || opus_payload(desc->sdp) != pt || !describe(v, TRUE, desc)) goto end;
    char *text = gst_sdp_message_as_text(desc->sdp);
    if (text) {
        emit(v, DESCRIPTION, text);
        g_free(text);
        ok = TRUE;
    }
end:
    if (desc) gst_webrtc_session_description_free(desc);
    return ok;
}

// Auto-detection can silently substitute a test source or a discard sink.
// Refuse that fallback on a physical call.
static gboolean real_device(GstElement *device) {
    GObject *child = gst_child_proxy_get_child_by_index(GST_CHILD_PROXY(device), 0);
    if (!child) return FALSE;
    GstElementFactory *f = GST_IS_ELEMENT(child) ? gst_element_get_factory(GST_ELEMENT(child)) : NULL;
    gboolean real = f && strcmp(GST_OBJECT_NAME(f), "audiotestsrc") &&
        strcmp(GST_OBJECT_NAME(f), "fakesrc") && strcmp(GST_OBJECT_NAME(f), "fakesink");
    g_object_unref(child);
    return real;
}

// Synthetic barrier: acknowledge the requested stage with its negative.
static void activation_barrier(Voice *v, int stage) {
    if (!v->synthetic || !g_atomic_int_compare_and_exchange(&v->pause, stage, -stage)) return;
    gint64 until = g_get_monotonic_time() + 5 * G_TIME_SPAN_SECOND;
    while (live(v) && g_atomic_int_get(&v->pause) == -stage) {
        if (g_get_monotonic_time() >= until) { fail(v); return; }
        g_usleep(1000);
    }
}

// In 1.28.9 alsasrc and alsasink open synchronously at NULL -> READY.
// The source can prepare its ring buffer in PAUSED. Keep both elements
// locked, verify the open at READY and repeat on every NULL -> PLAYING.
static gboolean reconcile_device(Voice *v, GstElement *element, Endpoint *e, int bit, int *active) {
    if (!(*active & bit) && requested_device(v, bit)) {
        if (e && (!pcm_state(e, FALSE) ||
            gst_element_set_state(element, GST_STATE_READY) != GST_STATE_CHANGE_SUCCESS ||
            !pcm_state(e, TRUE))) {
            g_atomic_int_compare_and_exchange(&v->failed, 0, IDENTITY_FAILURE);
            return FALSE;
        }
        activation_barrier(v, bit);
        if (!endpoints_live(v)) return FALSE;
        if (requested_device(v, bit)) {
            if (v->synthetic && bit == CAPTURE) g_atomic_int_inc(&v->starts);
#ifdef ATRIUM_TEST_CALL_X11
            if (bit == CAPTURE && g_atomic_int_get(&v->starts) > 1)
                g_object_set(element, "freq", 1600.0, NULL);
#endif
            if (gst_element_set_state(element, GST_STATE_PLAYING) == GST_STATE_CHANGE_FAILURE) return FALSE;
#ifdef ATRIUM_TEST_CALL_X11
            if (bit == CAPTURE) g_print("atrium-test-call-x11:start\n");
#endif
            *active |= bit;
        }
    }
    // A withdrawn request can leave an explicit element in READY. Close
    // it even if consent changes again; the next open must verify afresh.
    if (!(*active & bit) || !requested_device(v, bit)) {
        if (gst_element_set_state(element, GST_STATE_NULL) != GST_STATE_CHANGE_SUCCESS) return FALSE;
        *active &= ~bit;
        if (bit == CAPTURE) g_atomic_int_and(&v->devices, ~CLOSE_MIC);
    }
    return TRUE;
}

static gboolean devices(Voice *v, int *active) {
    if (!endpoints_live(v)) return FALSE;
    if (!requested_device(v, PLAYBACK)) g_object_set(v->receive, "drop", TRUE, NULL);
    // Release an active mic before any potentially blocking speaker open.
    // For initial activation, finish the speaker first and reread consent.
    gboolean mic_first = *active & CAPTURE;
    if (mic_first && !reconcile_device(v, v->mic, v->input, CAPTURE, active)) return FALSE;
    if (!reconcile_device(v, v->speaker, v->output, PLAYBACK, active)) return FALSE;
    if (!mic_first && !reconcile_device(v, v->mic, v->input, CAPTURE, active)) return FALSE;
    gboolean capture = *active & CAPTURE;
    gboolean playback = *active & PLAYBACK;
    if (!v->synthetic && ((capture && !v->input && !real_device(v->mic)) ||
                          (playback && !v->output && !real_device(v->speaker)))) return FALSE;
    if (!endpoints_live(v)) return FALSE;
    if (playback) g_object_set(v->receive, "drop", FALSE, NULL);
    if (v->synthetic) {
        GstState state;
        gst_element_get_state(v->mic, &state, NULL, 0);
        g_atomic_int_set(&v->mic_state, state);
        g_atomic_int_set(&v->applied, *active);
#ifdef ATRIUM_TEST_CALL_X11
        if (playback && !capture && state == GST_STATE_NULL) g_print("atrium-test-call-x11:muted\n");
#endif
    }
    return TRUE;
}

static gpointer run(gpointer data) {
    Voice *v = data;
    GstBus *bus = NULL;
    int flags = 0;
    gint64 deadline = g_get_monotonic_time() + 120 * G_TIME_SPAN_SECOND;
    while (endpoints_live(v)) {
        Message *m = g_async_queue_timeout_pop(v->commands, 10000);
        if (m) {
            if (m->kind == TURN && !v->pipe && v->turns.length < 16) {
                g_queue_push_tail(&v->turns, m);
                continue;
            }
            if (m->kind == BEGIN && !v->pipe) {
                if (!negotiate(v, m->text)) fail(v);
                else bus = gst_element_get_bus(v->pipe);
            } else if (m->kind == ANSWER && bus && !v->mid) {
                int pt = 111;
                GstWebRTCSessionDescription *desc = remote(v, m->text, FALSE, &pt);
                if (!desc || !describe(v, FALSE, desc)) fail(v);
                if (desc) gst_webrtc_session_description_free(desc);
            } else if (m->kind == ICE && bus && v->mid) {
                char *text = strchr(m->text, '\n');
                *text++ = 0;
                if (!*m->text || !strcmp(v->mid, m->text))
                    g_signal_emit_by_name(v->peer, "add-ice-candidate", 0u, text);
            } else fail(v);
            discard(m);
        }
        if (deadline && g_get_monotonic_time() >= deadline) fail(v);
        if (!bus || !live(v)) continue;
        if (deadline && v->mid) {
            GstWebRTCPeerConnectionState state;
            g_object_get(v->peer, "connection-state", &state, NULL);
            if (state == GST_WEBRTC_PEER_CONNECTION_STATE_CONNECTED) deadline = 0;
            else deadline = MIN(deadline, g_get_monotonic_time() + 30 * G_TIME_SPAN_SECOND);
        }
        if (flags != g_atomic_int_get(&v->devices) && !devices(v, &flags)) fail(v);
        GstMessage *notice;
        while ((notice = gst_bus_pop(bus))) {
            if (GST_MESSAGE_TYPE(notice) == GST_MESSAGE_ERROR ||
                GST_MESSAGE_TYPE(notice) == GST_MESSAGE_EOS) fail(v);
            gst_message_unref(notice);
        }
    }
#ifdef ATRIUM_TEST_CALL_X11
    // Setting the pipeline to NULL can itself signal CLOSED. Classify the
    // reason for leaving the live loop before that teardown starts.
    gboolean stopped = g_atomic_int_get(&v->stopped) && !g_atomic_int_get(&v->failed);
#endif
    if (v->mic) gst_element_set_state(v->mic, GST_STATE_NULL);
    if (v->speaker) gst_element_set_state(v->speaker, GST_STATE_NULL);
    if (v->pipe) gst_element_set_state(v->pipe, GST_STATE_NULL);
    gst_clear_object(&bus);
    gst_clear_object(&v->mic);
    gst_clear_object(&v->speaker);
    gst_clear_object(&v->receive);
    gst_clear_object(&v->peer);
    gst_clear_object(&v->pipe);
#ifdef ATRIUM_TEST_CALL_X11
    g_print(stopped ? "atrium-test-call-x11:closed\n" : "atrium-test-call-x11:failed\n");
#endif
    release(v);
    g_mutex_lock(&lock);
    workers--;
    g_cond_broadcast(&drained);
    g_mutex_unlock(&lock);
    return NULL;
}

static gboolean valid_host(char *host) {
    if (!host || !*host || strlen(host) > 254) return FALSE;
    if (g_hostname_is_ip_address(host)) return TRUE;
    if (host[strlen(host) - 1] == '.') host[strlen(host) - 1] = 0;
    if (strlen(host) > 253 || !host[strspn(host, "0123456789.")]) return FALSE;
    const char *label = host;
    for (const char *p = host; ; ++p) {
        if (*p == '.' || !*p) {
            if (p == label || p - label > 63 || *label == '-' || p[-1] == '-') return FALSE;
            if (!*p) return TRUE;
            label = p + 1;
        } else if (!g_ascii_isalnum(*p) && *p != '-') return FALSE;
    }
}

// Validate the SDK's RFC 7065 input again at the FFI boundary. No userinfo,
// paths or arbitrary query strings; escape credentials as distinct components.
static char *turn_url(const char *uri, const char *user, const char *password) {
    gboolean tls = g_str_has_prefix(uri, "turns:");
    if ((!tls && !g_str_has_prefix(uri, "turn:")) || !*user || !*password) return NULL;
    const char *authority = uri + (tls ? 6 : 5);
    const char *query = strchr(authority, '?');
    if (query && strcmp(query, "?transport=tcp") &&
        (tls || strcmp(query, "?transport=udp"))) return NULL;
    char *hostport = g_strndup(authority, query ? (size_t)(query - authority) : strlen(authority));
    char *host = NULL;
    int port = -1;
    char *result = NULL;
    char *network = g_strconcat("turn://", hostport, NULL);
    if (strspn(hostport, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-.:[]") == strlen(hostport) &&
        g_uri_split_network(network, G_URI_FLAGS_NONE, NULL, &host, &port, NULL) &&
        valid_host(host) && !g_str_has_suffix(hostport, ":") && port != 0) {
        char *u = g_uri_escape_string(user, NULL, FALSE);
        char *p = g_uri_escape_string(password, NULL, FALSE);
        result = g_strdup_printf("%s://%s:%s@%s", tls ? "turns" : "turn", u, p, authority);
        g_free(u);
        g_free(p);
    }
    g_free(network);
    g_free(hostport);
    g_free(host);
    return result;
}

static int32_t available(uint32_t synthetic) {
#ifdef ATRIUM_TEST_CALL_X11
    synthetic = 1;
#endif
#ifdef ATRIUM_TEST_VOICE_X11
    if (!synthetic) return 0;
#endif
    if (!gst_init_check(NULL, NULL, NULL)) return 0;
    const char *plugins[] = {"webrtcbin", "nicesrc", "nicesink", "dtlssrtpenc", "dtlssrtpdec",
        "rtpbin", "opusenc", "opusdec", "rtpopuspay", "rtpopusdepay", "valve", "queue",
        "audioconvert", "audioresample", synthetic ? "audiotestsrc" : "autoaudiosrc",
        synthetic ? "fakesink" : "autoaudiosink"};
    for (unsigned i = 0; i < G_N_ELEMENTS(plugins); ++i) {
        GstElementFactory *f = gst_element_factory_find(plugins[i]);
        if (!f) return 0;
        gst_object_unref(f);
    }
    return 1;
}

int32_t atrium_voice_available(void) { return available(0); }

uint64_t atrium_voice_open_selected(uint32_t synthetic, uint64_t token, uint32_t input, uint32_t output) {
#ifdef ATRIUM_TEST_CALL_X11
    synthetic = 1;
    g_print("atrium-test-call-x11:open\n");
#endif
    if (!available(synthetic)) return 0;
    DeviceList *list = token ? take_snapshot(token, synthetic != 0, input, output) : NULL;
    if (!list && (token || input || output)) return 0;
    uint64_t id = 0;
    g_mutex_lock(&lock);
    for (unsigned i = 0; !note_busy && workers < G_N_ELEMENTS(slots) && i < G_N_ELEMENTS(slots); ++i) {
        if (slots[i]) continue;
        Voice *v = g_atomic_rc_box_new0(Voice);
        slots[i] = v;
        id = v->id = ++serial;
        v->synthetic = synthetic != 0;
#ifdef ATRIUM_TEST_CALL_X11
        // Negative control: restart successfully but suppress all new PCM.
        v->drop_resumed = g_strcmp0(g_getenv("ATRIUM_TEST_DROP_RESUMED"), "1") == 0;
#endif
        v->list = list;
        if (input) v->input = &list->rows[0][input - 1];
        if (output) v->output = &list->rows[1][output - 1];
        list = NULL;
        v->commands = g_async_queue_new_full(discard);
        v->events = g_async_queue_new_full(discard);
        workers++;
        GThread *thread = g_thread_try_new("voice", run, g_atomic_rc_box_acquire(v), NULL);
        if (thread) g_thread_unref(thread);
        else {
            workers--;
            slots[i] = NULL;
            release(v);
            release(v);
            id = 0;
        }
        break;
    }
    g_mutex_unlock(&lock);
    drop_list(list);
    return id;
}

uint64_t atrium_voice_open(uint32_t synthetic) {
    return atrium_voice_open_selected(synthetic, 0, 0, 0);
}

static gboolean valid(const char *s, size_t n, size_t max) {
    return !n || (n <= max && !memchr(s, 0, n) && g_utf8_validate(s, n, NULL));
}

int32_t atrium_voice_send(uint64_t id, uint32_t kind, const char *a, size_t na,
                          const char *b, size_t nb, const char *c, size_t nc) {
    if (!valid(a, na, 65536) || !valid(b, nb, 4096) || !valid(c, nc, 4096)) return 0;
    char *text = g_strndup(a ? a : "", na);
    if (kind == TURN) {
        if (!nb || !nc || na > 300) { g_free(text); return 0; }
        char *user = g_strndup(b, nb), *password = g_strndup(c, nc);
        char *url = turn_url(text, user, password);
        g_free(text);
        g_free(user);
        g_free(password);
        if (!url) return 0;
        text = url;
    } else if (kind == ICE) {
        if (na > 4096 || (na && !g_str_has_prefix(text, "candidate:")) ||
            strpbrk(text, "\r\n") || (nb && (memchr(b, '\n', nb) || memchr(b, '\r', nb)))) {
            g_free(text);
            return 0;
        }
        char *item = g_strdup_printf("%.*s\n%s", (int)nb, b ? b : "", text);
        g_free(text);
        text = item;
    }
    int ok = 0;
    g_mutex_lock(&lock);
    Voice *v = lookup(id);
    if (v && live(v)) {
        if (kind >= DEVICES && kind < DEVICES + 4) {
            int next = kind - DEVICES;
            int old, pending;
            do {
                old = g_atomic_int_get(&v->devices);
                pending = old & CLOSE_MIC;
                if ((old & CAPTURE) && !(next & CAPTURE)) pending = CLOSE_MIC;
            } while (!g_atomic_int_compare_and_exchange(&v->devices, old, next | pending));
            ok = 1;
        } else if (kind >= TURN && kind <= ICE && g_async_queue_length(v->commands) < 280) {
            enqueue(v->commands, kind, text);
            text = NULL;
            ok = 1;
        }
    }
    g_mutex_unlock(&lock);
    g_free(text);
    return ok;
}

int32_t atrium_voice_poll(uint64_t id, char *out, size_t cap, uint64_t *len) {
    int result = FAILED;
    *len = 0;
    g_mutex_lock(&lock);
    Voice *v = lookup(id);
    if (v && live(v)) {
        Message *m = g_async_queue_try_pop(v->events);
        if (m) {
            size_t n = m->text ? strlen(m->text) : 0;
            if (n <= cap) {
                if (n) memcpy(out, m->text, n);
                *len = n;
                result = m->kind;
#ifdef ATRIUM_TEST_CALL_X11
                // AUDIO comes only from the non-silent decoded sink threshold.
                if (result == AUDIO) g_print("atrium-test-call-x11:audio\n");
#endif
            }
            discard(m);
        } else result = IDLE;
    }
    g_mutex_unlock(&lock);
    return result;
}

// Drop the handle immediately; only the bounded worker pool can block on
// plugin shutdown. No join on the caller's thread and no reuse before NULL.
void atrium_voice_close(uint64_t id) {
    g_mutex_lock(&lock);
    for (unsigned i = 0; i < G_N_ELEMENTS(slots); ++i) {
        Voice *v = slots[i];
        if (!v || v->id != id) continue;
        slots[i] = NULL;
        g_atomic_int_set(&v->stopped, 1);
        release(v);
    }
    g_mutex_unlock(&lock);
}

void atrium_voice_test_pause(uint64_t id, int32_t stage) {
    g_mutex_lock(&lock);
    Voice *v = lookup(id);
    if (v && v->synthetic) g_atomic_int_set(&v->pause, stage);
    g_mutex_unlock(&lock);
}

// Test-only: applied flags, first failure, starts, barrier and mic state.
int32_t atrium_voice_test_state(uint64_t id, uint32_t field) {
    int result = -1;
    g_mutex_lock(&lock);
    Voice *v = lookup(id);
    if (v && v->synthetic) {
        if (field == 0) result = g_atomic_int_get(&v->applied);
        if (field == 1) result = g_atomic_int_get(&v->failed);
        if (field == 2) result = g_atomic_int_get(&v->starts);
        if (field == 3) result = g_atomic_int_get(&v->pause);
        if (field == 4) result = g_atomic_int_get(&v->mic_state);
    }
    g_mutex_unlock(&lock);
    return result;
}

// Test-only wait: never blocks a physical session. Zero waits for the bounded
// pool to drain after both synthetic handles have been invalidated.
int32_t atrium_voice_test_wait(uint64_t id) {
    g_mutex_lock(&lock);
    if (!id) {
        gint64 until = g_get_monotonic_time() + 2 * G_TIME_SPAN_SECOND;
        while (workers && g_cond_wait_until(&drained, &lock, until)) {}
        int remaining = workers;
        g_mutex_unlock(&lock);
        return remaining;
    }
    Voice *v = lookup(id);
    if (!v || !v->synthetic) {
        g_mutex_unlock(&lock);
        return -1;
    }
    g_atomic_rc_box_acquire(v);
    g_mutex_unlock(&lock);
    Message *m = g_async_queue_timeout_pop(v->events, 10000);
    if (m) g_async_queue_push_front(v->events, m);
    int frames = g_atomic_int_get(&v->frames);
    release(v);
    return frames;
}
#endif
#include "voice_note.h"
