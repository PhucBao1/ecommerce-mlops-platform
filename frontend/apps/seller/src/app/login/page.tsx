import { LoginRedirect } from "@ecom/auth/client";

/** Chỉ nhận đường dẫn nội bộ — chặn open redirect qua callbackUrl. */
function safeCallback(value: string | string[] | undefined): string {
  const v = Array.isArray(value) ? value[0] : value;
  return v && v.startsWith("/") && !v.startsWith("//") ? v : "/";
}

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const callbackUrl = safeCallback((await searchParams).callbackUrl);
  return (
    <main className="mx-auto max-w-xl px-4 py-16 text-muted">
      Đang chuyển tới trang đăng nhập…
      <LoginRedirect callbackUrl={callbackUrl} />
    </main>
  );
}
