// Captures microphone audio, downsamples to 16 kHz mono Int16 PCM and posts ~80 ms frames
// (1280 samples, the frame size openWakeWord expects) plus an RMS level for the UI.
class PcmCapture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / 16000;
    this.acc = 0;
    this.sum = 0;
    this.count = 0;
    this.out = new Int16Array(1280);
    this.idx = 0;
    this.levelSum = 0;
  }
  process(inputs) {
    const input = inputs[0];
    if (!input || !input[0]) return true;
    const ch = input[0];
    for (let i = 0; i < ch.length; i++) {
      this.sum += ch[i];
      this.count++;
      this.acc += 1;
      if (this.acc >= this.ratio) {
        this.acc -= this.ratio;
        const v = Math.max(-1, Math.min(1, this.sum / this.count));
        this.sum = 0;
        this.count = 0;
        this.levelSum += v * v;
        this.out[this.idx++] = v < 0 ? v * 0x8000 : v * 0x7fff;
        if (this.idx === this.out.length) {
          const level = Math.sqrt(this.levelSum / this.out.length);
          this.port.postMessage({ pcm: this.out.buffer, level }, [this.out.buffer]);
          this.out = new Int16Array(1280);
          this.idx = 0;
          this.levelSum = 0;
        }
      }
    }
    return true;
  }
}
registerProcessor("pcm-capture", PcmCapture);
