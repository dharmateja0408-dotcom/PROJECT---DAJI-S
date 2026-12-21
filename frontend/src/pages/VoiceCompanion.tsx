import { useCallback, useEffect, useRef, useState } from "react";
import { Mic, MicOff, Send, Volume2, VolumeX } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { getVoiceSessions, sendVoiceQuery } from "../lib/dajisV2";
import "./DajisV2.css";

const LANGS = [
  { code: "en" as const, locale: "en-IN", label: "English" },
  { code: "te" as const, locale: "te-IN", label: "Telugu (తెలుగు)" },
  { code: "hi" as const, locale: "hi-IN", label: "Hindi (हिन्दी)" },
  { code: "auto" as const, locale: "en-IN", label: "Auto Detect" },
];

export default function VoiceCompanion() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;

  const [language, setLanguage] = useState<"en" | "te" | "hi" | "auto">("en");
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [reply, setReply] = useState<any>(null);
  const [history, setHistory] = useState<any[]>([]);
  const [statusMsg, setStatusMsg] = useState("Press the microphone to speak or type your question below.");
  const recognitionRef = useRef<any>(null);

  const loadHistory = useCallback(async () => {
    if (!businessId) return;
    try {
      const list = await getVoiceSessions(businessId);
      setHistory(list);
    } catch {
      /* ignore empty history */
    }
  }, [businessId]);

  useEffect(() => {
    loadHistory();
    return () => {
      window.speechSynthesis?.cancel();
      recognitionRef.current?.stop?.();
    };
  }, [loadHistory]);

  function speakText(text: string, locale: string) {
    if (!("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = locale;
    utter.onstart = () => setSpeaking(true);
    utter.onend = () => setSpeaking(false);
    utter.onerror = () => setSpeaking(false);
    window.speechSynthesis.speak(utter);
  }

  async function submitTranscript(text: string) {
    if (!businessId || !text.trim()) return;
    setStatusMsg("Analyzing business data with DAJIS Advisor 2.0...");
    try {
      const res = await sendVoiceQuery(businessId, {
        transcript_text: text,
        language_code: language,
      });
      setReply(res);
      setStatusMsg(`Answered in ${res.detected_language.toUpperCase()} (${res.confidence_label} confidence).`);
      speakText(res.response_text, res.speech_locale);
      await loadHistory();
    } catch (err: any) {
      setStatusMsg(err?.response?.data?.detail || "Could not process voice query.");
    }
  }

  function toggleListen() {
    if (listening) {
      recognitionRef.current?.stop();
      setListening(false);
      return;
    }
    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      setStatusMsg("Browser speech recognition is unavailable here. Use the text fallback box below.");
      return;
    }
    const rec = new SpeechRec();
    rec.lang = LANGS.find((l) => l.code === language)?.locale || "en-IN";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.onstart = () => {
      setListening(true);
      setStatusMsg("Listening... speak your retail business question.");
    };
    rec.onresult = (event: any) => {
      const spoken = event.results?.[0]?.[0]?.transcript || "";
      setTranscript(spoken);
      setListening(false);
      if (spoken) submitTranscript(spoken);
    };
    rec.onerror = (event: any) => {
      setListening(false);
      setStatusMsg(`Microphone / STT notice: ${event.error}. Use text fallback anytime.`);
    };
    rec.onend = () => setListening(false);
    recognitionRef.current = rec;
    rec.start();
  }

  return (
    <div className="v2-page">
      <div className="v2-header">
        <div>
          <div className="v2-eyebrow">UPGRADE 8 · MULTILINGUAL VOICE</div>
          <h1>Push-to-Talk AI Voice Companion</h1>
          <p>
            Zero-cost browser speech recognition and synthesis supporting English, Telugu (తెలుగు), and Hindi (हिन्दी),
            with full text fallback and persisted voice history. Answers are strictly backed by verified analytics.
          </p>
        </div>
        <div className="v2-actions">
          <select className="v2-select" value={language} onChange={(e) => setLanguage(e.target.value as any)}>
            {LANGS.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
          </select>
          {speaking && (
            <button className="v2-btn v2-btn-danger" onClick={() => { window.speechSynthesis.cancel(); setSpeaking(false); }}>
              <VolumeX size={14} /> Stop Speech
            </button>
          )}
        </div>
      </div>

      <div className="v2-card" style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 18, padding: 32 }}>
        <button className={`v2-voice-orb ${listening ? "listening" : ""}`} onClick={toggleListen} aria-label="Push to talk">
          {listening ? <MicOff size={38} /> : <Mic size={38} />}
        </button>
        <div style={{ fontSize: 13, color: "#cbd5e1", textAlign: "center" }}>{statusMsg}</div>
        <form
          onSubmit={(e) => { e.preventDefault(); submitTranscript(transcript); }}
          style={{ display: "flex", gap: 10, width: "100%", maxWidth: 680 }}
        >
          <input
            className="v2-input"
            style={{ flex: 1 }}
            value={transcript}
            onChange={(e) => setTranscript(e.target.value)}
            placeholder="Text fallback — e.g. 'How are my sales?' or 'నా అమ్మకాలు ఎలా ఉన్నాయి?' or 'मेरी बिक्री कैसी है?'"
          />
          <button className="v2-btn v2-btn-primary" type="submit"><Send size={14} /> Ask</button>
        </form>
      </div>

      {reply && (
        <div className="v2-card">
          <div className="v2-row-between">
            <h3 className="v2-card-title">Spoken Response ({reply.detected_language.toUpperCase()})</h3>
            <button className="v2-btn" onClick={() => speakText(reply.response_text, reply.speech_locale)}>
              <Volume2 size={14} /> Replay Audio
            </button>
          </div>
          <p style={{ fontSize: 13, lineHeight: 1.6, color: "#e5eaf3" }}>{reply.response_text}</p>
        </div>
      )}

      <div className="v2-card">
        <h3 className="v2-card-title">Voice Session History ({history.length})</h3>
        {history.length === 0 ? (
          <div className="v2-empty">No voice interactions recorded yet.</div>
        ) : (
          <div className="v2-list">
            {history.map((h) => (
              <div key={h.id} className="v2-list-item">
                <div className="v2-row-between">
                  <strong style={{ fontSize: 12.5 }}>{h.transcript_text}</strong>
                  <span className="v2-badge info">{h.detected_language} · {h.stt_provider}</span>
                </div>
                <p style={{ fontSize: 11.5, color: "#9aa4b6", margin: "6px 0 0" }}>{h.response_text}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
