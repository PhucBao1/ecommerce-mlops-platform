"use client";

import { signIn } from "next-auth/react";
import { useEffect } from "react";

const PROVIDER = "keycloak";

export function SignInButton({ callbackUrl, className }: { callbackUrl?: string; className?: string }) {
  return (
    <button type="button" className={className} onClick={() => signIn(PROVIDER, { callbackUrl })}>
      Đăng nhập
    </button>
  );
}

/** Mở thẳng trang đăng ký của Keycloak (`prompt=create`). */
export function SignUpButton({ callbackUrl, className }: { callbackUrl?: string; className?: string }) {
  return (
    <button
      type="button"
      className={className}
      onClick={() => signIn(PROVIDER, { callbackUrl }, { prompt: "create" })}
    >
      Đăng ký
    </button>
  );
}

/** Form thường (không cần JS): POST /api/logout → end-session Keycloak. */
export function SignOutButton({ className }: { className?: string }) {
  return (
    <form action="/api/logout" method="post">
      <button type="submit" className={className}>
        Đăng xuất
      </button>
    </form>
  );
}

/** Trang /login: chuyển ngay sang Keycloak. */
export function LoginRedirect({ callbackUrl }: { callbackUrl: string }) {
  useEffect(() => {
    void signIn(PROVIDER, { callbackUrl });
  }, [callbackUrl]);
  return null;
}
