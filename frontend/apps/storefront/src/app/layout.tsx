import type { Metadata } from "next";
import Link from "next/link";
import { Suspense, type ReactNode } from "react";

import { getSession } from "@ecom/auth";
import { SignInButton, SignOutButton } from "@ecom/auth/client";
import { PageViewTracker } from "@ecom/tracking/react";
import { AppHeader, buttonClass } from "@ecom/ui";

import { APP } from "@/auth";
import { AgentPanel } from "@/components/agent/agent-panel";
import { MergeGuestCart } from "@/components/merge-guest-cart";
import { NotificationBell } from "@/components/notification-bell";
import { SearchBar } from "@/components/search-bar";
import { getCartCount, guestId } from "@/lib/shop";
import "./globals.css";

export const metadata: Metadata = { title: "Ecom Shop" };

export default async function RootLayout({ children }: { children: ReactNode }) {
  const [session, cartCount, guest] = await Promise.all([getSession(APP), getCartCount(), guestId()]);
  const signedIn = !!session && !session.error;
  return (
    <html lang="vi" data-surface="storefront">
      <body className="min-h-screen">
        <AppHeader
          title="Ecom Shop"
          search={<Suspense><SearchBar /></Suspense>}
          userName={signedIn ? session.user?.name : null}
          actions={
            <>
              <Link href="/cart" className={buttonClass.ghost} aria-label={`Giỏ hàng, ${cartCount} sản phẩm`}>
                Giỏ hàng
                {cartCount > 0 ? (
                  <span className="ml-1.5 rounded-full bg-accent px-1.5 text-xs font-semibold leading-5 text-accent-fg">{cartCount}</span>
                ) : null}
              </Link>
              {signedIn ? (
                <>
                  <NotificationBell />
                  <Link href="/orders" className={buttonClass.ghost}>Đơn hàng</Link>
                  <Link href="/account" className={buttonClass.ghost}>Tài khoản</Link>
                  <SignOutButton className={buttonClass.secondary} />
                </>
              ) : (
                <SignInButton className={buttonClass.primary} />
              )}
            </>
          }
        />
        {children}
        {signedIn && guest ? <MergeGuestCart /> : null}
        <Suspense><AgentPanel signedIn={signedIn} /></Suspense>
        <PageViewTracker />
      </body>
    </html>
  );
}
