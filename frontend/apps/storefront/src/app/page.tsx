import { getSession } from "@ecom/auth";
import { SignUpButton } from "@ecom/auth/client";
import { buttonClass } from "@ecom/ui";
import { AgentPanel } from "@ecom/ui/agent-panel";

import { APP } from "@/auth";

export default async function HomePage() {
  const session = await getSession(APP);
  const signedIn = !!session && !session.error;
  return (
    <main className="mx-auto grid max-w-6xl gap-8 px-4 py-10 lg:grid-cols-[1fr_380px]">
      <section>
        <h1 className="text-3xl font-semibold">
          {signedIn ? `Chào ${session.user?.name ?? "bạn"}` : "Chào mừng tới Ecom Shop"}
        </h1>
        <p className="mt-3 max-w-prose text-muted">
          Danh mục sản phẩm, giỏ hàng và thanh toán sẽ có ở lát 1. Bây giờ bạn có thể đăng nhập, xem hồ sơ và
          thử trợ lý mua sắm.
        </p>
        <div className="mt-6 flex gap-3">
          {signedIn ? (
            <a href="/account" className={buttonClass.primary}>
              Hồ sơ của tôi
            </a>
          ) : (
            <SignUpButton callbackUrl="/account" className={buttonClass.primary} />
          )}
        </div>
      </section>
      <AgentPanel />
    </main>
  );
}
