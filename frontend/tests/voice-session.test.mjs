import test from "node:test";
import assert from "node:assert/strict";
import { VoiceTurn, speechChunks } from "../src/lib/voiceTurn.ts";
import { BrowserVoiceSession } from "../src/lib/browserVoiceSession.ts";

test("VAD submits after a pause and interrupts only sustained speech", () => {
  const turn = new VoiceTurn();
  turn.setPhase("listening");
  turn.audioLevel(0.04, 100);
  turn.transcript("How are sales?", 120, true);
  assert.equal(turn.finishAfterPause(900), null);
  assert.equal(turn.finishAfterPause(1000), "How are sales?");
  turn.setPhase("speaking");
  assert.equal(turn.audioLevel(0.05, 1100), false);
  assert.equal(turn.audioLevel(0.01, 1200), false);
  assert.equal(turn.audioLevel(0.05, 1300), false);
  assert.equal(turn.audioLevel(0.05, 1610), true);
  turn.transcript("And yesterday?", 1650, true);
  assert.equal(turn.finishAfterPause(2500), "And yesterday?");
  turn.setPhase("muted");
  turn.transcript("ignored", 2600);
  assert.equal(turn.finishAfterPause(4000), null);
});

test("speech chunks preserve partial sentences and decimals", () => {
  assert.deepEqual(speechChunks("Sales ₹12."), { chunks: [], rest: "Sales ₹12." });
  assert.deepEqual(speechChunks("Sales ₹12.50. Next"), { chunks: ["Sales ₹12.50."], rest: "Next" });
  assert.deepEqual(speechChunks("Next", true), { chunks: ["Next"], rest: "" });
});

function browser({ denied = false } = {}) {
  let rec, frame, now = 100, stopped = false, closed = false, level = 0, starts = 0;
  const spoken = [];
  const track = { enabled: true, onended: null, stop() { stopped = true; } };
  const stream = { getTracks: () => [track], getAudioTracks: () => [track] };
  class Recognition {
    constructor() { rec = this; }
    start() { starts++; }
    abort() { this.onend?.(); }
  }
  class AudioContext {
    async resume() {}
    async close() { closed = true; }
    createAnalyser() { return { fftSize: 1024, getFloatTimeDomainData: a => a.fill(level) }; }
    createMediaStreamSource() { return { connect() {} }; }
  }
  const globals = {
    window: { SpeechRecognition: Recognition, AudioContext,
      speechSynthesis: { speak: u => spoken.push(u), cancel() {} } },
    navigator: { mediaDevices: { getUserMedia: async () => {
      if (denied) throw new DOMException("Denied", "NotAllowedError");
      return stream;
    } } },
    AudioContext,
    SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } },
    requestAnimationFrame: cb => { frame = cb; return 1; },
    cancelAnimationFrame: () => {},
    performance: { now: () => now },
  };
  const old = {};
  for (const [key, value] of Object.entries(globals)) {
    old[key] = Object.getOwnPropertyDescriptor(globalThis, key);
    Object.defineProperty(globalThis, key, { value, configurable: true, writable: true });
  }
  return { get rec() { return rec; }, spoken, track, setLevel(v) { level = v; },
    get starts() { return starts; },
    tick(t) { now = t; frame?.(); },
    get stopped() { return stopped; }, get closed() { return closed; },
    restore() { for (const key of Object.keys(globals)) {
      if (old[key]) Object.defineProperty(globalThis, key, old[key]); else delete globalThis[key];
    } },
  };
}

test("continuous session streams speech, interrupts and releases capture", async () => {
  const env = browser();
  const views = [];
  let signal;
  const session = new BrowserVoiceSession(v => views.push(v), async function* (_q, s) {
    signal = s;
    yield { type: "delta", text: "First sentence. " };
    yield { type: "complete", text: "First sentence. " };
  });
  try {
    await session.start("en-IN");
    assert.equal(env.rec.continuous, true);
    env.rec.onresult({ resultIndex: 0, results: [{ 0: { transcript: "Sales?" }, isFinal: false }] });
    assert.equal(views.at(-1).transcript, "Sales?");
    env.tick(1700);
    assert.equal(env.spoken.length, 0);
    env.tick(1800);
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(env.spoken[0].text, "First sentence.");
    assert.ok(views.some(v => v.phase === "speaking"));
    session.interrupt();
    assert.equal(signal.aborted, true);
    assert.equal(views.at(-1).phase, "interrupted");
    session.mute(true);
    assert.equal(env.track.enabled, false);
    session.mute(false);
    assert.equal(env.track.enabled, true);
    session.stop();
    assert.equal(env.stopped, true);
    assert.equal(env.closed, true);
    assert.equal(views.at(-1).phase, "idle");
  } finally { session.stop(); env.restore(); }
});

test("permission denial reports error and leaves text fallback available", async () => {
  const env = browser({ denied: true });
  const views = [];
  const session = new BrowserVoiceSession(v => views.push(v), async function* () {});
  try {
    await session.start("en-IN");
    assert.equal(views.at(-1).phase, "error");
    assert.match(views.at(-1).notice, /permission was denied/);
    assert.equal(views.at(-1).microphone, false);
  } finally { session.stop(); env.restore(); }
});


test("sustained microphone speech automatically cancels an active response", async () => {
  const env = browser(), views = [];
  let signal;
  const session = new BrowserVoiceSession(v => views.push(v), async function* (_, s) {
    signal = s;
    yield { type: "delta", text: "Speaking now. " };
    yield { type: "complete", text: "Speaking now. " };
  });
  try {
    await session.start("en-IN");
    env.rec.onresult({ resultIndex: 0, results: [{ 0: { transcript: "Sales?" }, isFinal: true }] });
    env.tick(1000);
    await new Promise(resolve => setImmediate(resolve));
    env.setLevel(0.06);
    env.tick(1100);
    env.tick(1450);
    assert.equal(signal.aborted, true);
    assert.equal(views.at(-1).phase, "interrupted");
  } finally { session.stop(); env.restore(); }
});

test("recognition reconnects after network failure and response failures return to listening", async () => {
  const env = browser(), views = [];
  const session = new BrowserVoiceSession(v => views.push(v), async function* () {
    yield* [];
    throw new Error("Model unavailable");
  });
  try {
    await session.start("en-IN");
    env.rec.onerror({ error: "network" });
    assert.equal(views.at(-1).phase, "reconnecting");
    env.rec.onend();
    await new Promise(resolve => setTimeout(resolve, 650));
    assert.equal(views.at(-1).phase, "listening");
    assert.equal(env.starts, 2);
    env.rec.onresult({ resultIndex: 0, results: [{ 0: { transcript: "Retry?" }, isFinal: true }] });
    env.tick(1000);
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(views.at(-1).phase, "listening");
    assert.match(views.at(-1).notice, /Model unavailable/);
  } finally { session.stop(); env.restore(); }
});


test("incomplete or inconsistent streamed answers are never spoken", async () => {
  for (const complete of [undefined, "Different answer"]) {
    const env = browser(), views = [];
    const session = new BrowserVoiceSession(v => views.push(v), async function* () {
      yield { type: "delta", text: "Unverified sentence. " };
      if (complete) yield { type: "complete", text: complete };
    });
    try {
      await session.start("en-IN");
      env.rec.onresult({ resultIndex: 0, results: [{ 0: { transcript: "Sales?" }, isFinal: true }] });
      env.tick(1000);
      await new Promise(resolve => setImmediate(resolve));
      assert.equal(env.spoken.length, 0);
      assert.equal(views.at(-1).response, "");
      assert.equal(views.at(-1).phase, "listening");
    } finally { session.stop(); env.restore(); }
  }
});

test("NDJSON handles split UTF-8 and rejects truncated and duplicate completions", async () => {
  const { readVoiceEvents } = await import("../src/lib/voiceStream.ts");
  const encode = new TextEncoder();
  function body(text) {
    const bytes = encode.encode(text);
    return new ReadableStream({ start(c) {
      for (const byte of bytes) c.enqueue(Uint8Array.of(byte));
      c.close();
    } });
  }
  async function collect(stream) { const events = []; for await (const e of readVoiceEvents(stream)) events.push(e); return events; }
  assert.deepEqual(await collect(body('{"type":"delta","text":"నమస్తే"}\n{"type":"complete","text":"నమస్తే"}\n')),
    [{ type: "delta", text: "నమస్తే" }, { type: "complete", text: "నమస్తే" }]);
  await assert.rejects(collect(body('{"type":"delta","text":"partial"}\n')), /ended early/);
  await assert.rejects(collect(body('{"type":"complete","text":"a"}\n{"type":"complete","text":"a"}\n')), /Invalid/);
});
