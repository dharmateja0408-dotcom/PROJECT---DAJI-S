import { speechChunks, VoiceTurn, type VoicePhase } from "./voiceTurn.ts";

type RecognitionResult = { isFinal: boolean; 0: { transcript: string } };
type RecognitionEvent = { resultIndex: number; results: ArrayLike<RecognitionResult> };
type Recognition = {
  continuous: boolean; interimResults: boolean; lang: string;
  onresult: ((event: RecognitionEvent) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void; abort: () => void;
};
type RecognitionConstructor = new () => Recognition;

export type VoiceView = {
  phase: VoicePhase; transcript: string; response: string; notice: string;
  microphone: boolean; speaker: boolean;
};
type StreamAnswer = (text: string, signal: AbortSignal) => AsyncIterable<{ type: string; text?: string; message?: string }>;

export class BrowserVoiceSession {
  private turn = new VoiceTurn();
  private active = false;
  private generation = 0;
  private lifecycle = 0;
  private stream?: MediaStream;
  private context?: AudioContext;
  private recognition?: Recognition;
  private abort?: AbortController;
  private frame = 0;
  private restart?: ReturnType<typeof setTimeout>;
  private failures = 0;
  private speaking = false;
  private queue: string[] = [];
  private streamDone = false;
  private view: VoiceView = {
    phase: "idle", transcript: "", response: "", notice: "",
    microphone: false, speaker: false,
  };

  private update: (view: VoiceView) => void;
  private answer: StreamAnswer;

  constructor(update: (view: VoiceView) => void, answer: StreamAnswer) {
    this.update = update;
    this.answer = answer;
  }

  private publish(patch: Partial<VoiceView>) {
    this.view = { ...this.view, ...patch };
    this.update({ ...this.view });
  }

  private phase(phase: VoicePhase, notice = "") {
    this.turn.setPhase(phase);
    this.publish({ phase, notice });
  }

  async start(language: string) {
    if (this.active) return;
    const speechWindow = window as unknown as {
      SpeechRecognition?: RecognitionConstructor; webkitSpeechRecognition?: RecognitionConstructor;
    };
    const Recognition = speechWindow.SpeechRecognition ?? speechWindow.webkitSpeechRecognition;
    if (!Recognition || !navigator.mediaDevices?.getUserMedia || !window.speechSynthesis || !window.AudioContext) {
      this.phase("error", "Continuous speech is unavailable in this browser. Use text mode.");
      return;
    }
    this.active = true;
    this.language = language;
    const life = ++this.lifecycle;
    this.phase("connecting", "Requesting microphone permission.");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      if (!this.active || life !== this.lifecycle) {
        stream.getTracks().forEach(track => track.stop());
        return;
      }
      this.stream = stream;
      for (const track of stream.getAudioTracks()) track.onended = () => this.fail("Microphone disconnected.");
      this.context = new AudioContext();
      await this.context.resume();
      if (!this.active || life !== this.lifecycle) return;
      const analyser = this.context.createAnalyser();
      analyser.fftSize = 1024;
      this.context.createMediaStreamSource(stream).connect(analyser);
      const samples = new Float32Array(analyser.fftSize);
      this.setupRecognition(Recognition, language);
      this.phase("listening");
      this.publish({ microphone: true, transcript: "", response: "" });
      this.recognition?.start();
      const tick = () => {
        if (!this.active || life !== this.lifecycle) return;
        analyser.getFloatTimeDomainData(samples);
        let sum = 0;
        for (const value of samples) sum += value * value;
        const now = performance.now();
        if (this.turn.audioLevel(Math.sqrt(sum / samples.length), now)) {
          this.cancelResponse();
          this.phase("interrupted", "Response interrupted. Listening for your next question.");
          this.publish({ transcript: "" });
        }
        const text = this.turn.finishAfterPause(now);
        if (text) void this.respond(text);
        this.frame = requestAnimationFrame(tick);
      };
      this.frame = requestAnimationFrame(tick);
    } catch (error) {
      if (life !== this.lifecycle) return;
      const denied = error instanceof DOMException && (error.name === "NotAllowedError" || error.name === "PermissionDeniedError");
      this.fail(denied ? "Microphone permission was denied. Allow access or use text mode."
        : "Microphone or speech recognition could not start. Retry or use text mode.");
    }
  }

  private setupRecognition(Recognition: RecognitionConstructor, language: string) {
    const rec = new Recognition();
    rec.continuous = true;
    rec.interimResults = true;
    rec.lang = language;
    rec.onresult = (event) => {
      if (!this.active || this.turn.phase === "muted") return;
      this.failures = 0;
      // Results are cumulative until recognition restarts. Track the last
      // submitted index so prior utterances never become a new turn.
      const from = this.resultFloor;
      let text = "";
      let final = true;
      for (let i = from; i < event.results.length; i++) {
        text += event.results[i][0].transcript + " ";
        final &&= event.results[i].isFinal;
      }
      if (this.turn.phase === "listening" || this.turn.phase === "interrupted") {
        this.turn.transcript(text, performance.now(), final);
        this.publish({ transcript: text.trim() });
      } else if (this.turn.phase === "speaking" || this.turn.phase === "processing") {
        for (let i = from; i < event.results.length && event.results[i].isFinal; i++) this.resultFloor = i + 1;
      }
    };
    rec.onerror = (event) => {
      if (!this.active || this.turn.phase === "muted") return;
      if (["not-allowed", "service-not-allowed", "audio-capture"].includes(event.error)) {
        this.fail("Speech recognition or microphone access was denied or unavailable.");
      } else if (event.error !== "no-speech" && event.error !== "aborted") {
        if (++this.failures > 3) this.fail("Speech recognition connection failed. Retry or use text mode.");
        else {
          this.cancelResponse();
          this.phase("reconnecting", "Reconnecting speech recognition.");
        }
      }
    };
    rec.onend = () => {
      this.resultFloor = 0;
      if (!this.active || this.turn.phase === "muted") return;
      this.restart = setTimeout(() => {
        if (!this.active || this.turn.phase === "muted") return;
        if (this.turn.phase === "reconnecting") this.phase("listening");
        try { rec.start(); } catch { this.fail("Speech recognition could not reconnect."); }
      }, Math.min(3000, 250 * (this.failures + 1)));
    };
    this.recognition = rec;
  }

  private resultFloor = 0;

  private async respond(text: string) {
    if (!this.active) return;
    // Restart recognition so the next turn cannot include the submitted interim result.
    this.resultFloor = Number.MAX_SAFE_INTEGER;
    try { this.recognition?.abort(); } catch { /* already stopped */ }
    const id = ++this.generation;
    this.abort = new AbortController();
    this.streamDone = false;
    this.queue = [];
    this.publish({ transcript: text, response: "", notice: "" });
    let preview = "";
    let completed: string | undefined;
    try {
      for await (const event of this.answer(text, this.abort.signal)) {
        if (!this.active || id !== this.generation) return;
        if (event.type === "error") throw new Error(event.message || "Voice response failed.");
        if (event.type === "delta" && event.text && completed === undefined) {
          preview += event.text;
          if (preview.length > 5000) throw new Error("Voice response exceeded the limit.");
          this.publish({ response: preview });
        } else if (event.type === "complete" && completed === undefined && event.text?.trim()) {
          completed = event.text;
        } else {
          throw new Error("Voice response was invalid.");
        }
      }
      if (!this.active || id !== this.generation) return;
      if (!completed || completed.length > 5000 || (preview && completed !== preview)) {
        throw new Error("Voice response ended before validation.");
      }
      // Preview text is provisional. Speak only the validated, saved answer.
      this.publish({ response: completed });
      this.queue.push(...speechChunks(completed, true).chunks);
      this.streamDone = true;
      this.drain(id);
    } catch (error) {
      if (!this.active || id !== this.generation) return;
      this.cancelResponse();
      this.publish({ response: "" });
      this.phase("listening", error instanceof Error ? error.message : "Response failed. Ask again or use text mode.");
    }
  }

  private drain(id: number) {
    if (id !== this.generation || this.speaking) return;
    const next = this.queue.shift();
    if (!next) {
      if (this.streamDone) this.phase("listening");
      return;
    }
    this.speaking = true;
    this.phase("speaking");
    this.publish({ speaker: true });
    const utterance = new SpeechSynthesisUtterance(next);
    utterance.lang = this.language;
    utterance.onend = () => {
      if (id !== this.generation) return;
      this.speaking = false;
      this.publish({ speaker: false });
      this.drain(id);
    };
    utterance.onerror = () => {
      if (id !== this.generation) return;
      this.cancelResponse();
      this.phase("listening", "Speech playback failed. The response is available as text.");
    };
    window.speechSynthesis.speak(utterance);
  }

  private language = "en-IN";

  private cancelResponse() {
    ++this.generation;
    this.abort?.abort();
    this.abort = undefined;
    this.queue = [];
    this.streamDone = false;
    this.speaking = false;
    window.speechSynthesis?.cancel();
    this.publish({ speaker: false });
  }

  interrupt() {
    if (!this.active || !["speaking", "processing"].includes(this.turn.phase)) return;
    this.cancelResponse();
    this.phase("interrupted", "Response interrupted. Listening.");
  }

  mute(muted: boolean) {
    if (!this.active || !this.stream) return;
    if (muted) {
      this.cancelResponse();
      this.phase("muted", "Microphone muted.");
      clearTimeout(this.restart);
      try { this.recognition?.abort(); } catch { /* already stopped */ }
      this.stream.getAudioTracks().forEach(track => { track.enabled = false; });
      this.publish({ microphone: false });
    } else {
      this.stream.getAudioTracks().forEach(track => { track.enabled = true; });
      this.phase("listening");
      this.publish({ microphone: true });
      try { this.recognition?.start(); } catch { this.fail("Microphone could not resume."); }
    }
  }

  private fail(message: string) {
    this.stop();
    this.phase("error", message);
  }

  stop() {
    this.active = false;
    ++this.lifecycle;
    clearTimeout(this.restart);
    cancelAnimationFrame(this.frame);
    if (this.recognition) {
      this.recognition.onend = null;
      this.recognition.onerror = null;
      this.recognition.onresult = null;
      try { this.recognition.abort(); } catch { /* already stopped */ }
    }
    this.recognition = undefined;
    this.stream?.getTracks().forEach(track => { track.onended = null; track.stop(); });
    this.stream = undefined;
    void this.context?.close().catch(() => {});
    this.context = undefined;
    this.cancelResponse();
    this.phase("idle");
    this.publish({ microphone: false, speaker: false });
  }
}
