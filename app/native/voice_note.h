// Included by voice.c to share its plugin gate, device checks and lock.
// No paths, URIs or pipeline descriptions come from Matrix.
#ifndef ATRIUM_WEBRTC
int32_t atrium_voice_note_test(uint64_t id, uint32_t op) { return 0; }
void atrium_voice_note_pause(uint64_t id, uint32_t pause) {}
int32_t atrium_voice_note_wait(uint64_t id, uint32_t minimum_ms) { return 0; }
int32_t atrium_voice_note_supported(void) { return 0; }
uint64_t atrium_voice_note_open(uint32_t mode, const uint8_t *bytes, size_t len) { return 0; }
int32_t atrium_voice_note_poll(uint64_t id, uint64_t *ms, uint64_t *size, uint64_t *duration) { return -1; }
int32_t atrium_voice_note_copy(uint64_t id, uint8_t *out, size_t len, uint8_t *peaks, size_t count) { return 0; }
void atrium_voice_note_stop(uint64_t id, uint32_t cancel) {}
#else
int32_t atrium_voice_note_supported(void) { return 1; }
#define NOTE_BYTES (4 * 1024 * 1024)
#define NOTE_SECONDS 120
#define NOTE_RATE 48000
#define NOTE_BUCKETS (NOTE_SECONDS * 50)

typedef struct {
    uint64_t id;
    gboolean playing, synthetic;
    gint cancel, stop, failed, samples;
    gint status, pause, phase;
    guint position, duration, paused_ticks;
    gboolean hold_resume, waiting;
    gint advance;
    guint cancel_at, submitted;
    GByteArray *data;
    guint8 peaks[NOTE_BUCKETS]; // one peak per 20 ms, reduced after EOS
} VoiceNote;

static VoiceNote *current_note;

enum { NOTE_RUNNING = 2, NOTE_PAUSED, NOTE_PAUSING, NOTE_RESUMING };

static gboolean note_reached(VoiceNote *n, guint minimum_ms) {
    if (!minimum_ms) return FALSE;
    if (!n->playing) return (guint)g_atomic_int_get(&n->samples) / (NOTE_RATE / 1000) >= minimum_ms;
    if (n->phase == NOTE_PAUSED) return n->paused_ticks >= 3 && n->position >= minimum_ms;
    return n->phase == NOTE_RUNNING && n->position >= minimum_ms;
}

// Synthetic fixtures only. Zero id waits for cancellation to drain.
int32_t atrium_voice_note_wait(uint64_t id, uint32_t minimum_ms) {
    gint64 deadline = g_get_monotonic_time() + 10 * G_TIME_SPAN_SECOND;
    g_mutex_lock(&lock);
    if (!id) {
        while (note_busy && !current_note && g_cond_wait_until(&drained, &lock, deadline)) {}
        gboolean idle = !note_busy;
        g_mutex_unlock(&lock);
        return idle;
    }
    VoiceNote *n = current_note;
    if (n && n->id == id && n->synthetic) n->paused_ticks = 0;
    while (n && n->id == id && n->synthetic && !n->status && !note_reached(n, minimum_ms)) {
        if (!g_cond_wait_until(&drained, &lock, deadline)) break;
        n = current_note;
    }
    gboolean ok = n && n->id == id && n->synthetic && (n->status == 1 || note_reached(n, minimum_ms));
    g_mutex_unlock(&lock);
    return ok;
}

static void note_free(gpointer data) {
    VoiceNote *n = data;
    g_byte_array_unref(n->data);
}

// Raw mono S16LE on both pipelines. Enforce the decoded limit independently
// of the sender's size, timestamps and duration. No PCM leaves this callback.
static GstPadProbeReturn note_pcm(GstPad *pad, GstPadProbeInfo *info, gpointer user) {
    VoiceNote *n = user;
    GstBuffer *buf = GST_PAD_PROBE_INFO_BUFFER(info);
    GstMapInfo m;
    if (!gst_buffer_map(buf, &m, GST_MAP_READ)) {
        g_atomic_int_set(&n->failed, 1);
        return GST_PAD_PROBE_DROP;
    }
    guint offset = g_atomic_int_get(&n->samples);
    guint remaining = NOTE_RATE * NOTE_SECONDS - offset;
    gboolean full = m.size / 2 > remaining;
    if (full) {
        if (n->playing) g_atomic_int_set(&n->failed, 1);
        else g_atomic_int_set(&n->stop, 1);
    } else {
        if (!n->playing) {
            for (gsize i = 0; i + 1 < m.size; i += 2) {
                gint sample = (gint16)GST_READ_UINT16_LE(m.data + i);
                guint bucket = (offset + i / 2) / (NOTE_RATE / 50);
                n->peaks[bucket] = MAX(n->peaks[bucket], MIN(255, ABS(sample) / 128));
            }
        }
        g_atomic_int_set(&n->samples, offset + m.size / 2);
        if (n->synthetic) {
            g_mutex_lock(&lock);
            g_cond_broadcast(&drained);
            g_mutex_unlock(&lock);
        }
    }
    gst_buffer_unmap(buf, &m);
    return full ? GST_PAD_PROBE_DROP : GST_PAD_PROBE_OK;
}

static void note_ogg(GstElement *sink, GstBuffer *buf, GstPad *pad, gpointer user) {
    VoiceNote *n = user;
    GstMapInfo m;
    if (!gst_buffer_map(buf, &m, GST_MAP_READ)) {
        g_atomic_int_set(&n->failed, 1);
        return;
    }
    if (m.size > NOTE_BYTES - n->data->len) g_atomic_int_set(&n->failed, 1);
    else g_byte_array_append(n->data, m.data, m.size);
    gst_buffer_unmap(buf, &m);
}

// Test-only controls: advance paused time, stop at the resume authorization
// boundary, wait for that boundary, or inspect the last synthetic claim.
static uint64_t last_test_resume;

int32_t atrium_voice_note_test(uint64_t id, uint32_t op) {
    g_mutex_lock(&lock);
    VoiceNote *n = current_note;
    gboolean ok = FALSE;
    if (op == 5) {
        gint count = n && n->id == id && n->synthetic && n->status ? (gint)n->submitted : -1;
        g_mutex_unlock(&lock);
        return count;
    }
    if (op == 4) ok = id && id == last_test_resume;
    else if (n && n->id == id && n->synthetic && n->playing && !n->status) {
        if (op == 1 && n->phase == NOTE_PAUSED) {
            g_atomic_int_set(&n->advance, 150);
            ok = TRUE;
        } else if (op == 2 && n->phase == NOTE_PAUSED) {
            n->hold_resume = TRUE;
            ok = TRUE;
        } else if (op == 3 && n->hold_resume) {
            gint64 until = g_get_monotonic_time() + 10 * G_TIME_SPAN_SECOND;
            while (current_note == n && !n->waiting && !n->status &&
                   g_cond_wait_until(&drained, &lock, until)) {}
            ok = current_note == n && n->waiting;
        }
    }
    g_mutex_unlock(&lock);
    return ok;
}

// The same lock orders stop and the worker's claim of a transition. A
// claimed transition is already in flight; never wait for GStreamer while
// holding the UI lock. Cancellation still forces teardown after the call.
static gboolean note_claim(VoiceNote *n, GstState *target, gboolean *change) {
    g_mutex_lock(&lock);
    if (n->synthetic && n->hold_resume && n->phase == NOTE_RESUMING) {
        gint64 until = g_get_monotonic_time() + 10 * G_TIME_SPAN_SECOND;
        n->waiting = TRUE;
        g_cond_broadcast(&drained);
        while (current_note == n && g_cond_wait_until(&drained, &lock, until)) {}
    }
    gboolean valid = current_note == n && !g_atomic_int_get(&n->cancel) && !g_atomic_int_get(&n->failed);
    if (valid) {
        GstState wanted = n->pause ? GST_STATE_PAUSED : GST_STATE_PLAYING;
        *change = *target != wanted;
        *target = wanted;
        if (n->synthetic && *change && wanted == GST_STATE_PLAYING) last_test_resume = n->id;
    }
    g_mutex_unlock(&lock);
    return valid;
}

static gboolean note_update(VoiceNote *n, GstElement *pipe, GstState *target) {
    gboolean change;
    if (!note_claim(n, target, &change)) return FALSE;
    GstState wanted = *target;
    if (change) {
        if (g_atomic_int_get(&n->cancel)) return FALSE;
        if (gst_element_set_state(pipe, wanted) == GST_STATE_CHANGE_FAILURE) return FALSE;
        // A cancellation during the call should go straight to NULL.
        if (g_atomic_int_get(&n->cancel)) return FALSE;
    }
    GstState actual;
    GstStateChangeReturn result = gst_element_get_state(pipe, &actual, NULL, 0);
    if (result == GST_STATE_CHANGE_FAILURE) return FALSE;
    if (result == GST_STATE_CHANGE_ASYNC || actual != wanted) return TRUE;

    // Decoded samples include preroll and sink buffering. Query stream time
    // on the first paused tick, then freeze it until playback resumes.
    gint64 pos = -1, duration = -1;
    if (!gst_element_query_position(pipe, GST_FORMAT_TIME, &pos)) pos = -1;
    if (!n->duration && !gst_element_query_duration(pipe, GST_FORMAT_TIME, &duration)) duration = -1;
    g_mutex_lock(&lock);
    if (current_note == n && (wanted == GST_STATE_PAUSED) == !!n->pause) {
        if (n->phase != NOTE_PAUSED && pos >= 0 && pos <= NOTE_SECONDS * GST_SECOND)
            n->position = MAX(n->position, (guint)(pos / GST_MSECOND));
        if (duration > 0 && duration <= NOTE_SECONDS * GST_SECOND)
            n->duration = duration / GST_MSECOND;
        n->phase = wanted == GST_STATE_PAUSED ? NOTE_PAUSED : NOTE_RUNNING;
        if (n->synthetic) {
            n->paused_ticks = wanted == GST_STATE_PAUSED ? n->paused_ticks + 1 : 0;
            g_cond_broadcast(&drained);
        }
    }
    g_mutex_unlock(&lock);
    return TRUE;
}

void atrium_voice_note_pause(uint64_t id, uint32_t pause) {
    g_mutex_lock(&lock);
    VoiceNote *n = current_note;
    if (n && n->id == id && n->playing && !n->status &&
        n->phase == (pause ? NOTE_RUNNING : NOTE_PAUSED)) {
        n->phase = pause ? NOTE_PAUSING : NOTE_RESUMING;
        n->pause = !!pause;
    }
    g_mutex_unlock(&lock);
}

static gpointer note_run(gpointer user) {
    VoiceNote *n = user;
    gboolean success = FALSE, finishing = FALSE, expired = FALSE;
    const char *device = n->playing
        ? (n->synthetic ? "fakesink sync=true" : "autoaudiosink")
        : (n->synthetic ? "audiotestsrc is-live=true" : "autoaudiosrc");
    char *desc = n->playing
        ? g_strdup_printf("appsrc name=input caps=application/ogg ! oggdemux ! opusdec ! "
            "audioconvert ! audioresample ! audio/x-raw,format=S16LE,channels=1,rate=48000 ! "
            "identity name=pcm ! audioconvert ! audioresample ! %s name=device", device)
        : g_strdup_printf("%s name=device ! audioconvert ! audioresample ! "
            "audio/x-raw,format=S16LE,channels=1,rate=48000 ! identity name=pcm ! "
            "opusenc bitrate=32000 ! oggmux ! fakesink name=output signal-handoffs=true sync=false", device);
    GError *err = NULL;
    GstElement *pipe = gst_parse_launch(desc, &err);
    g_free(desc);
    GstBus *bus = NULL;
    if (err || !pipe || g_atomic_int_get(&n->cancel)) goto done;
    bus = gst_element_get_bus(pipe);
    GstElement *pcm = gst_bin_get_by_name(GST_BIN(pipe), "pcm");
    GstPad *pad = gst_element_get_static_pad(pcm, "src");
    gst_pad_add_probe(pad, GST_PAD_PROBE_TYPE_BUFFER, note_pcm, n, NULL);
    gst_object_unref(pad);
    gst_object_unref(pcm);
    if (!n->playing) {
        GstElement *sink = gst_bin_get_by_name(GST_BIN(pipe), "output");
        g_signal_connect(sink, "handoff", G_CALLBACK(note_ogg), n);
        gst_object_unref(sink);
    }
    if (g_atomic_int_get(&n->cancel)) goto done;
    if (gst_element_set_state(pipe, GST_STATE_PLAYING) == GST_STATE_CHANGE_FAILURE) goto done;
    if (n->cancel_at == 1) g_atomic_int_set(&n->cancel, 1);
    if (g_atomic_int_get(&n->cancel)) goto done;
    if (!n->synthetic) {
        GstElement *dev = gst_bin_get_by_name(GST_BIN(pipe), "device");
        gboolean real = real_device(dev);
        gst_object_unref(dev);
        if (!real) goto done;
    }
    if (n->playing) {
        GstElement *src = gst_bin_get_by_name(GST_BIN(pipe), "input");
        GstBuffer *buf = gst_buffer_new_memdup(n->data->data, n->data->len);
        GstFlowReturn flow = GST_FLOW_FLUSHING;
        if (!g_atomic_int_get(&n->cancel)) {
            g_signal_emit_by_name(src, "push-buffer", buf, &flow);
            n->submitted++;
        }
        if (n->cancel_at == 2) g_atomic_int_set(&n->cancel, 1);
        gst_buffer_unref(buf);
        if (flow == GST_FLOW_OK && !g_atomic_int_get(&n->cancel)) {
            g_signal_emit_by_name(src, "end-of-stream", &flow);
            n->submitted++;
        }
        gst_object_unref(src);
        if (flow != GST_FLOW_OK) goto done;
    }
    gint64 start = g_get_monotonic_time();
    gint64 deadline = start + (NOTE_SECONDS + 5) * G_TIME_SPAN_SECOND;
    GstState target = GST_STATE_PLAYING;
    gint64 last = start, pause_budget = 5 * G_TIME_SPAN_MINUTE;
    while (!g_atomic_int_get(&n->cancel) && !g_atomic_int_get(&n->failed)) {
        gint64 now = g_get_monotonic_time();
        if (n->playing) {
            // Spend at most five minutes paused across all transitions.
            // Keep the original active-time and first-sample limits.
            if (target == GST_STATE_PAUSED) {
                gint64 delta = now - last;
                pause_budget -= delta;
                if (n->synthetic) pause_budget -= g_atomic_int_exchange(&n->advance, 0) * G_TIME_SPAN_SECOND;
                if (pause_budget <= 0) {
                    expired = TRUE;
                    break;
                }
                deadline += delta;
                start += delta;
            }
            last = now;
            if (!note_update(n, pipe, &target)) break;
        }
        if (now >= deadline || (!g_atomic_int_get(&n->samples) && now - start > 8 * G_TIME_SPAN_SECOND)) break;
        if (!n->playing && !finishing && (g_atomic_int_get(&n->stop) || now - start >= NOTE_SECONDS * G_TIME_SPAN_SECOND)) {
            finishing = TRUE;
            deadline = now + 3 * G_TIME_SPAN_SECOND;
            if (!gst_element_send_event(pipe, gst_event_new_eos())) break;
        }
        if (g_atomic_int_get(&n->cancel)) break;
        GstMessage *msg = gst_bus_timed_pop_filtered(bus, 20 * GST_MSECOND, GST_MESSAGE_ERROR | GST_MESSAGE_EOS);
        if (msg) {
            success = GST_MESSAGE_TYPE(msg) == GST_MESSAGE_EOS && (n->playing || finishing);
            gst_message_unref(msg);
            break;
        }
    }
done:
    g_clear_error(&err);
    if (pipe) {
        gst_element_set_state(pipe, GST_STATE_NULL);
        gst_object_unref(pipe);
    }
    if (bus) gst_object_unref(bus);
    g_mutex_lock(&lock);
    note_busy = FALSE;
    g_cond_broadcast(&drained);
    n->status = expired ? -2 : success && !g_atomic_int_get(&n->failed) && n->data->len &&
        g_atomic_int_get(&n->samples) >= (n->playing ? 1 : NOTE_RATE / 2) ? 1 : -1;
    g_mutex_unlock(&lock);
    g_atomic_rc_box_release_full(n, note_free);
    return NULL;
}

// Bit 0 selects playback; bit 1 selects synthetic devices (tests only).
uint64_t atrium_voice_note_open(uint32_t mode, const uint8_t *bytes, size_t len) {
    if ((mode > 3 && mode != 7 && mode != 11) || len > NOTE_BYTES || !gst_init_check(NULL, NULL, NULL)) return 0;
    if ((mode & 1) ? (len < 4 || memcmp(bytes, "OggS", 4)) : len != 0) return 0;
#if defined(ATRIUM_TEST_VOICE_X11) || defined(ATRIUM_TEST_CALL_X11)
    // Force synthetic voice-note devices in either X11 audio fixture build.
    mode |= 2;
#endif
#ifdef ATRIUM_TEST_VOICE_X11
    // The X11 voice fixture checks this marker before launch and counts opens.
    g_print("atrium-test-voice-x11:%s\n", (mode & 1) ? "play" : "record");
#endif
    g_mutex_lock(&lock);
    uint64_t id = 0;
    if (!note_busy && !current_note && !workers) {
        VoiceNote *n = g_atomic_rc_box_new0(VoiceNote);
        n->id = ++serial;
        n->playing = mode & 1;
        n->synthetic = mode & 2;
        // Synthetic playback only: cancel on return from activation (7) or push (11).
        n->cancel_at = mode >> 2;
        n->data = g_byte_array_new();
        if (len) g_byte_array_append(n->data, bytes, len);
        GThread *thread = g_thread_try_new("voice-note", note_run, n, NULL);
        if (thread) {
            note_busy = TRUE;
            current_note = g_atomic_rc_box_acquire(n);
            id = n->id;
            g_thread_unref(thread);
        } else g_atomic_rc_box_release_full(n, note_free);
    }
    g_mutex_unlock(&lock);
    return id;
}

int32_t atrium_voice_note_poll(uint64_t id, uint64_t *ms, uint64_t *size, uint64_t *duration) {
    g_mutex_lock(&lock);
    VoiceNote *n = current_note;
    gint status = -1;
    if (n && n->id == id) {
        status = n->status ? n->status : n->phase;
        *duration = n->duration;
        *ms = n->playing && !n->status ? n->position : g_atomic_int_get(&n->samples) / (NOTE_RATE / 1000);
        *size = status == 1 ? n->data->len : 0;
    }
    g_mutex_unlock(&lock);
    return status;
}

int32_t atrium_voice_note_copy(uint64_t id, uint8_t *out, size_t len, uint8_t *peaks, size_t count) {
    g_mutex_lock(&lock);
    VoiceNote *n = current_note;
    gboolean ok = n && n->id == id && n->status == 1 && !n->playing && len == n->data->len && count == 64;
    if (ok) {
        memcpy(out, n->data->data, len);
        guint buckets = (g_atomic_int_get(&n->samples) + 959) / 960;
        memset(peaks, 0, count);
        for (guint i = 0; i < buckets; ++i) {
            guint j = i * count / buckets;
            peaks[j] = MAX(peaks[j], n->peaks[i]);
        }
    }
    g_mutex_unlock(&lock);
    return ok;
}

void atrium_voice_note_stop(uint64_t id, uint32_t cancel) {
    g_mutex_lock(&lock);
    VoiceNote *n = current_note;
    if (n && n->id == id) {
        if (cancel) {
            current_note = NULL;
            g_atomic_int_set(&n->cancel, 1);
            if (n->synthetic) g_cond_broadcast(&drained);
            g_atomic_rc_box_release_full(n, note_free);
        } else g_atomic_int_set(&n->stop, 1);
    }
    g_mutex_unlock(&lock);
}
#endif
