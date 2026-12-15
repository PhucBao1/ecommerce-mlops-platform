import type { Metadata } from "next";
import type { ReactNode } from "react";

import { getSession } from "@ecom/auth";
import { SignInButton, SignOutButton } from "@ecom/auth/client";
import { PageViewTracker } from "@ecom/tracking/react";
import { AppHeader, buttonClass } from "@ecom/ui";

import { APP } from "@/auth";
import "./globals.css";

export const metadata: Metadata = { title: "Ecom Shop" };

export default async function RootLayout({ children }: { children: ReactNode }) {
  const session = await getSession(APP);
  const signedIn = !!session && !session.error;
  return (
    <html lang="vi" data-surface="storefront">
      <body className="min-h-screen">
        <AppHeader
          title="Ecom Shop"
          showSearch
          userName={signedIn ? session.user?.name : null}
          actions={
            signedIn ? (
              <SignOutButton className={buttonClass.secondary} />
            ) : (
              <SignInButton className={buttonClass.primary} />
            )
          }
        />
        {children}
        <PageViewTracker />
      </body>
    </html>
  );
}
