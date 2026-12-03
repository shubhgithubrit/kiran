(() => {
  const callBtn = document.getElementById("call-btn");
  const muteBtn = document.getElementById("mute-btn");
  const pauseBtn = document.getElementById("pause-btn");
  const wave = document.getElementById("wave");
  const callState = document.getElementById("call-state");
  const caption = document.getElementById("caption");
  const timerLatency = document.getElementById("timer-latency");
  const loanIdInput = document.getElementById("loan-id");
  const consentBadge = document.getElementById("consent-badge");
  const avatar2d = document.getElementById("avatar-2d");
  const avatar3d = document.getElementById("avatar-3d");
  const selfView = document.getElementById("self-view");
  const videoBtn = document.getElementById("video-btn");

  const PLAYBACK_SAMPLE_RATE = 24000;
  const CAPTURE_SAMPLE_RATE = 16000;

  let ws = null;
  let micContext = null;
  let micStream = null;
  let processorNode = null;
  let playbackContext = null;
  let nextPlaybackTime = 0;
  let muted = false;
  let paused = false;
  let callActive = false;
  let callStartedAt = 0;
  let timerInterval = null;
  let sentAt = 0;
  let captionSpeaker = null;
  let captionText = "";
  let videoMode = false;
  let webcamStream = null;
  let pendingKiranWords = "";

  function setState(text) {
    callState.textContent = text;
  }

  function downsampleTo16k(float32Input, inputSampleRate) {
    if (inputSampleRate === CAPTURE_SAMPLE_RATE) return float32Input;
    const ratio = inputSampleRate / CAPTURE_SAMPLE_RATE;
    const outLength = Math.floor(float32Input.length / ratio);
    const out = new Float32Array(outLength);
    for (let i = 0; i < outLength; i++) {
      out[i] = float32Input[Math.floor(i * ratio)];
    }
    return out;
  }

  function floatTo16BitPCM(float32Input) {
    const out = new Int16Array(float32Input.length);
    for (let i = 0; i < float32Input.length; i++) {
      const s = Math.max(-1, Math.min(1, float32Input[i]));
      out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
    return out;
  }

  async function startMic() {
    micStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    micContext = new (window.AudioContext || window.webkitAudioContext)();
    const source = micContext.createMediaStreamSource(micStream);
    processorNode = micContext.createScriptProcessor(4096, 1, 1);
    source.connect(processorNode);
    processorNode.connect(micContext.destination);
    processorNode.onaudioprocess = (event) => {
      if (!callActive || muted || paused) return;
      const input = event.inputBuffer.getChannelData(0);
      const down = downsampleTo16k(input, micContext.sampleRate);
      const pcm16 = floatTo16BitPCM(down);
      if (ws && ws.readyState === WebSocket.OPEN) {
        sentAt = performance.now();
        ws.send(pcm16.buffer);
      }
    };
  }

  function stopMic() {
    if (processorNode) processorNode.disconnect();
    if (micStream) micStream.getTracks().forEach((t) => t.stop());
    if (micContext) micContext.close();
    processorNode = null;
    micStream = null;
    micContext = null;
  }

  function markKiranSpeaking() {
    if (sentAt) {
      const latencyMs = Math.round(performance.now() - sentAt);
      timerLatency.textContent = `${formatTimer()} · Response latency ${(latencyMs / 1000).toFixed(1)}s`;
      sentAt = 0;
    }
    setState("Kiran is speaking…");
    wave.classList.add("active");
  }

  function playPcm16(arrayBuffer) {
    if (!playbackContext) {
      playbackContext = new (window.AudioContext || window.webkitAudioContext)({
        sampleRate: PLAYBACK_SAMPLE_RATE,
      });
      nextPlaybackTime = playbackContext.currentTime;
    }
    const int16 = new Int16Array(arrayBuffer);
    const float32 = new Float32Array(int16.length);
    for (let i = 0; i < int16.length; i++) float32[i] = int16[i] / 0x8000;

    const buffer = playbackContext.createBuffer(1, float32.length, PLAYBACK_SAMPLE_RATE);
    buffer.copyToChannel(float32, 0);

    const source = playbackContext.createBufferSource();
    source.buffer = buffer;
    source.connect(playbackContext.destination);

    const startAt = Math.max(nextPlaybackTime, playbackContext.currentTime);
    source.start(startAt);
    nextPlaybackTime = startAt + buffer.duration;

    markKiranSpeaking();
  }

  async function enableVideoMode() {
    try {
      webcamStream = await navigator.mediaDevices.getUserMedia({ video: true });
    } catch (err) {
      caption.textContent = `Camera error: ${err.message || err}`;
      return;
    }
    selfView.srcObject = webcamStream;
    avatar2d.hidden = true;
    selfView.hidden = false;
    videoBtn.classList.add("active");
    videoMode = true;
    // Kiran's avatar only appears once a call is actually connected; before
    // that (or if the call has ended), only the user's own camera shows.
    await syncAvatarVisibility();
  }

  function disableVideoMode() {
    videoMode = false;
    videoBtn.classList.remove("active");
    avatar2d.hidden = false;
    selfView.hidden = true;
    if (webcamStream) {
      webcamStream.getTracks().forEach((t) => t.stop());
      webcamStream = null;
    }
    selfView.srcObject = null;
    avatar3d.hidden = true;
    if (window.KiranAvatar) window.KiranAvatar.hide();
  }

  async function syncAvatarVisibility() {
    if (videoMode && callActive) {
      avatar3d.hidden = false;
      if (window.KiranAvatar) {
        const ok = await window.KiranAvatar.show();
        if (!ok) {
          caption.textContent = "Kiran's avatar failed to load — staying in audio mode.";
          disableVideoMode();
        }
      }
    } else {
      avatar3d.hidden = true;
      if (window.KiranAvatar) window.KiranAvatar.hide();
    }
  }

  function formatTimer() {
    const elapsed = Math.floor((Date.now() - callStartedAt) / 1000);
    const mm = String(Math.floor(elapsed / 60)).padStart(2, "0");
    const ss = String(elapsed % 60).padStart(2, "0");
    return `${mm}:${ss}`;
  }

  async function startCall() {
    const loanId = loanIdInput.value.trim() || "LN-48213";
    const backendOrigin = (window.KIRAN_CONFIG && window.KIRAN_CONFIG.backendOrigin) || window.location.origin;
    const wsOrigin = backendOrigin.replace(/^http/, "ws");
    ws = new WebSocket(`${wsOrigin}/ws/call/${loanId}`);
    ws.binaryType = "arraybuffer";

    ws.onopen = async () => {
      callActive = true;
      callStartedAt = Date.now();
      captionSpeaker = null;
      captionText = "";
      pendingKiranWords = "";
      consentBadge.textContent = "Consent given";
      consentBadge.classList.add("live");
      setState("Listening…");
      wave.classList.add("active");
      callBtn.classList.add("hangup");
      callBtn.textContent = "📵";
      timerInterval = setInterval(() => {
        timerLatency.textContent = timerLatency.textContent.replace(/^\d\d:\d\d/, formatTimer());
      }, 1000);
      await syncAvatarVisibility();
      try {
        await startMic();
      } catch (err) {
        caption.textContent = `Microphone error: ${err.message || err}`;
        setState("Call ended — microphone unavailable");
        endCall();
      }
    };

    ws.onmessage = (event) => {
      if (event.data instanceof ArrayBuffer) {
        if (videoMode && window.KiranAvatar) {
          window.KiranAvatar.speakChunk(event.data, pendingKiranWords);
          pendingKiranWords = "";
          markKiranSpeaking();
        } else {
          playPcm16(event.data);
        }
        return;
      }
      try {
        const payload = JSON.parse(event.data);
        if (payload.type === "interrupted") {
          setState("Listening…");
          wave.classList.remove("active");
        }
        if (payload.type === "transcript") {
          // Gemini streams transcription as word-by-word deltas; accumulate
          // them until the speaker changes instead of showing one word at a time.
          if (payload.speaker !== captionSpeaker) {
            if (captionSpeaker === "kiran" && videoMode && window.KiranAvatar) {
              window.KiranAvatar.notifyTurnEnd();
            }
            captionSpeaker = payload.speaker;
            captionText = "";
          }
          captionText += payload.text;
          caption.textContent = `${payload.speaker === "kiran" ? "Kiran" : "You"}: ${captionText}`;
          if (payload.speaker === "borrower") setState("Kiran is thinking…");
          if (payload.speaker === "kiran") pendingKiranWords += payload.text;
        }
        if (payload.type === "session_error") {
          caption.textContent = payload.message;
          endCall("Call ended — connection lost");
        }
        if (payload.type === "call_completed") {
          endCall("Call ended by Kiran");
        }
      } catch (e) {
        /* ignore non-JSON text frames */
      }
    };

    ws.onclose = () => {
      if (ws) endCall();
    };
  }

  function endCall(reason) {
    callActive = false;
    stopMic();
    if (ws) {
      try {
        ws.send(JSON.stringify({ type: "end_call" }));
      } catch (e) {
        /* socket already closing */
      }
      ws.close();
    }
    ws = null;
    clearInterval(timerInterval);
    wave.classList.remove("active");
    setState(reason || "Call ended");
    callBtn.classList.remove("hangup");
    callBtn.textContent = "📞";
    // Video call mode is scoped to a single call: once it ends for any
    // reason (manual hangup, Kiran saying goodbye, or a dropped connection),
    // stop the camera and the avatar and return to the main screen.
    if (videoMode) disableVideoMode();
    // Reset the rest of the screen back to its pre-call idle state instead
    // of leaving the last thing said/shown on screen.
    caption.textContent = "Kiran will greet you here…";
    timerLatency.textContent = "00:00 · Response latency —";
    consentBadge.textContent = "Consent pending";
    consentBadge.classList.remove("live");
  }

  callBtn.addEventListener("click", () => {
    if (callActive) {
      endCall();
    } else {
      startCall();
    }
  });

  muteBtn.addEventListener("click", () => {
    muted = !muted;
    muteBtn.classList.toggle("active", muted);
  });

  pauseBtn.addEventListener("click", () => {
    paused = !paused;
    pauseBtn.classList.toggle("active", paused);
    setState(paused ? "Paused" : "Listening…");
  });

  videoBtn.addEventListener("click", () => {
    if (videoMode) {
      disableVideoMode();
    } else {
      enableVideoMode();
    }
  });
})();
