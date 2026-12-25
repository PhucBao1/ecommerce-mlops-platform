/** Phần chạy ở trình duyệt: gọi BFF cùng origin. Client có token ở `index.ts` chỉ dùng phía server. */
import type { Problem } from "./index";

export type Result<T> = { ok: true; data: T } | { ok: false; status: number; problem: Problem };

/** Gọi BFF từ trình duyệt; mất mạng cũng trả về một `Problem` để giao diện chỉ xử lý một kiểu lỗi. */
export async function send<T>(method: string, url: string, body?: unknown, headers: Record<string, string> = {}): Promise<Result<T>> {
  try {
    const res = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json", ...headers },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const data = await res.json().catch(() => null);
    if (res.ok) return { ok: true, data: data as T };
    return { ok: false, status: res.status, problem: data?.code ? (data as Problem) : { code: "UNKNOWN" } };
  } catch {
    return { ok: false, status: 0, problem: { code: "NETWORK", detail: "Mất kết nối, bạn thử lại" } };
  }
}

export const problemText = (p: Problem) => p.detail ?? "Có lỗi xảy ra, bạn thử lại sau.";
