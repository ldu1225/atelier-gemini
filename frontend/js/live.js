/* Voice & live-camera session (v12):
 * - Decouples WebSocket + audio playback from microphone so text chat & AI voice ALWAYS work even if mic is denied/blocked!
 * - Reconnects with backoff and the server-issued session id, so the conversation continues where it stopped.
 * - On-demand enableMic() / disableMic() with live user-voice + AI-voice dual RMS metering for orb resonance.
 * - Full state memory sync (name, gender, body profile, appearance, weather, worn items, sizes, saved looks).
 */

(function () {
  "use strict";

  const toBase64 = (bytes) => {
    let bin = "";
    for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    return btoa(bin);
  };

  class LiveStylist {
    constructor(on) {
      this.on = on;
      this.sources = new Set();
      this.nextAt = 0;
      this.camStream = null;
      this.camTimer = null;
      this.stream = null;
      this.inp = null;
      this.proc = null;
      this.inMeter = null;
      this.micSeq = 0;
      this.micState = "off"; // "off" | "on" | "blocked"
      this.isReady = false;
      this.hadReady = false;
      this.reconnects = 0;
      this.reconnectTimer = null;
      this.fatalError = false;
      this.lastHello = null;
      this.sid = "";
      this.pendingMsgs = [];
      this._flushingReady = false;
    }

    async start(helloPayload) {
      this.lastHello = helloPayload || {};
      this.out = new AudioContext({ sampleRate: 24000 });
      this.out.resume().catch(() => {});
      if (this.ended) {
        this._closeAudio();
        return;
      }
      this.meter = this.out.createAnalyser();
      this.meter.fftSize = 512;
      this.meter.connect(this.out.destination);

      this._openSocket(this.lastHello);
      this.tick();
    }

    _openSocket(helloPayload) {
      if (this.ended) return;
      const scheme = location.protocol === "https:" ? "wss:" : "ws:";
      const ws = new WebSocket(`${scheme}//${location.host}/ws/live`);
      this.ws = ws;
      ws.onopen = () => {
        if (this.ended || this.ws !== ws) return;
        const freshHello = typeof this.on.getHello === "function" ? this.on.getHello() : helloPayload || this.lastHello || {};
        this.lastHello = freshHello;
        this.send({ type: "hello", ...freshHello, sid: this.sid });
      };
      ws.onclose = () => {
        if (this.ended || this.ws !== ws) return;
        this.isReady = false;
        this._flushingReady = false;
        if (this.hadReady && !this.fatalError && this.reconnects < 10) {
          this.reconnects++;
          if (typeof this.on.reconnecting === "function") this.on.reconnecting(this.reconnects);
          this.reconnectTimer = setTimeout(() => {
            this.reconnectTimer = null;
            if (!this.ended) this._openSocket(this.lastHello);
          }, Math.min(5000, 250 * 2 ** (this.reconnects - 1)));
          return;
        }
        this.stop();
      };
      ws.onmessage = (e) => {
        if (this.ended || this.ws !== ws) return;
        let msg;
        try {
          msg = JSON.parse(e.data);
        } catch {
          return;
        }
        if (msg.type === "ready") {
          const isReconnect = this.hadReady;
          if (typeof msg.sid === "string") this.sid = msg.sid;
          this.isReady = true;
          this.hadReady = true;
          this.reconnects = 0;
          this._flushingReady = true;
          let readyRes;
          try {
            readyRes = this.on.ready(isReconnect);
          } catch (err) {
            if (this.ws === ws) this._flushingReady = false;
            throw err;
          }
          const finishFlush = () => {
            if (this.ws === ws) this._flushingReady = false;
            if (!this.ended && this.ws === ws && this.isReady) this.flushPending();
          };
          if (readyRes && typeof readyRes.then === "function") {
            Promise.race([readyRes, new Promise((r) => setTimeout(r, 1500))])
              .catch(() => {})
              .finally(finishFlush);
          } else {
            finishFlush();
          }
          // Keep existing mic alive on reconnect; auto-try once on initial start without tearing down WS if denied.
          if (this.stream && this.inp) {
            this._setMicState("on");
          } else if (!isReconnect) {
            this.enableMic().catch(() => {});
          }
        } else if (msg.type === "audio") {
          this.play(msg.data);
        } else if (msg.type === "interrupted") {
          this.hush();
          this.on.message(msg);
        } else if (msg.type === "error") {
          if (!this.hadReady || msg.fatal) this.fatalError = true;
          this.on.message(msg);
        } else {
          this.on.message(msg);
        }
      };
    }

    flushPending() {
      while (this.pendingMsgs.length && this.ws && this.ws.readyState === WebSocket.OPEN && this.isReady) {
        this.ws.send(JSON.stringify(this.pendingMsgs.shift()));
      }
    }

    resumePlayback() {
      if (this.out && this.out.state === "suspended") {
        this.out.resume().catch(() => {});
      }
    }

    _setMicState(next) {
      this.micState = next;
      if (typeof this.on.micState === "function") this.on.micState(next);
    }

    async enableMic() {
      if (this.ended) return false;
      this.resumePlayback();
      if (this.stream && this.inp) {
        this._setMicState("on");
        return true;
      }
      const seq = ++this.micSeq;
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        this._setMicState("blocked");
        return false;
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        });
        if (this.ended || seq !== this.micSeq) {
          stream.getTracks().forEach((t) => t.stop());
          return false;
        }
        this._releaseMic();
        this.stream = stream;
        await this.captureMic();
        if (this.ended || seq !== this.micSeq) return false;
        this._setMicState("on");
        return true;
      } catch {
        if (!this.ended && seq === this.micSeq) this._setMicState("blocked");
        return false;
      }
    }

    _releaseMic() {
      if (this.proc) {
        this.proc.port.onmessage = null;
        try {
          this.proc.disconnect();
        } catch {
          // Ignore already disconnected processor.
        }
        this.proc = null;
      }
      if (this.stream) {
        this.stream.getTracks().forEach((t) => t.stop());
        this.stream = null;
      }
      if (this.inp) {
        this.inp.close().catch(() => {});
        this.inp = null;
      }
      this.inMeter = null;
    }

    disableMic() {
      this.micSeq++;
      this._releaseMic();
      this._setMicState("off");
    }

    syncContext(ctxPayload) {
      return this.send({ type: "context", ...(ctxPayload || {}) });
    }

    async startCamera(videoEl) {
      this.stopCamera(videoEl);
      const seq = (this.camSeq = (this.camSeq || 0) + 1);
      this.camVideoEl = videoEl;
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user", width: { ideal: 960 }, height: { ideal: 1280 } },
        audio: false,
      });
      if (this.ended || seq !== this.camSeq) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      this.camStream = stream;
      try {
        videoEl.srcObject = stream;
        await videoEl.play();
      } catch (err) {
        this.stopCamera(videoEl);
        throw err;
      }
      if (this.ended || seq !== this.camSeq) {
        this.stopCamera(videoEl);
        return;
      }
      const canvas = document.createElement("canvas");
      const sendFrame = () => {
        if (!this.isReady || !this.camStream || !videoEl.videoWidth || !videoEl.videoHeight) return;
        const scale = Math.min(1, 720 / Math.max(videoEl.videoWidth, videoEl.videoHeight));
        canvas.width = Math.round(videoEl.videoWidth * scale);
        canvas.height = Math.round(videoEl.videoHeight * scale);
        canvas.getContext("2d").drawImage(videoEl, 0, 0, canvas.width, canvas.height);
        this.send({ type: "video", data: canvas.toDataURL("image/jpeg", 0.78).split(",")[1] });
      };
      sendFrame();
      this.camTimer = setInterval(sendFrame, 1800);
    }

    stopCamera(videoEl) {
      this.camSeq = (this.camSeq || 0) + 1;
      if (this.camTimer) {
        clearInterval(this.camTimer);
        this.camTimer = null;
      }
      if (this.camStream) {
        this.camStream.getTracks().forEach((t) => t.stop());
        this.camStream = null;
      }
      const target = videoEl || this.camVideoEl;
      if (target) target.srcObject = null;
      this.camVideoEl = null;
    }

    send(msg) {
      if (this.ended) return false;
      const isControl = Boolean(msg && (msg.type === "hello" || msg.type === "stop"));
      const isBootstrap = Boolean(msg && (msg.type === "context" || msg.type === "video"));
      const isQueueable = Boolean(msg && (msg.type === "text" || msg.type === "fitted" || msg.type === "design_done"));
      const canSendNow =
        this.ws &&
        this.ws.readyState === WebSocket.OPEN &&
        (isControl ? true : this.isReady && (!this._flushingReady || isBootstrap || !isQueueable));
      if (canSendNow) {
        this.ws.send(JSON.stringify(msg));
        return true;
      }
      if (msg && msg.type === "fitted") {
        const fid = typeof msg.fit_id === "string" && msg.fit_id ? msg.fit_id : "";
        const idx = fid
          ? this.pendingMsgs.findIndex((m) => m.type === "fitted" && m.fit_id === fid)
          : this.pendingMsgs.findIndex((m) => m.type === "fitted" && !m.fit_id);
        if (idx >= 0) {
          this.pendingMsgs.splice(idx, 1);
          this.pendingMsgs.push(msg);
          return true;
        }
        const fittedCount = this.pendingMsgs.filter((m) => m.type === "fitted").length;
        if (fittedCount >= 6) {
          const dropIdx = this.pendingMsgs.findIndex((m) => m.type === "fitted");
          if (dropIdx >= 0) this.pendingMsgs.splice(dropIdx, 1);
        }
        this.pendingMsgs.push(msg);
        return true;
      }
      if (msg && msg.type === "design_done") {
        this.pendingMsgs = this.pendingMsgs.filter((m) => m.type !== "design_done" || m.request_id !== msg.request_id);
        this.pendingMsgs.push(msg);
        return true;
      }
      if (msg && msg.type === "text") {
        const textCount = this.pendingMsgs.filter((m) => m.type === "text").length;
        if (textCount < 5) {
          this.pendingMsgs.push(msg);
          return true;
        }
      }
      return false;
    }

    // Capture runs on the audio thread, so drawing a new outfit can never swallow part of a sentence.
    async captureMic() {
      if (this.ended || !this.stream) return;
      const ctx = new AudioContext();
      const stream = this.stream;
      this.inp = ctx;
      ctx.resume().catch(() => {});
      const src = ctx.createMediaStreamSource(stream);
      this.inMeter = ctx.createAnalyser();
      this.inMeter.fftSize = 512;
      src.connect(this.inMeter);
      await ctx.audioWorklet.addModule("/js/mic-worklet.js");
      if (this.ended || this.inp !== ctx) return;
      const node = new AudioWorkletNode(ctx, "mic-capture", { numberOfOutputs: 0, channelCount: 1, channelCountMode: "explicit" });
      node.port.onmessage = (e) => {
        if (this.inp === ctx) this.sendMic(e.data);
      };
      this.proc = node;
      src.connect(node);
    }

    // A short network hiccup must not lose words either: keep the last seconds and send them when it is back.
    sendMic(buffer) {
      const data = toBase64(new Uint8Array(buffer));
      this.micQueue = this.micQueue || [];
      this.micQueue.push(data);
      if (this.micQueue.length > 60) this.micQueue.shift();
      if (!this.isReady || !this.ws || this.ws.readyState !== WebSocket.OPEN) return;
      for (const chunk of this.micQueue.splice(0)) this.send({ type: "audio", data: chunk });
    }

    play(b64) {
      if (!this.out) return;
      this.resumePlayback();
      const bin = atob(b64);
      const n = bin.length >> 1;
      if (!n) return;
      const buf = this.out.createBuffer(1, n, 24000);
      const ch = buf.getChannelData(0);
      for (let i = 0; i < n; i++) {
        const v = bin.charCodeAt(i * 2) | (bin.charCodeAt(i * 2 + 1) << 8);
        ch[i] = (v > 32767 ? v - 65536 : v) / 32768;
      }
      const node = this.out.createBufferSource();
      node.buffer = buf;
      node.connect(this.meter);
      this.nextAt = Math.max(this.out.currentTime, this.nextAt);
      node.start(this.nextAt);
      this.nextAt += buf.duration;
      this.sources.add(node);
      node.onended = () => this.sources.delete(node);
    }

    hush() {
      this.sources.forEach((s) => {
        try {
          s.stop();
        } catch {
          // Ignore already-ended AudioBufferSourceNode.
        }
      });
      this.sources.clear();
      this.nextAt = 0;
    }

    _rms(analyser, gain) {
      if (!analyser) return 0;
      const data = new Uint8Array(analyser.fftSize);
      analyser.getByteTimeDomainData(data);
      let sum = 0;
      for (const v of data) sum += ((v - 128) / 128) ** 2;
      return Math.min(1, Math.sqrt(sum / data.length) * gain);
    }

    tick() {
      if (this.ended || !this.out) return;
      const outLvl = this._rms(this.meter, 4.5);
      const inLvl = this._rms(this.inMeter, 6.2);
      const level = Math.max(outLvl, inLvl);
      const source = inLvl > 0.08 && inLvl >= outLvl ? "user" : outLvl > 0.05 ? "ai" : "idle";
      this.on.level(level, source);
      requestAnimationFrame(() => this.tick());
    }

    _closeAudio() {
      this._releaseMic();
      if (this.out) {
        this.out.close().catch(() => {});
        this.out = null;
      }
      this.meter = null;
    }

    stop() {
      if (this.ended) return;
      this.ended = true;
      if (this.reconnectTimer) {
        clearTimeout(this.reconnectTimer);
        this.reconnectTimer = null;
      }
      this.micSeq++;
      this.isReady = false;
      this._flushingReady = false;
      this.pendingMsgs.length = 0;
      this.stopCamera();
      const ws = this.ws;
      this.ws = null;
      if (ws && ws.readyState === WebSocket.OPEN) {
        try {
          ws.send(JSON.stringify({ type: "stop" }));
        } catch {
          // Ignore close race.
        }
      }
      if (ws) ws.close();
      this.hush();
      this._closeAudio();
      this.on.end();
    }
  }

  window.LiveStylist = LiveStylist;
})();
