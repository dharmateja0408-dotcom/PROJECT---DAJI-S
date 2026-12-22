import { useCallback, useEffect, useRef, useState } from "react";
import { Mic, MicOff, Send, Square, Volume2 } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { createAssistantConversation, listAssistantMessages, streamAssistantMessage } from "../lib/assistant";
import { BrowserVoiceSession, type VoiceView } from "../lib/browserVoiceSession";
import { getVoiceSessions } from "../lib/dajisV2";
import "./DajisV2.css";

const LANGS = [
  { locale: "auto", label: "Browser language" },
  { locale: "en-IN", label: "English" },
  { locale: "te-IN", label: "Telugu (తెలుగు)" },
  { locale: "hi-IN", label: "Hindi (हिन्दी)" },
];
const initial: VoiceView = {
  phase: "idle", transcript: "", response: "", notice: "", microphone: false, speaker: false,
};

export default function VoiceCompanion() {
  const { activeBusiness } = useAuth();
  return <VoiceWorkspace key={activeBusiness?.id ?? "none"} businessId={activeBusiness?.id} />;
}

function VoiceWorkspace({ businessId }: { businessId?: string }) {
  const [language, setLanguage] = useState("auto");
  const [view, setView] = useState<VoiceView>(initial);
  const [text, setText] = useState("");
  const [turns, setTurns] = useState<{ question: string; answer: string }[]>([]);
  const [legacy, setLegacy] = useState<any[]>([]);
  const [notice, setNotice] = useState("");
  const [starting, setStarting] = useState(false);
  const [textBusy, setTextBusy] = useState(false);
  const session = useRef<BrowserVoiceSession | null>(null);
  const conversation = useRef<string | null>(null);
  const textAbort = useRef<AbortController | null>(null);
  const lifecycle = useRef(0);
  const speechLocale = useRef("en-IN");

  async function* answer(question: string, signal: AbortSignal) {
    if (!businessId || !conversation.current) throw new Error("Start a conversation first.");
    for await (const event of streamAssistantMessage(businessId, conversation.current, question, signal, speechLocale.current)) {
      if (event.type === "complete" && event.text && !signal.aborted) {
        const completed = event.text;
        setTurns(previous => [...previous, { question, answer: completed }]);
      }
      yield event;
    }
  }

  const stopVoice = useCallback(() => {
    ++lifecycle.current;
    textAbort.current?.abort();
    session.current?.stop();
    session.current = null;
  }, []);

  useEffect(() => {
    const life = ++lifecycle.current;
    conversation.current = null;
    if (businessId) {
      session.current = new BrowserVoiceSession(setView, answer);
      void getVoiceSessions(businessId).then(list => {
        if (lifecycle.current === life) setLegacy(list);
      }).catch(() => {});
    }
    return stopVoice;
    // Each business owns a separate session and conversation.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [businessId, stopVoice]);

  async function ensureConversation() {
    if (!businessId) throw new Error("Select a business first.");
    if (!conversation.current) {
      const created = await createAssistantConversation(businessId);
      conversation.current = created.id;
    }
  }

  async function start() {
    const life = lifecycle.current;
    setStarting(true);
    setNotice("");
    try {
      await ensureConversation();
      if (life !== lifecycle.current) return;
      const browser = navigator.language;
      const locale = language === "auto"
        ? (/^te\b/i.test(browser) ? "te-IN" : /^hi\b/i.test(browser) ? "hi-IN" : browser || "en-IN")
        : language;
      speechLocale.current = ["te-IN", "hi-IN"].includes(locale) ? locale : "en-IN";
      await session.current?.start(speechLocale.current);
    } catch (error) {
      if (life === lifecycle.current) setNotice(error instanceof Error ? error.message : "Could not connect.");
    } finally {
      if (life === lifecycle.current) setStarting(false);
    }
  }

  function end() {
    ++lifecycle.current;
    session.current?.stop();
    textAbort.current?.abort();
    conversation.current = null;
    setStarting(false);
    setTextBusy(false);
    setNotice("Conversation ended. Microphone capture stopped.");
  }

  async function submitText() {
    const question = text.trim();
    if (!question || textBusy || starting) return;
    session.current?.stop();
    const controller = new AbortController();
    textAbort.current = controller;
    setTextBusy(true);
    setNotice("");
    const life = lifecycle.current;
    try {
      await ensureConversation();
      if (controller.signal.aborted || life !== lifecycle.current) return;
      speechLocale.current = language === "auto" ? "en-IN" : language;
      setText("");
      setView({ ...initial, phase: "processing", transcript: question });
      let complete = false;
      for await (const event of answer(question, controller.signal)) {
        if (event.type === "error") throw new Error(event.message || "Response failed.");
        if (event.type === "delta") setView(v => ({ ...v, response: v.response + (event.text || "") }));
        if (event.type === "complete") complete = true;
      }
      if (!complete) throw new Error("Response ended early.");
      setView(initial);
    } catch (error) {
      if (!controller.signal.aborted && life === lifecycle.current) {
        setView(initial);
        setNotice(error instanceof Error ? error.message : "Text response failed.");
      }
    } finally {
      if (life === lifecycle.current) setTextBusy(false);
    }
  }

  const active = !["idle", "error"].includes(view.phase);
  useEffect(() => {
    if (!active || !businessId) return;
    const timer = window.setInterval(() => {
      const id = conversation.current;
      if (!id) return;
      void listAssistantMessages(businessId, id).catch(() => {
        if (conversation.current !== id) return;
        session.current?.stop();
        setNotice("Voice authorization or connectivity was lost. Retry to reconnect.");
      });
    }, 30_000);
    return () => window.clearInterval(timer);
  }, [active, businessId]);

  return (
    <div className="v2-page">
      <div className="v2-header">
        <div>
          <div className="v2-eyebrow">DAJIS ASSISTANT</div>
          <h1>Conversational Voice Companion</h1>
          <p>Start once and speak naturally. Browser speech recognition may use your browser vendor’s online service. Text mode remains available.</p>
        </div>
        <select className="v2-select" aria-label="Speech language" value={language}
          disabled={active || starting} onChange={e => setLanguage(e.target.value)}>
          {LANGS.map(l => <option key={l.locale} value={l.locale}>{l.label}</option>)}
        </select>
      </div>
      <section className="v2-card">
        <div className="v2-row-between">
          <strong role="status" aria-live="polite">{starting ? "Connecting" : view.phase[0].toUpperCase() + view.phase.slice(1)}</strong>
          <span>Microphone {view.microphone ? "on" : "off"} · Speaker {view.speaker ? "on" : "off"}</span>
        </div>
        {(notice || view.notice) && <p role="status">{notice || view.notice}</p>}
        <div className="v2-actions">
          {!active && <button className="v2-btn v2-btn-primary" disabled={!businessId || starting || textBusy} onClick={start}><Mic size={16} /> {view.phase === "error" ? "Retry voice" : "Start conversation"}</button>}
          {active && <>
            <button className="v2-btn" onClick={() => session.current?.mute(view.phase !== "muted")}>
              {view.phase === "muted" ? <Mic size={16} /> : <MicOff size={16} />} {view.phase === "muted" ? "Unmute" : "Mute"}
            </button>
            <button className="v2-btn" disabled={!["speaking", "processing"].includes(view.phase)}
              onClick={() => session.current?.interrupt()}><Volume2 size={16} /> Interrupt</button>
            <button className="v2-btn v2-btn-danger" onClick={end}><Square size={16} /> End conversation</button>
          </>}
        </div>
        <p><strong>Live transcription</strong></p>
        <p aria-live="polite">{view.transcript || "Waiting for speech or text."}</p>
        <p><strong>Assistant response</strong></p>
        <p>{view.response || "No response yet."}</p>
      </section>
      <section className="v2-card">
        <h2>Text conversation</h2>
        <form onSubmit={e => { e.preventDefault(); void submitText(); }} className="v2-actions">
          <input className="v2-input" style={{ flex: 1 }} value={text} maxLength={4000}
            onChange={e => setText(e.target.value)} placeholder="Type your question" aria-label="Text question" />
          <button className="v2-btn v2-btn-primary" disabled={textBusy || starting || !businessId}><Send size={16} /> Ask</button>
        </form>
      </section>
      <section className="v2-card">
        <h2>Conversation history</h2>
        {turns.map((t, i) => <div className="v2-list-item" key={i}><strong>{t.question}</strong><p>{t.answer}</p></div>)}
        {legacy.map(h => <div className="v2-list-item" key={h.id}><strong>{h.transcript_text}</strong><p>{h.response_text}</p></div>)}
        {!turns.length && !legacy.length && <p>No voice interactions recorded yet.</p>}
      </section>
    </div>
  );
}
