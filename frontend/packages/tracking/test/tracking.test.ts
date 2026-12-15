import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createTracker, sessionId, stripUrl, TRACK_EVENT_FIELDS } from "../src/index";

const SCHEMAS = join(__dirname, "../../../../packages/ecom_events/src/ecom_events/schemas/track");

describe("danh mục event khớp schema Avro (US-0.9)", () => {
  it("mỗi event TS có file .avsc cùng tên và cùng trường payload", () => {
    for (const [name, fields] of Object.entries(TRACK_EVENT_FIELDS)) {
      const file = `${name.replace(/^track\./, "")}.avsc`;
      const schema = JSON.parse(readFileSync(join(SCHEMAS, file), "utf8")) as { fields: { name: string }[] };
      expect(schema.fields.map((f) => f.name).sort()).toEqual([...fields].sort());
    }
  });

  it("mọi schema track.* đều có trong SDK", () => {
    const names = readdirSync(SCHEMAS).map((f) => `track.${f.replace(/\.avsc$/, "")}`);
    expect(Object.keys(TRACK_EVENT_FIELDS).sort()).toEqual(names.sort());
  });
});

describe("createTracker", () => {
  let sent: { body: { session_id: string; events: { event: string }[] }; beacon: boolean }[];
  const make = (maxBatch = 3) =>
    createTracker({
      maxBatch,
      flushMs: 5000,
      session: () => "sess-12345678",
      send: (body, beacon) => sent.push({ body: JSON.parse(body), beacon }),
    });
  const view = { page: "/", referrer: null };

  beforeEach(() => {
    sent = [];
    vi.useFakeTimers();
  });
  afterEach(() => vi.useRealTimers());

  it("gửi khi đủ lô", () => {
    const t = make(3);
    t.track("track.page.viewed.v1", view);
    t.track("track.page.viewed.v1", view);
    expect(sent).toHaveLength(0);
    t.track("track.page.viewed.v1", view);
    expect(sent).toHaveLength(1);
    expect(sent[0]!.body.session_id).toBe("sess-12345678");
    expect(sent[0]!.body.events).toHaveLength(3);
  });

  it("hoặc sau 5 giây", () => {
    const t = make(20);
    t.track("track.page.viewed.v1", view);
    vi.advanceTimersByTime(4999);
    expect(sent).toHaveLength(0);
    vi.advanceTimersByTime(1);
    expect(sent).toHaveLength(1);
  });

  it("flush(true) khi rời trang dùng beacon, hàng đợi rỗng thì không gửi", () => {
    const t = make(20);
    t.flush(true);
    expect(sent).toHaveLength(0);
    t.track("track.page.viewed.v1", view);
    t.flush(true);
    expect(sent).toEqual([expect.objectContaining({ beacon: true })]);
    vi.advanceTimersByTime(10_000);
    expect(sent).toHaveLength(1); // timer đã huỷ
  });

  it("không gửi user_id từ client", () => {
    const t = make(1);
    t.track("track.page.viewed.v1", view);
    expect(Object.keys(sent[0]!.body).sort()).toEqual(["events", "session_id"]);
  });
});

describe("sessionId", () => {
  const fakeDoc = (cookie = "") => {
    const jar = { cookie, location: { protocol: "http:" } } as unknown as Document;
    let value = cookie;
    Object.defineProperty(jar, "cookie", { get: () => value, set: (v: string) => (value = v.split(";")[0]!) });
    return jar;
  };

  it("giữ id cũ và gia hạn cookie 30 phút", () => {
    const doc = fakeDoc("a=1; ecom_sid=abc-123");
    const writes: string[] = [];
    Object.defineProperty(doc, "cookie", { get: () => "a=1; ecom_sid=abc-123", set: (v: string) => writes.push(v) });
    expect(sessionId(doc)).toBe("abc-123");
    expect(writes[0]).toContain("Max-Age=1800");
  });

  it("chưa có thì sinh mới", () => {
    const doc = fakeDoc();
    const id = sessionId(doc);
    expect(id).toMatch(/^[0-9a-f-]{36}$/);
    expect(sessionId(doc)).toBe(id);
  });
});

it("stripUrl bỏ query và hash", () => {
  expect(stripUrl("https://shop.localhost/search?q=email@x.com#top")).toBe("https://shop.localhost/search");
  expect(stripUrl("")).toBeNull();
  expect(stripUrl("not a url")).toBeNull();
});
