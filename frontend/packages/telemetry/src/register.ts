import { registerOTel } from "@vercel/otel";

import { INTERNAL_SERVICE_URL } from "./index";

/**
 * Gọi trong `instrumentation.ts` của mỗi app. Exporter OTLP lấy từ env
 * (`OTEL_EXPORTER_OTLP_ENDPOINT`, compose trỏ tới Jaeger); không đặt env thì không export.
 * `@vercel/otel` mặc định chỉ lan truyền context cho URL deploy của Vercel → khai URL nội bộ.
 */
export function registerTelemetry(serviceName: string) {
  registerOTel({
    serviceName,
    instrumentationConfig: { fetch: { propagateContextUrls: [INTERNAL_SERVICE_URL] } },
  });
}
