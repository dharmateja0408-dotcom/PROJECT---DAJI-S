import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  Bot,
  LoaderCircle,
  MessageSquare,
  Plus,
  Send,
  Sparkles,
  UserRound,
} from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import {
  createAssistantConversation,
  listAssistantConversations,
  listAssistantMessages,
  sendAssistantMessage,
  type AssistantConversation,
  type AssistantMessage,
  type AssistantSource,
} from "../lib/assistant";
import "./Assistant.css";

const sourceLabels: Record<AssistantSource, string> = {
  sales: "Sales",
  inventory: "Inventory",
  customer: "Customer feedback",
  sentiment: "Sentiment",
  availability: "Availability",
  predictive: "Forecasts",
  market: "Market data",
  decisions: "Validated decisions",
};

const suggestions = [
  "Summarise my business performance.",
  "What should I pay attention to right now?",
  "Explain my latest sales and inventory position.",
  "What does the competitor pricing data show?",
];

function errorMessage(error: unknown): string {
  if (typeof error === "object" && error !== null && "response" in error) {
    const response = (error as { response?: { data?: { detail?: string } } }).response;
    if (response?.data?.detail) return response.data.detail;
  }
  return "The assistant could not complete that request. Please check the backend and local Ollama service.";
}

function responseStatus(error: unknown): number | null {
  if (typeof error !== "object" || error === null || !("response" in error)) {
    return null;
  }
  return (error as { response?: { status?: number } }).response?.status ?? null;
}

function timeLabel(value: string): string {
  return new Date(value).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function Assistant() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;
  const [conversations, setConversations] = useState<AssistantConversation[]>([]);
  const [activeConversation, setActiveConversation] = useState<string | null>(null);
  const [messages, setMessages] = useState<AssistantMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, isSending]);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      if (!businessId) {
        setConversations([]);
        setActiveConversation(null);
        setMessages([]);
        setIsLoading(false);
        return;
      }
      setIsLoading(true);
      setError(null);
      setActiveConversation(null);
      setMessages([]);
      try {
        const rows = await listAssistantConversations(businessId);
        if (cancelled) return;
        setConversations(rows);
        if (rows.length > 0) {
          setActiveConversation(rows[0].id);
          const history = await listAssistantMessages(businessId, rows[0].id);
          if (!cancelled) setMessages(history);
        }
      } catch (loadError) {
        if (!cancelled) setError(errorMessage(loadError));
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }
    void load();
    return () => { cancelled = true; };
  }, [businessId]);

  async function openConversation(id: string) {
    if (!businessId || isSending) return;
    setActiveConversation(id);
    setMessages([]);
    setError(null);
    try {
      const history = await listAssistantMessages(businessId, id);
      setMessages(history);
    } catch (loadError) {
      setError(errorMessage(loadError));
    }
  }

  async function startConversation() {
    if (!businessId || isSending) return;
    setError(null);
    try {
      const conversation = await createAssistantConversation(businessId);
      setConversations((previous) => [conversation, ...previous]);
      setActiveConversation(conversation.id);
      setMessages([]);
      inputRef.current?.focus();
    } catch (createError) {
      setError(errorMessage(createError));
    }
  }

  async function submitMessage(event?: FormEvent) {
    event?.preventDefault();
    const content = draft.trim();
    if (!businessId || !content || isSending) return;

    setError(null);
    setDraft("");
    setIsSending(true);
    let conversationId = activeConversation;
    let optimisticMessageId: string | null = null;
    try {
      if (!conversationId) {
        const conversation = await createAssistantConversation(businessId);
        conversationId = conversation.id;
        setActiveConversation(conversation.id);
        setConversations((previous) => [conversation, ...previous]);
      }
      const userMessage: AssistantMessage = {
        id: `local-${Date.now()}`,
        role: "user",
        content,
        created_at: new Date().toISOString(),
        sources: [],
        model: null,
        context_generated_at: null,
        data_quality_status: null,
      };
      optimisticMessageId = userMessage.id;
      setMessages((previous) => [...previous, userMessage]);
      const answer = await sendAssistantMessage(businessId, conversationId, content);
      setMessages((previous) => [...previous, answer]);
      const rows = await listAssistantConversations(businessId);
      setConversations(rows);
    } catch (sendError) {
      // A 429 is rejected before the API persists the question. Remove the
      // optimistic row and restore the draft so the user can retry later.
      if (responseStatus(sendError) === 429 && optimisticMessageId) {
        setMessages((previous) =>
          previous.filter((message) => message.id !== optimisticMessageId),
        );
        setDraft(content);
      }
      setError(errorMessage(sendError));
    } finally {
      setIsSending(false);
      inputRef.current?.focus();
    }
  }

  return (
    <section className="assistant-page">
      <aside className="assistant-history panel">
        <div className="assistant-history-head">
          <div>
            <span className="eyebrow">YOUR WORKSPACE</span>
            <h2>Conversations</h2>
          </div>
          <button className="assistant-new-button" onClick={() => void startConversation()} title="New conversation" aria-label="New conversation">
            <Plus size={18} />
          </button>
        </div>
        <div className="assistant-conversation-list">
          {conversations.map((conversation) => (
            <button
              className={`assistant-conversation-item ${activeConversation === conversation.id ? "active" : ""}`}
              key={conversation.id}
              onClick={() => void openConversation(conversation.id)}
            >
              <MessageSquare size={16} />
              <span>{conversation.title}</span>
            </button>
          ))}
          {!isLoading && conversations.length === 0 && (
            <p className="assistant-empty-history">Your conversations will appear here.</p>
          )}
        </div>
        <div className="assistant-local-note">
          <span className="assistant-local-dot" />
          <div><strong>Local AI</strong><small>Powered by your Ollama model</small></div>
        </div>
      </aside>

      <div className="assistant-chat panel">
        <header className="assistant-chat-header">
          <div className="assistant-avatar"><Bot size={21} /></div>
          <div>
            <h1>DAJIS AI Assistant</h1>
            <p>{activeBusiness?.name ?? "Select a business"} · Business intelligence</p>
          </div>
          <span className="assistant-model-pill"><span /> qwen3.5:4b</span>
        </header>

        <div className="assistant-messages">
          {!businessId ? (
            <div className="assistant-welcome"><Bot size={34} /><h2>Select a business to get started</h2><p>Choose an active business from your workspace to ask questions about its DAJIS data.</p></div>
          ) : isLoading ? (
            <div className="assistant-loading"><LoaderCircle className="assistant-spin" size={22} /> Loading your conversations…</div>
          ) : messages.length === 0 ? (
            <div className="assistant-welcome">
              <div className="assistant-welcome-icon"><Sparkles size={25} /></div>
              <span className="eyebrow">BUSINESS INTELLIGENCE, IN ONE PLACE</span>
              <h2>What would you like to know?</h2>
              <p>Ask about sales, inventory, customers, sentiment, forecasts, competitor data, or validated recommendations.</p>
              <div className="assistant-suggestions">
                {suggestions.map((suggestion) => (
                  <button key={suggestion} onClick={() => setDraft(suggestion)}>{suggestion}</button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((message) => (
              <article className={`assistant-message ${message.role}`} key={message.id}>
                <div className="assistant-message-avatar">{message.role === "assistant" ? <Bot size={17} /> : <UserRound size={17} />}</div>
                <div className="assistant-message-body">
                  <div className="assistant-message-meta"><strong>{message.role === "assistant" ? "DAJIS" : "You"}</strong><time>{timeLabel(message.created_at)}</time></div>
                  <p>{message.content}</p>
                  {message.role === "assistant" && message.sources.length > 0 && (
                    <div className="assistant-source-row"><span>Sources</span>{message.sources.map((source) => <span className="assistant-source-chip" key={source}>{sourceLabels[source]}</span>)}</div>
                  )}
                  {message.role === "assistant" && message.data_quality_status && message.data_quality_status !== "complete" && (
                    <div className="assistant-quality-note">Data quality: {message.data_quality_status}. Review the source limitations before acting.</div>
                  )}
                </div>
              </article>
            ))
          )}
          {isSending && <div className="assistant-thinking"><span /><span /><span /> DAJIS is analysing your business data…</div>}
          <div ref={endRef} />
        </div>

        {error && <div className="assistant-error" role="alert">{error}</div>}
        <form className="assistant-composer" onSubmit={(event) => void submitMessage(event)}>
          <textarea
            ref={inputRef}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                void submitMessage();
              }
            }}
            placeholder="Ask DAJIS about your business…"
            rows={1}
            maxLength={4000}
            disabled={!businessId || isSending}
          />
          <button type="submit" disabled={!businessId || !draft.trim() || isSending} aria-label="Send message">
            {isSending ? <LoaderCircle className="assistant-spin" size={18} /> : <Send size={18} />}
          </button>
        </form>
        <p className="assistant-disclaimer">Answers are generated locally from approved DAJIS analytics. Verify important decisions against your source records.</p>
      </div>
    </section>
  );
}
