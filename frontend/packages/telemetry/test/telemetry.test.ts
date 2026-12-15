import { context, trace, TraceFlags } from "@opentelemetry/api";
import { AsyncLocalStorageContextManager } from "@opentelemetry/context-async-hooks";
import { beforeAll, describe, expect, it } from "vitest";

import { currentTraceId, INTERNAL_SERVICE_URL, withTraceIdHeader } from "../src/index";

describe("INTERNAL_SERVICE_URL (US-0.8)", () => {
  it.each(["http://identity:8000/v1/users/me", "http://agent-api:8003", "http://localhost:8001/x", "http://127.0.0.1:9000/"])(
    "lan truyền traceparent tới %s",
    (url) => expect(INTERNAL_SERVICE_URL.test(url)).toBe(true),
  );
  it.each(["https://api.openai.com/v1", "http://auth.localhost/realms/ecom", "https://identity.evil.com/", "http://localhost.evil.com/"])(
    "không gửi trace ra %s",
    (url) => expect(INTERNAL_SERVICE_URL.test(url)).toBe(false),
  );
});

describe("X-Trace-ID (US-0.8 AC1)", () => {
  beforeAll(() => {
    context.setGlobalContextManager(new AsyncLocalStorageContextManager().enable());
  });

  it("không có span → không đặt header", () => {
    expect(currentTraceId()).toBeUndefined();
    expect(withTraceIdHeader(new Response("x")).headers.get("X-Trace-ID")).toBeNull();
  });

  it("có span → header là trace id của span", () => {
    const traceId = "4bf92f3577b34da6a3ce929d0e0e4736";
    const span = trace.wrapSpanContext({ traceId, spanId: "00f067aa0ba902b7", traceFlags: TraceFlags.SAMPLED });
    const res = context.with(trace.setSpan(context.active(), span), () => withTraceIdHeader(new Response("x")));
    expect(res.headers.get("X-Trace-ID")).toBe(traceId);
  });
});
