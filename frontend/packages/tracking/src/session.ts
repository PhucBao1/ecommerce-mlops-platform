const COOKIE = "ecom_sid";
const TTL_SECONDS = 30 * 60;

/**
 * `session_id` sinh ở client, cookie trượt 30 phút (frontend-foundation 4.4). Không phải bí mật
 * (không HttpOnly) — chỉ để nối các event của một phiên; `user_id` do BFF gắn từ phiên đăng nhập.
 */
export function sessionId(doc: Document = document): string {
  const match = doc.cookie.match(new RegExp(`(?:^|; )${COOKIE}=([^;]+)`));
  const id = match?.[1] ?? crypto.randomUUID();
  const secure = doc.location?.protocol === "https:" ? "; Secure" : "";
  doc.cookie = `${COOKIE}=${id}; Max-Age=${TTL_SECONDS}; Path=/; SameSite=Lax${secure}`;
  return id;
}
