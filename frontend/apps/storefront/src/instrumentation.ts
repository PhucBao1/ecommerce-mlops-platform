import { registerTelemetry } from "@ecom/telemetry/register";

/** Next.js gọi một lần khi server khởi động (US-0.8, frontend-foundation mục 6). */
export function register() {
  registerTelemetry("storefront");
}
