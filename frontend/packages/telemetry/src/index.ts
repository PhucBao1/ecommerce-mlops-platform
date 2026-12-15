import { trace } from "@opentelemetry/api";

/**
 * Service nội bộ gọi từ BFF: tên container không có dấu chấm (`http://identity:8000`) hoặc
 * localhost khi `pnpm dev`. Chỉ gắn `traceparent` cho các URL này — không gửi trace id ra ngoài.
 */
export const INTERNAL_SERVICE_URL = /^https?:\/\/(?:localhost|127\.0\.0\.1|[a-z0-9-]+)(?::\d+)?(?:\/|$)/i;

/** trace id (32 hex) của span đang chạy; `undefined` khi chưa đăng ký OTel. */
export function currentTraceId(): string | undefined {
  const ctx = trace.getActiveSpan()?.spanContext();
  return ctx && trace.isSpanContextValid(ctx) ? ctx.traceId : undefined;
}

/** API_GUIDELINES: phản hồi mang `X-Trace-ID` để mở đúng trace trên Jaeger. */
export function withTraceIdHeader<R extends Response>(res: R): R {
  const traceId = currentTraceId();
  if (traceId) res.headers.set("X-Trace-ID", traceId);
  return res;
}
