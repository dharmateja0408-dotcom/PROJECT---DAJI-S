import { useCallback, useEffect, useState } from "react";
import { Network, Play, Sparkles } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import {
  getCollaborationRunDetail,
  getCollaborationRuns,
  getSpecialists,
  runCollaboration,
} from "../lib/dajisV2";
import "./DajisV2.css";

const SAMPLE_PROMPTS = [
  "Why is my profit decreasing?",
  "Why are my sales decreasing and what should I do?",
  "Which products need replenishment right now?",
  "What are my biggest customer churn risks and opportunities?",
];

export default function CollaborationHub() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;

  const [specialists, setSpecialists] = useState<any[]>([]);
  const [runs, setRuns] = useState<any[]>([]);
  const [activeRun, setActiveRun] = useState<any>(null);
  const [question, setQuestion] = useState("Why is my profit decreasing?");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const loadMeta = useCallback(async () => {
    if (!businessId) return;
    try {
      const [sp, r] = await Promise.all([
        getSpecialists(businessId),
        getCollaborationRuns(businessId),
      ]);
      setSpecialists(sp);
      setRuns(r);
      if (r.length && !activeRun) {
        const detail = await getCollaborationRunDetail(businessId, r[0].id);
        setActiveRun(detail);
      }
    } catch {
      setError("Failed to load multi-intelligence specialists.");
    }
  }, [businessId]);

  useEffect(() => {
    loadMeta();
  }, [loadMeta]);

  async function handleRun(e: React.FormEvent) {
    e.preventDefault();
    if (!businessId || !question.trim()) return;
    setBusy(true);
    setError("");
    try {
      const detail = await runCollaboration(businessId, question);
      setActiveRun(detail);
      const updated = await getCollaborationRuns(businessId);
      setRuns(updated);
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Collaboration execution failed.");
    } finally {
      setBusy(false);
    }
  }

  async function openHistoryRun(runId: string) {
    if (!businessId) return;
    const detail = await getCollaborationRunDetail(businessId, runId);
    setActiveRun(detail);
  }

  return (
    <div className="v2-page">
      <div className="v2-header">
        <div>
          <div className="v2-eyebrow">UPGRADE 9 · LIVE MULTI-INTELLIGENCE</div>
          <h1>Collaborative Intelligence Orchestrator</h1>
          <p>
            Coordinate 9 independent specialist modules against your real database records.
            Every task state, duration, finding, conflict, and evidence reference is persisted from actual backend execution.
          </p>
        </div>
      </div>

      {error && <div className="v2-banner error">{error}</div>}

      <form className="v2-card" onSubmit={handleRun}>
        <div className="v2-form" style={{ gridTemplateColumns: "1fr auto" }}>
          <input
            className="v2-input"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask a complex cross-module business question..."
          />
          <button className="v2-btn v2-btn-primary" type="submit" disabled={busy}>
            <Play size={14} /> {busy ? "Executing Specialists..." : "Run Collaboration"}
          </button>
        </div>
        <div className="v2-actions" style={{ marginTop: 10 }}>
          {SAMPLE_PROMPTS.map((p) => (
            <button key={p} type="button" className="v2-btn" style={{ fontSize: 11, padding: "5px 10px" }} onClick={() => setQuestion(p)}>
              {p}
            </button>
          ))}
        </div>
      </form>

      {activeRun ? (
        <>
          <div className="v2-card">
            <div className="v2-row-between">
              <div>
                <h3 className="v2-card-title"><Network size={15} style={{ verticalAlign: "middle" }} /> Execution Graph — {activeRun.intent.replace(/_/g, " ")}</h3>
                <p className="v2-card-sub" style={{ marginBottom: 8 }}>{activeRun.question}</p>
              </div>
              <span className={`v2-badge ${activeRun.status}`}>{activeRun.status} · {activeRun.confidence_label || "n/a"} confidence</span>
            </div>
            <div className="v2-dag">
              {activeRun.tasks.map((t: any) => (
                <div key={t.id} className={`v2-dag-node ${t.status}`}>
                  <div className="v2-row-between">
                    <strong style={{ fontSize: 12 }}>{t.specialist_name}</strong>
                    <span className={`v2-badge ${t.status}`}>{t.status}</span>
                  </div>
                  <div style={{ fontSize: 10.5, color: "#8a94a8" }}>
                    {t.outputs?.summary || t.error_message || "Awaiting execution"}
                  </div>
                  <div style={{ fontSize: 10, color: "#68748a" }}>
                    {t.duration_ms != null ? `${t.duration_ms} ms` : ""}
                    {t.depends_on?.length ? ` · deps: ${t.depends_on.join(", ")}` : " · root"}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {activeRun.conflicts?.length > 0 && (
            <div className="v2-banner warn" style={{ flexDirection: "column" }}>
              <strong>Conflicts Reconciled Between Specialists:</strong>
              {activeRun.conflicts.map((c: any, idx: number) => (
                <span key={idx}>• <strong>{c.modules.join(" vs ")}:</strong> {c.description}</span>
              ))}
            </div>
          )}

          {activeRun.structured_answer && (
            <div className="v2-card">
              <h3 className="v2-card-title"><Sparkles size={15} style={{ verticalAlign: "middle" }} /> Unified 8-Part Evidence-Backed Decision</h3>
              <div className="v2-grid-2" style={{ marginTop: 12 }}>
                <div className="v2-list-item"><strong style={{ fontSize: 11, color: "#f58a43" }}>1. WHAT HAPPENED</strong><p style={{ fontSize: 12, margin: "6px 0 0" }}>{activeRun.structured_answer["1_what_happened"]}</p></div>
                <div className="v2-list-item"><strong style={{ fontSize: 11, color: "#f58a43" }}>2. WHY</strong><p style={{ fontSize: 12, margin: "6px 0 0" }}>{activeRun.structured_answer["2_why_might_it_have_happened"]}</p></div>
                <div className="v2-list-item"><strong style={{ fontSize: 11, color: "#f58a43" }}>4. WHAT COULD HAPPEN NEXT</strong><p style={{ fontSize: 12, margin: "6px 0 0" }}>{activeRun.structured_answer["4_what_could_happen_next"]}</p></div>
                <div className="v2-list-item"><strong style={{ fontSize: 11, color: "#f58a43" }}>6. ESTIMATED IMPACT</strong><p style={{ fontSize: 12, margin: "6px 0 0" }}>{activeRun.structured_answer["6_estimated_business_impact"]}</p></div>
              </div>
              <div className="v2-list-item" style={{ marginTop: 12 }}>
                <strong style={{ fontSize: 11, color: "#f58a43" }}>5. RECOMMENDED ACTIONS</strong>
                <ul style={{ margin: "6px 0 0", paddingLeft: 18, fontSize: 12 }}>
                  {(activeRun.structured_answer["5_recommended_actions"] || []).map((a: string, i: number) => <li key={i}>{a}</li>)}
                </ul>
              </div>
              {activeRun.data_limitations?.length > 0 && (
                <div className="v2-list-item" style={{ marginTop: 12 }}>
                  <strong style={{ fontSize: 11, color: "#f5b36b" }}>8. DATA LIMITATIONS</strong>
                  <ul style={{ margin: "6px 0 0", paddingLeft: 18, fontSize: 11.5, color: "#c9d2e3" }}>
                    {activeRun.data_limitations.map((l: string, i: number) => <li key={i}>{l}</li>)}
                  </ul>
                </div>
              )}
            </div>
          )}

          <div className="v2-grid-2">
            <div className="v2-card">
              <h3 className="v2-card-title">Real Backend Event Log ({activeRun.events.length})</h3>
              <div className="v2-list" style={{ maxHeight: 280, overflowY: "auto" }}>
                {activeRun.events.map((ev: any) => (
                  <div key={ev.sequence_number} className="v2-list-item" style={{ padding: 10, fontSize: 11 }}>
                    <span className="v2-badge info">#{ev.sequence_number}</span>{" "}
                    <strong>{ev.event_type}</strong> {ev.specialist_key ? `· ${ev.specialist_key}` : ""}
                    {ev.payload?.duration_ms != null && <span style={{ color: "#7f8aa0" }}> ({ev.payload.duration_ms}ms)</span>}
                  </div>
                ))}
              </div>
            </div>

            <div className="v2-card">
              <h3 className="v2-card-title">Collaboration History ({runs.length})</h3>
              <div className="v2-list" style={{ maxHeight: 280, overflowY: "auto" }}>
                {runs.map((r) => (
                  <div key={r.id} className="v2-list-item" style={{ padding: 10, cursor: "pointer" }} onClick={() => openHistoryRun(r.id)}>
                    <div className="v2-row-between">
                      <strong style={{ fontSize: 12 }}>{r.question}</strong>
                      <span className={`v2-badge ${r.status}`}>{r.status}</span>
                    </div>
                    <div style={{ fontSize: 10, color: "#7f8aa0", marginTop: 4 }}>{new Date(r.created_at).toLocaleString()}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </>
      ) : (
        <div className="v2-card">
          <h3 className="v2-card-title">Available Specialist Modules ({specialists.length})</h3>
          <div className="v2-dag">
            {specialists.map((sp) => (
              <div key={sp.key} className="v2-dag-node">
                <strong style={{ fontSize: 12.5 }}>{sp.name}</strong>
                <span style={{ fontSize: 11, color: "#8a94a8" }}>{sp.responsibility}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
