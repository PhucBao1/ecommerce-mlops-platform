import type { ReactNode } from "react";

export interface AppHeaderProps {
  /** Tên mặt tiền hiển thị cạnh logo */
  title: string;
  homeHref?: string;
  /** Ô tìm kiếm placeholder (lát 1 mới nối search) */
  showSearch?: boolean;
  /** Tên người dùng đang đăng nhập; null = khách */
  userName?: string | null;
  /** Nút đăng nhập/đăng xuất, liên kết tài khoản — app truyền vào (ui không phụ thuộc auth) */
  actions?: ReactNode;
}

export function AppHeader({ title, homeHref = "/", showSearch = false, userName, actions }: AppHeaderProps) {
  return (
    <header className="border-b border-border bg-bg">
      <div className="mx-auto flex max-w-6xl items-center gap-4 px-4 py-3">
        <a href={homeHref} className="flex items-center gap-2 font-semibold">
          <span aria-hidden className="inline-block size-6 rounded-ui bg-accent" />
          <span>{title}</span>
        </a>
        {showSearch ? (
          <form role="search" className="flex-1">
            <label className="sr-only" htmlFor="site-search">
              Tìm sản phẩm
            </label>
            <input
              id="site-search"
              type="search"
              disabled
              placeholder="Tìm sản phẩm (sắp có)"
              className="w-full max-w-md rounded-ui border border-border bg-surface px-3 py-1.5 text-sm"
            />
          </form>
        ) : (
          <div className="flex-1" />
        )}
        <div className="flex items-center gap-2">
          {userName ? <span className="hidden text-sm text-muted sm:inline">{userName}</span> : null}
          {actions}
        </div>
      </div>
    </header>
  );
}
