/** Lớp Tailwind cho nút — dùng được cả với <button> lẫn component của gói khác (SignInButton…). */
export const buttonClass = {
  primary:
    "inline-flex items-center justify-center rounded-ui bg-accent px-3 py-1.5 text-sm font-medium text-accent-fg hover:opacity-90 disabled:opacity-50",
  secondary:
    "inline-flex items-center justify-center rounded-ui border border-border px-3 py-1.5 text-sm font-medium hover:bg-surface disabled:opacity-50",
  ghost: "inline-flex items-center justify-center rounded-ui px-3 py-1.5 text-sm hover:bg-surface",
} as const;
