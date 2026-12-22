export type VoiceStreamEvent = { type: "delta" | "complete" | "error"; text?: string; message?: string };

export async function* readVoiceEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<VoiceStreamEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let buffer = "";
  let finished = false;
  function parse(line: string): VoiceStreamEvent {
    if (line.length > 32000) throw new Error("Voice response exceeded the limit.");
    const event = JSON.parse(line);
    if (!event || !["delta", "complete", "error"].includes(event.type) ||
        (event.type !== "error" && typeof event.text !== "string") ||
        (event.type === "error" && typeof event.message !== "string") || finished) {
      throw new Error("Invalid voice response.");
    }
    if (event.type !== "delta") finished = true;
    return event;
  }
  try {
    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";
      for (const line of lines) if (line.trim()) yield parse(line);
      if (buffer.length > 32000) throw new Error("Voice response exceeded the limit.");
      if (done) {
        if (buffer.trim()) yield parse(buffer);
        if (!finished) throw new Error("Voice response ended early.");
        return;
      }
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}
