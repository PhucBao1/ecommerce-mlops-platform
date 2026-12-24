import path from "node:path";
import type { NextConfig } from "next";

const config: NextConfig = {
  // Image Docker nhỏ: chỉ chép .next/standalone (frontend-foundation mục 6)
  output: "standalone",
  outputFileTracingRoot: path.join(__dirname, "../.."),
  transpilePackages: ["@ecom/ui", "@ecom/auth", "@ecom/api-client", "@ecom/telemetry", "@ecom/tracking"],
  poweredByHeader: false,
  // Ảnh nằm ở CDN của Amazon (catalog mục 7: chỉ demo local/riêng tư), tải thẳng, không qua bộ tối ưu
  images: { unoptimized: true },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Frame-Options", value: "DENY" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Content-Security-Policy", value: "frame-ancestors 'none'; object-src 'none'; base-uri 'self'" },
        ],
      },
    ];
  },
};

export default config;
