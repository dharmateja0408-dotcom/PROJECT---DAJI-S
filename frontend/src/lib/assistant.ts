import { api, authenticatedStream } from "./api";
import { readVoiceEvents } from "./voiceStream";

export interface AssistantConversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export type AssistantRole = "user" | "assistant";
export type AssistantSource =
  | "sales"
  | "inventory"
  | "customer"
  | "sentiment"
  | "availability"
  | "predictive"
  | "market"
  | "decisions";

export interface AssistantMessage {
  id: string;
  role: AssistantRole;
  content: string;
  created_at: string;
  sources: AssistantSource[];
  model: string | null;
  context_generated_at: string | null;
  data_quality_status: string | null;
}

export async function listAssistantConversations(businessId: string) {
  const response = await api.get<AssistantConversation[]>(
    `/businesses/${businessId}/assistant/conversations`
  );
  return response.data;
}

export async function createAssistantConversation(businessId: string) {
  const response = await api.post<AssistantConversation>(
    `/businesses/${businessId}/assistant/conversations`,
    {}
  );
  return response.data;
}

export async function listAssistantMessages(
  businessId: string,
  conversationId: string
) {
  const response = await api.get<AssistantMessage[]>(
    `/businesses/${businessId}/assistant/conversations/${conversationId}/messages`
  );
  return response.data;
}

export async function sendAssistantMessage(
  businessId: string,
  conversationId: string,
  content: string
) {
  const response = await api.post<AssistantMessage>(
    `/businesses/${businessId}/assistant/conversations/${conversationId}/messages`,
    { content },
    { timeout: 240_000 }
  );
  return response.data;
}

export async function* streamAssistantMessage(
  businessId: string, conversationId: string, content: string, signal: AbortSignal, locale = "en-IN",
): AsyncGenerator<{ type: string; text?: string; message?: string }> {
  const response = await authenticatedStream(
    `/businesses/${encodeURIComponent(businessId)}/assistant/conversations/${encodeURIComponent(conversationId)}/messages/stream`,
    { content, locale }, signal,
  );
  if (!response.body) throw new Error("Streaming responses are unavailable in this browser.");
  yield* readVoiceEvents(response.body);
}
