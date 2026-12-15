export interface ForbiddenProps {
  appName: string;
  /** Mô tả vai trò cần có, ví dụ "người bán (seller)" */
  requiredRole: string;
  /** Nơi người dùng nên tới thay vào đó */
  alternativeHref?: string;
  alternativeLabel?: string;
}

/** Trang 403 có hướng dẫn (US-0.3 AC3) — không hiển thị dữ liệu của app. */
export function Forbidden({ appName, requiredRole, alternativeHref, alternativeLabel }: ForbiddenProps) {
  return (
    <main className="mx-auto max-w-xl px-4 py-16">
      <p className="text-sm font-medium text-danger">403 · Không có quyền</p>
      <h1 className="mt-2 text-2xl font-semibold">Tài khoản này chưa được vào {appName}</h1>
      <p className="mt-4 text-muted">
        {appName} chỉ dành cho tài khoản có vai trò <strong className="text-fg">{requiredRole}</strong>. Bạn
        đang đăng nhập bằng tài khoản không có vai trò này.
      </p>
      <ul className="mt-4 list-disc space-y-1 pl-5 text-muted">
        <li>Đăng xuất rồi đăng nhập bằng tài khoản đúng vai trò.</li>
        <li>Hoặc nhờ quản trị viên cấp vai trò cho tài khoản (Keycloak, realm ecom).</li>
      </ul>
      {alternativeHref ? (
        <a className="mt-6 inline-block text-accent underline" href={alternativeHref}>
          {alternativeLabel ?? alternativeHref}
        </a>
      ) : null}
    </main>
  );
}
