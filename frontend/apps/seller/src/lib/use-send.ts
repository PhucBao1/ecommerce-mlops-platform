"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import type { Problem } from "@ecom/api-client";
import { problemText, send } from "@ecom/api-client/browser";

/**
 * Gửi thao tác ghi. Cùng nội dung gửi lại (mất mạng, bấm hai lần) dùng lại một Idempotency-Key;
 * đổi nội dung hoặc đã thành công thì sinh khóa mới.
 */
export function useSend() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const last = useRef<{ request: string; key: string }>(undefined);

  async function run<T>(method: "POST" | "PATCH", url: string, body: unknown = {}): Promise<T | null> {
    const request = JSON.stringify([method, url, body]);
    if (last.current?.request !== request) last.current = { request, key: crypto.randomUUID() };
    setBusy(true);
    setProblem(null);
    const result = await send<T>(method, url, body, { "Idempotency-Key": last.current.key });
    setBusy(false);
    if (!result.ok) {
      setProblem(result.problem);
      return null;
    }
    last.current = undefined;
    router.refresh();
    return result.data;
  }

  return { busy, problem, error: problem ? problemText(problem) : null, run };
}
