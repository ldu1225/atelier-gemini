/* Microphone -> 16 kHz mono PCM in 80 ms pieces, on the audio thread. */
class MicCapture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.step = sampleRate / 16000;
    this.pos = 0;
    this.sum = 0;
    this.count = 0;
    this.out = new Int16Array(1280);
    this.n = 0;
  }

  process(inputs) {
    const input = inputs[0] && inputs[0][0];
    if (!input) return true;
    for (const v of input) {
      this.sum += v;
      this.count++;
      this.pos++;
      if (this.pos < this.step) continue;
      this.pos -= this.step;
      this.out[this.n++] = Math.max(-1, Math.min(1, this.sum / this.count)) * 0x7fff;
      this.sum = this.count = 0;
      if (this.n === this.out.length) {
        this.port.postMessage(this.out.buffer, [this.out.buffer]);
        this.out = new Int16Array(1280);
        this.n = 0;
      }
    }
    return true;
  }
}
registerProcessor("mic-capture", MicCapture);
