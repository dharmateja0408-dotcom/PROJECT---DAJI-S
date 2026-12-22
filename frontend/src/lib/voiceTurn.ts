export type VoicePhase = "idle" | "connecting" | "listening" | "processing" | "speaking" |
  "interrupted" | "muted" | "reconnecting" | "error";

export class VoiceTurn {
  phase: VoicePhase = "idle";
  private text = "";
  private final = false;
  private lastActivity = 0;
  private onset = 0;
  private noise = 0.006;

  setPhase(phase: VoicePhase) {
    this.phase = phase;
    this.onset = 0;
    if (phase === "idle" || phase === "muted" || phase === "error") {
      this.text = "";
      this.final = false;
    }
  }

  // Returns true only for sustained speech during an active response.
  audioLevel(level: number, now: number): boolean {
    if (!["listening", "interrupted", "processing", "speaking"].includes(this.phase)) return false;
    const threshold = Math.max(this.phase === "speaking" ? 0.035 : 0.018, this.noise * 3);
    if (level < threshold) {
      this.noise = Math.min(0.02, this.noise * 0.98 + level * 0.02);
      this.onset = 0;
      return false;
    }
    this.lastActivity = now;
    if (!this.onset) this.onset = now;
    if ((this.phase === "speaking" || this.phase === "processing") && now - this.onset >= 300) {
      this.text = "";
      this.setPhase("interrupted");
      return true;
    }
    return false;
  }

  transcript(text: string, now: number, final = false) {
    if (this.phase !== "listening" && this.phase !== "interrupted") return;
    if (text.trim()) {
      this.text = text.trim();
      this.final = final;
      this.lastActivity = now;
    }
  }

  finishAfterPause(now: number): string | null {
    if (!["listening", "interrupted"].includes(this.phase) || !this.text || now - this.lastActivity < (this.final ? 850 : 1600)) return null;
    const result = this.text;
    this.text = "";
    this.final = false;
    this.setPhase("processing");
    return result;
  }
}

// Split only at sentence boundaries or a word boundary for long responses.
export function speechChunks(input: string, flush = false): { chunks: string[]; rest: string } {
  const chunks: string[] = [];
  let rest = input;
  while (rest) {
    const sentence = /[.!?।]\s+/.exec(rest);
    let end = sentence ? sentence.index + sentence[0].length : 0;
    if (!end && rest.length > 220) end = rest.lastIndexOf(" ", 220) + 1;
    if (!end && flush) end = rest.length;
    if (!end) break;
    const chunk = rest.slice(0, end).trim();
    if (chunk) chunks.push(chunk);
    rest = rest.slice(end);
  }
  return { chunks, rest };
}
