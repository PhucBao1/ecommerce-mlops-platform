import { describe, expect, it } from "vitest";

import { formatCents } from "../src/money";
import { parseRichText } from "../src/rich-text";

describe("parseRichText", () => {
  it("đoạn văn, danh sách, chữ đậm, link sản phẩm", () => {
    expect(parseRichText("Có **2** mẫu:\n- [Tai nghe A](/p/prd_1): $20\n- B\n\nBạn chọn nhé")).toEqual([
      { type: "p", content: ["Có ", { bold: "2" }, " mẫu:"] },
      { type: "ul", items: [[{ href: "/p/prd_1", text: "Tai nghe A" }, ": $20"], ["B"]] },
      { type: "p", content: ["Bạn chọn nhé"] },
    ]);
  });

  it("A1: link ra ngoài, ảnh và HTML không thành phần tử bấm được", () => {
    const text = "[bấm](https://evil.test/?q=x) [x](//evil.test) [y](javascript:alert(1)) ![z](/p/a) <a href='/p/1'>k</a>";
    const parts = parseRichText(text).flatMap((b) => (b.type === "p" ? b.content : b.items.flat()));
    expect(parts.filter((p) => typeof p === "object" && "href" in p)).toEqual([]);
  });

  it("chữ đang tới dở vẫn hiện được", () => {
    expect(parseRichText("Mẫu [Tai ng")).toEqual([{ type: "p", content: ["Mẫu [Tai ng"] }]);
  });
});

describe("formatCents (ADR-0013)", () => {
  it("cent → USD", () => {
    expect(formatCents(15900)).toBe("$159.00");
  });
});
