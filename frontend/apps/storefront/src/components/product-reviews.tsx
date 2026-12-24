import Link from "next/link";

import { buttonClass, Rating } from "@ecom/ui";

import { formatTime } from "@/lib/orders";
import { getReviews } from "@/lib/reviews";

type Props = { productId: string; source: string; rating?: number; pageToken?: string };

export async function ProductReviews({ productId, source, rating, pageToken }: Props) {
  const page = await getReviews(productId, rating, pageToken);
  // Giữ `source` để lọc/lật trang không bị ghi thành một lượt xem sản phẩm mới
  const href = (change: { stars?: number; page?: string }) =>
    `/p/${productId}?${new URLSearchParams({ source, ...(change.stars ? { stars: String(change.stars) } : {}), ...(change.page ? { reviews: change.page } : {}) })}#reviews`;
  return (
    <section id="reviews" aria-labelledby="reviews-title" className="mt-10 scroll-mt-20">
      <h2 id="reviews-title" className="text-lg font-semibold">Đánh giá</h2>
      {page === null ? (
        <p className="mt-3 text-sm text-muted">Chưa tải được đánh giá, bạn thử lại sau.</p>
      ) : page.summary.review_count === 0 ? (
        <p className="mt-3 text-sm text-muted">Chưa có đánh giá nào cho sản phẩm này.</p>
      ) : (
        <div className="mt-3 grid gap-8 md:grid-cols-[16rem_1fr]">
          <div className="self-start">
            <Rating value={page.summary.rating_avg ?? 0} total={page.summary.review_count} />
            <p className="mt-1 text-xs text-muted">Tính trên {page.summary.review_count} đánh giá hiển thị ở đây</p>
            <ul className="mt-3 space-y-1 text-sm">
              {[5, 4, 3, 2, 1].map((s) => {
                const n = page.summary.stars[s - 1] ?? 0;
                return (
                  <li key={s}>
                    <Link href={href({ stars: rating === s ? undefined : s })} aria-current={rating === s ? "true" : undefined}
                      aria-label={`${s} sao: ${n} đánh giá`}
                      className={`grid grid-cols-[2.5rem_1fr_2rem] items-center gap-2 rounded-ui px-1 py-0.5 hover:bg-surface ${rating === s ? "bg-surface font-semibold" : ""}`}>
                      <span>{s} sao</span>
                      <span className="h-2 overflow-hidden rounded-full bg-border">
                        <span className="block h-full bg-warning" style={{ width: `${(n / page.summary.review_count) * 100}%` }} />
                      </span>
                      <span className="text-right text-muted">{n}</span>
                    </Link>
                  </li>
                );
              })}
            </ul>
            {rating ? <Link href={href({})} className="mt-3 inline-block text-sm text-accent hover:underline">Bỏ lọc {rating} sao</Link> : null}
          </div>
          <div>
            {page.items.length === 0 ? <p className="text-sm text-muted">Không có đánh giá phù hợp.</p> : null}
            <ul className="divide-y divide-border">
              {page.items.map((r) => (
                <li key={r.id} className="py-4 first:pt-0">
                  <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
                    <span role="img" aria-label={`${r.rating} trên 5 sao`} className="text-warning">
                      {"★".repeat(r.rating)}<span className="text-border">{"★".repeat(5 - r.rating)}</span>
                    </span>
                    <span className="font-medium">{r.display_name}</span>
                    {r.is_verified_purchase ? <span className="text-xs text-success">Đã mua hàng</span> : null}
                    <time dateTime={r.created_at} className="text-xs text-muted">{formatTime(r.created_at)}</time>
                  </p>
                  <div lang={r.language}>
                    {r.title ? <p className="mt-1.5 text-sm font-medium">{r.title}</p> : null}
                    <p className="mt-1 whitespace-pre-line break-words text-sm leading-relaxed">{r.content}</p>
                  </div>
                  {r.helpful_votes > 0 ? <p className="mt-1.5 text-xs text-muted">{r.helpful_votes} người thấy hữu ích</p> : null}
                </li>
              ))}
            </ul>
            <div className="mt-4 flex gap-3">
              {pageToken ? <Link href={href({ stars: rating })} className={buttonClass.secondary}>Về đầu</Link> : null}
              {page.nextPageToken ? <Link href={href({ stars: rating, page: page.nextPageToken })} className={buttonClass.secondary}>Xem tiếp</Link> : null}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
