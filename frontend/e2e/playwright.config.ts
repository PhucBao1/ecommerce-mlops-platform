import { defineConfig } from "@playwright/test";

/**
 * E2E trên stack thật (`make e2e`): Keycloak, storefront, cart-order, payment-sim, Kafka.
 * Các test dùng chung user mẫu và tồn kho nên chạy tuần tự.
 */
export default defineConfig({
  testDir: "tests",
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 15_000 }, // kết quả thanh toán đi qua outbox → Kafka → saga
  reporter: [["list"]],
  outputDir: "../../data/e2e-results",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://shop.localhost",
    // Chrome có sẵn trên máy; đặt E2E_CHANNEL="" để dùng Chromium của Playwright
    channel: process.env.E2E_CHANNEL ?? "chrome",
    locale: "vi-VN",
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
});
