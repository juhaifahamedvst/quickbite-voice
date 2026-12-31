// Runs next to the page, in the browser's sound thread. It never waits for anything.
// Ears: the microphone's 48,000 samples a second become 16,000, in pieces of 20 ms.
// Mouth: our 16,000 become what the loudspeaker wants. If nothing is there, it's quiet.
const OURS = 16000;

class Line extends AudioWorkletProcessor {
  constructor() {
    super();
    this.step = sampleRate / OURS;
    this.sum = 0;
    this.count = 0;
    this.piece = [];
    this.queue = [];
    this.at = 0;
    this.port.onmessage = ({ data }) => {
      if (data === "stop") this.queue = [];
      else this.queue.push(new Int16Array(data));
      if (data === "stop") this.at = 0;
    };
  }

  listen(sound) {
    for (const one of sound) {
      this.sum += one;
      this.count += 1;
      if (this.count < this.step) continue;
      const middle = Math.max(-1, Math.min(1, this.sum / this.count));
      this.piece.push(Math.round(middle * 32767));
      this.sum = 0;
      this.count -= this.step; // for 44,100: the rest counts for the next one
      if (this.count < 0) this.count = 0;
      if (this.piece.length === 320) {
        const bytes = Int16Array.from(this.piece).buffer;
        this.port.postMessage(bytes, [bytes]);
        this.piece = [];
      }
    }
  }

  speak(out) {
    for (let i = 0; i < out.length; i += 1) {
      const now = this.queue[0];
      if (!now) return;
      const left = Math.floor(this.at);
      const right = now[left + 1] ?? this.queue[1]?.[0] ?? now[left];
      out[i] = (now[left] + (right - now[left]) * (this.at - left)) / 32768;
      this.at += 1 / this.step;
      if (this.at >= now.length) {
        this.at -= now.length;
        this.queue.shift();
      }
    }
  }

  process([microphone], [loudspeaker]) {
    if (microphone[0]) this.listen(microphone[0]);
    this.speak(loudspeaker[0]);
    return true;
  }
}

registerProcessor("line", Line);
