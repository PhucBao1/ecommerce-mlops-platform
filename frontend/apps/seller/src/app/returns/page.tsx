import type { Metadata } from "next";
import Link from "next/link";

import type { ReturnRequest } from "@ecom/api-client";
import { formatCents, formatTime, RETURN_REASON, RETURN_STATUS, shortOrderId } from "@ecom/ui";

import { Empty, Page, Pager } from "@/components/parts";
import { ReturnActions } from "@/components/return-actions";
import { api, need } from "@/lib/api";

export const metadata: Metadata = { title: "Trả hàng · Ecom Seller" };

const TABS: [string, ReturnRequest["status"] | undefined][] = [
  ["Tất cả", undefined], ["Chờ trả lời", "REQUESTED"], ["Hàng đang về", "SENT"], ["Sàn đang xem xét", "ESCALATED"]];
const AFTER: Partial<Record<ReturnRequest["status"], string>> = {
  REQUESTED: "Quá hạn sẽ tự được chấp nhận", APPROVED: "Khách chưa gửi hàng thì yêu cầu tự hủy", SENT: "Quá hạn sẽ tự hoàn tiền cho khách" };

export default async function ReturnsPage({ searchParams }: { searchParams: Promise<{ status?: string; page_token?: string }> }) {
  const { status, page_token } = await searchParams;
  const wanted = TABS.find(([, s]) => s && s === status)?.[1];
  const list = need(await (await api()).orders.GET("/v1/seller/returns", { params: { query: { status: wanted, page_token } } }));
  return (
    <Page title="Trả hàng">
      <div className="mt-4 flex flex-wrap gap-2">
        {TABS.map(([label, s]) => (
          <Link key={label} href={s ? `/returns?status=${s}` : "/returns"} aria-current={s === wanted ? "page" : undefined}
            className={`rounded-ui border px-3 py-1.5 text-sm ${s === wanted ? "border-accent font-medium" : "border-border text-muted"}`}>{label}</Link>
        ))}
      </div>
      {list.items.length === 0 ? <Empty>Không có yêu cầu trả hàng nào.</Empty> : (
        <ul className="mt-4 divide-y divide-border rounded-ui border border-border">
          {list.items.map((r) => (
            <li key={r.id} className="p-4 text-sm">
              <div className="flex flex-wrap justify-between gap-x-6 gap-y-1">
                <span className="font-medium">{RETURN_STATUS[r.status]}</span>
                <span>Hoàn {formatCents(r.refund_cents)}</span>
              </div>
              <p className="mt-1 text-muted">
                <Link href={`/orders/${r.order_id}`} className="hover:underline">Đơn #{shortOrderId(r.order_id)}</Link>, yêu cầu lúc {formatTime(r.created_at)}
              </p>
              <p className="mt-2" lang="en">{r.items.map((i) => `${i.quantity} × ${i.title}`).join(" · ")}</p>
              <p className="mt-1">{RETURN_REASON[r.reason]}{r.kind === "REFUND_ONLY" ? ", chỉ xin hoàn tiền" : ""}{r.note ? `: “${r.note}”` : ""}</p>
              {r.seller_note ? <p className="mt-1 text-muted">Bạn trả lời: {r.seller_note}</p> : null}
              {r.deadline_at && AFTER[r.status] ? <p className="mt-1 text-warning">Hạn {formatTime(r.deadline_at)}. {AFTER[r.status]}.</p> : null}
              <ReturnActions id={r.id} status={r.status} refundOnly={r.kind === "REFUND_ONLY"} />
            </li>
          ))}
        </ul>
      )}
      <Pager path="/returns" query={{ status: wanted }} current={page_token} next={list.next_page_token} />
    </Page>
  );
}
