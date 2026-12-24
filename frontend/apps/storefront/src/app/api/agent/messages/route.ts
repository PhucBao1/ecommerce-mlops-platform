import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";
import { invalid, isId, readBody, streamFromAgent } from "@/lib/agent";

/** Chỉ chuyển câu mới của khách; lịch sử nằm ở server nên client không dựng được lời trợ lý (A12). */
export const POST = withAuth(APP, async (req, token) => {
  const { conversation_id, text } = await readBody<{ conversation_id: string; text: string }>(req);
  if (!isId(conversation_id, "cnv") || typeof text !== "string") return invalid();
  return streamFromAgent(req, token, `/v1/conversations/${conversation_id}/messages`, { text });
});
