import { NextResponse, type NextRequest } from "next/server";

import { suggest } from "@/lib/search";

export async function GET(req: NextRequest) {
  const q = req.nextUrl.searchParams.get("q")?.trim() ?? "";
  // Gợi ý là phần phụ: service lỗi thì không gợi ý, không báo lỗi
  const items = q.length < 2 ? [] : await suggest(q).catch(() => []);
  return NextResponse.json({ items });
}
