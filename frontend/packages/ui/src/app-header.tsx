import type { ReactNode } from "react";

export interface AppHeaderProps {
  /** Tên mặt tiền hiển thị cạnh logo */
  title: string;
  homeHref?: string;
  /** Ô tìm kiếm của app (cần router nên app truyền vào) */
  search?: ReactNode;
  /** Tên người dùng đang đăng nhập; null = khách */
  userName?: string | null;
  /** Nút đăng nhập/đăng xuất, liên kết tài khoản — app truyền vào (ui không phụ thuộc auth) */
  actions?: ReactNode;
}

export function AppHeader({ title, homeHref = "/", search, userName, actions }: AppHeaderProps) {
  return (
    <header className="border-b border-border bg-bg">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-4 gap-y-3 px-4 py-3">
        <a href={homeHref} className="flex items-center gap-2 font-semibold">
          <span aria-hidden className="inline-block size-6 rounded-ui bg-accent" />
          <span>{title}</span>
        </a>
        {/* Màn hẹp: ô tìm kiếm xuống dòng riêng, rộng hết cỡ */}
        <div className="order-last w-full sm:order-none sm:w-auto sm:flex-1">{search}</div>
        <div className="flex items-center gap-2">
          {userName ? <span className="hidden text-sm text-muted sm:inline">{userName}</span> : null}
          {actions}
        </div>
      </div>
    </header>
  );
}
