import Link from "next/link";

import { buttonClass } from "@ecom/ui";

export default function NotFound() {
  return (
    <main className="mx-auto max-w-xl px-4 py-16">
      <h1 className="text-2xl font-semibold">Không tìm thấy trang này</h1>
      <p className="mt-3 text-muted">Sản phẩm có thể đã ngừng bán hoặc đường dẫn đã đổi.</p>
      <Link href="/" className={`mt-6 ${buttonClass.primary}`}>Về trang chủ</Link>
    </main>
  );
}
