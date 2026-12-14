import { getMyProfile } from "@/lib/profile";

export default async function HomePage() {
  const profile = await getMyProfile();
  return (
    <main className="mx-auto max-w-6xl px-4 py-10">
      <h1 className="text-2xl font-semibold">Kênh người bán</h1>
      <p className="mt-2 text-muted">Quản lý sản phẩm, đơn hàng và trợ lý người bán sẽ có ở lát 1–2.</p>
      <dl className="mt-6 grid max-w-md grid-cols-[8rem_1fr] gap-y-2 text-sm">
        <dt className="text-muted">Tài khoản</dt>
        <dd>{profile?.username ?? "—"}</dd>
        <dt className="text-muted">Vai trò</dt>
        <dd>{profile?.roles.join(", ") || "—"}</dd>
        <dt className="text-muted">Mã người bán</dt>
        <dd>{profile?.seller_id ?? "—"}</dd>
      </dl>
    </main>
  );
}
