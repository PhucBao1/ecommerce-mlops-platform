import { describe, expect, it } from "vitest";

import { formatCents } from "../src/money";
import { parseSseChunk } from "../src/sse";

describe("parseSseChunk", () => {
  it("tách sự kiện hoàn chỉnh, giữ phần dư", () => {
    const { events, rest } = parseSseChunk(
      'data: {"type": "token", "content": "Xin "}\n\ndata: {"type": "token", "content": "chào"}\n\ndata: {"ty',
    );
    expect(events).toEqual([
      { type: "token", content: "Xin " },
      { type: "token", content: "chào" },
    ]);
    expect(rest).toBe('data: {"ty');
  });

  it("dòng hỏng bị bỏ qua", () => {
    expect(parseSseChunk("data: {hỏng\n\n").events).toEqual([]);
  });
});

describe("formatCents (ADR-0013)", () => {
  it("cent → USD", () => {
    expect(formatCents(15900)).toBe("$159.00");
  });
});
