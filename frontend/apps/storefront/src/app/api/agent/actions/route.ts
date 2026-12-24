import { NextResponse } from "next/server";

import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";
import { identity, invalid, isId, readBody, streamFromAgent } from "@/lib/agent";

type Body = { action_id: string; approved: boolean; mandate_id: string | null };

/**
 * Khách bấm Duyệt hoặc Từ chối trên thẻ. Giỏ do trợ lý chọn có mandate: identity ghi nhận khách duyệt trước,
 * bằng phiên của khách; agent chỉ hỏi lại, không tự duyệt được. `mandate_id` sai thì agent thấy mandate
 * của nó chưa được duyệt.
 */
export const POST = withAuth(APP, async (req, token) => {
  const { action_id, approved, mandate_id } = await readBody<Body>(req);
  if (!isId(action_id, "act") || typeof approved !== "boolean") return invalid();
  if (mandate_id != null) {
    if (!isId(mandate_id, "mnd")) return invalid();
    const params = { params: { path: { mandate_id } } };
    const client = identity(token);
    const { error, response } = approved
      ? await client.POST("/v1/mandates/{mandate_id}:approve", params)
      : await client.POST("/v1/mandates/{mandate_id}:reject", params);
    // Hết hạn hoặc đã thay bằng đề xuất mới: vẫn báo agent để thẻ đổi trạng thái
    if (error && response.status !== 409) return NextResponse.json(error, { status: response.status });
  }
  return streamFromAgent(req, token, `/v1/agent-actions/${action_id}:${approved ? "approve" : "reject"}`);
});
