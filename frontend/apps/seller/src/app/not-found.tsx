import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto max-w-xl px-4 py-16">
      <h1 className="text-2xl font-semibold">Không tìm thấy</h1>
      <p className="mt-2 text-muted">Trang này không có, hoặc không thuộc shop của bạn.</p>
      <Link href="/" className="mt-4 inline-block text-accent underline">Về Tổng quan</Link>
    </main>
  );
}
