/**
 * Chia JWE phiên thành nhiều cookie như next-auth (`<name>`, hoặc `<name>.0`, `<name>.1`…)
 * để proxy ghi lại token đã làm mới. Giá trị khớp `SessionStore` của next-auth 4.
 */
const ALLOWED_COOKIE_SIZE = 4096;
const ESTIMATED_EMPTY_COOKIE_SIZE = 163;
export const CHUNK_SIZE = ALLOWED_COOKIE_SIZE - ESTIMATED_EMPTY_COOKIE_SIZE;

export function chunkCookie(name: string, value: string): Array<{ name: string; value: string }> {
  if (value.length <= CHUNK_SIZE) return [{ name, value }];
  const chunks: Array<{ name: string; value: string }> = [];
  for (let i = 0; i * CHUNK_SIZE < value.length; i++) {
    chunks.push({ name: `${name}.${i}`, value: value.slice(i * CHUNK_SIZE, (i + 1) * CHUNK_SIZE) });
  }
  return chunks;
}

/** Cookie cũ thuộc phiên (bản không chia hoặc các mảnh) — để xoá khi ghi bản mới hoặc đăng xuất. */
export function isSessionCookie(cookieName: string, sessionName: string): boolean {
  return cookieName === sessionName || new RegExp(`^${sessionName.replace(/\./g, "\\.")}\\.\\d+$`).test(cookieName);
}
