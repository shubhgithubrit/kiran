// Kiran's 3D talking avatar, used only in "video call" mode.
//
// Lip-sync note: Gemini Live gives us raw PCM audio plus a separate stream of
// transcript text deltas - it does NOT give per-word or per-phoneme timing.
// So the mouth movement here is an approximation: each incoming audio chunk
// is paired with whatever transcript text arrived alongside it, and the
// chunk's exact duration (computed from its own sample count), then handed
// to TalkingHead's streamAudio() as a single "word" spanning that duration.
// This is not frame-accurate phoneme lip-sync, but keeps mouth movement
// genuinely driven by - and in sync with - the real audio being played.
import { TalkingHead } from "talkinghead";

const AVATAR_URL = "/static/avatars/kiran.glb";
const SAMPLE_RATE = 24000; // matches Gemini Live's output audio (PLAYBACK_SAMPLE_RATE in app.js)

let head = null;
let loadingPromise = null;
let streaming = false;

async function ensureAvatar() {
  if (head) return head;
  if (loadingPromise) return loadingPromise;
  loadingPromise = (async () => {
    const container = document.getElementById("avatar-3d");
    head = new TalkingHead(container, {
      lipsyncLang: "en",
      cameraView: "head",
      avatarMood: "neutral",
    });
    await head.showAvatar({
      url: AVATAR_URL,
      body: "F",
      avatarMood: "neutral",
      lipsyncLang: "en",
    });
    return head;
  })();
  try {
    return await loadingPromise;
  } catch (err) {
    console.error("[avatar] failed to load avatar", err);
    loadingPromise = null;
    throw err;
  }
}

async function show() {
  try {
    await ensureAvatar();
  } catch (err) {
    return false;
  }
  if (!streaming) {
    head.streamStart({ sampleRate: SAMPLE_RATE, lipsyncLang: "en", lipsyncType: "words" });
    streaming = true;
  }
  return true;
}

function hide() {
  if (head && streaming) {
    try {
      head.streamStop();
    } catch (err) {
      console.warn("[avatar] streamStop failed", err);
    }
    streaming = false;
  }
}

function speakChunk(arrayBuffer, text) {
  if (!head || !streaming) return;
  const pcm = new Int16Array(arrayBuffer);
  if (pcm.length === 0) return;
  const durationMs = (pcm.length / SAMPLE_RATE) * 1000;
  const r = { audio: pcm };
  if (text) {
    r.words = [text];
    r.wtimes = [0];
    r.wdurations = [durationMs];
  }
  try {
    head.streamAudio(r);
  } catch (err) {
    console.warn("[avatar] streamAudio failed", err);
  }
}

function notifyTurnEnd() {
  if (head && streaming) {
    try {
      head.streamNotifyEnd();
    } catch (err) {
      /* ignore */
    }
  }
}

window.KiranAvatar = { show, hide, speakChunk, notifyTurnEnd };
