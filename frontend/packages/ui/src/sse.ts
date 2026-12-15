/** Sự kiện stream của agent_api `/chat/stream` (lát 0; lát 2 đổi sang UI message stream của AI SDK). */
export type AgentEvent =
  | { type: "token"; content: string }
  | { type: "tool_start"; tools: string[] }
  | { type: "done"; full_response?: string }
  | { type: "blocked"; message: string }
  | { type: "error"; message?: string };

/**
 * Tách các dòng `data: {...}` hoàn chỉnh khỏi buffer; trả phần dư chưa đủ dòng.
 * Dòng hỏng bị bỏ qua (không làm vỡ cả cuộc chat).
 */
export function parseSseChunk(buffer: string): { events: AgentEvent[]; rest: string } {
  const events: AgentEvent[] = [];
  const blocks = buffer.split("\n\n");
  const rest = blocks.pop() ?? "";
  for (const block of blocks) {
    for (const line of block.split("\n")) {
      if (!line.startsWith("data:")) continue;
      try {
        events.push(JSON.parse(line.slice(5).trim()) as AgentEvent);
      } catch {
        // bỏ qua
      }
    }
  }
  return { events, rest };
}
