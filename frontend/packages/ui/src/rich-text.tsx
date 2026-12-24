import { Fragment, type ComponentType, type ReactNode } from "react";

type Inline = string | { bold: string } | { href: string; text: string };
type Block = { type: "p"; content: Inline[] } | { type: "ul"; items: Inline[][] };

/**
 * Chỉ nhận link tới trang sản phẩm. Câu trả lời của model có thể bị nội dung sản phẩm hay review điều khiển,
 * nên link ra ngoài, ảnh và HTML đều hiện thành chữ thường (THREAT_MODEL_agent A1).
 */
const INLINE = /\*\*([^*\n]+)\*\*|(?<!!)\[([^\]\n]+)\]\((\/p\/[A-Za-z0-9_-]+)\)/g;
const BULLET = /^\s*(?:[-*•]|\d+[.)])\s+/;

function inline(text: string): Inline[] {
  const out: Inline[] = [];
  let last = 0;
  for (const m of text.matchAll(INLINE)) {
    if (m.index > last) out.push(text.slice(last, m.index));
    out.push(m[1] !== undefined ? { bold: m[1] } : { href: m[3]!, text: m[2]! });
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

/** Phần Markdown trợ lý hay dùng: đoạn văn, danh sách, chữ đậm, link sản phẩm. */
export function parseRichText(text: string): Block[] {
  const blocks: Block[] = [];
  for (const line of text.split("\n")) {
    if (!line.trim()) continue;
    const last = blocks.at(-1);
    if (!BULLET.test(line)) blocks.push({ type: "p", content: inline(line.trim()) });
    else if (last?.type === "ul") last.items.push(inline(line.replace(BULLET, "")));
    else blocks.push({ type: "ul", items: [inline(line.replace(BULLET, ""))] });
  }
  return blocks;
}

type LinkProps = { href: string; className?: string; children: ReactNode };

export function RichText({ text, Link }: { text: string; Link: ComponentType<LinkProps> }) {
  const render = (content: Inline[]) =>
    content.map((part, i) =>
      typeof part === "string" ? <Fragment key={i}>{part}</Fragment>
      : "bold" in part ? <strong key={i} className="font-semibold">{part.bold}</strong>
      : <Link key={i} href={part.href} className="font-medium text-accent underline underline-offset-2">{part.text}</Link>);
  return (
    <div className="space-y-2">
      {parseRichText(text).map((block, i) =>
        block.type === "p" ? <p key={i}>{render(block.content)}</p> : (
          <ul key={i} className="list-disc space-y-1 pl-5">
            {block.items.map((item, j) => <li key={j}>{render(item)}</li>)}
          </ul>
        ))}
    </div>
  );
}
