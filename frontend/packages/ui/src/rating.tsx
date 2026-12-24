const count = new Intl.NumberFormat("vi-VN", { notation: "compact" });

/** Điểm sao + số đánh giá. Trình đọc màn hình nghe một câu, không nghe ký tự sao. */
export function Rating({ value, total }: { value: number; total: number }) {
  if (total === 0) return <span className="text-xs text-muted">Chưa có đánh giá</span>;
  return (
    <span className="inline-flex items-center gap-1 text-xs text-muted">
      <span className="sr-only">{`${value.toFixed(1)} trên 5 sao, ${total} đánh giá`}</span>
      <span aria-hidden className="relative inline-block leading-none text-border">
        ★★★★★
        <span className="absolute inset-0 overflow-hidden text-warning" style={{ width: `${(value / 5) * 100}%` }}>
          ★★★★★
        </span>
      </span>
      <span aria-hidden>{`${value.toFixed(1)} (${count.format(total)})`}</span>
    </span>
  );
}
