// ESLint flat config dùng chung cho 3 app (Next.js 16 bỏ `next lint`, gọi eslint trực tiếp)
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

export default [
  ...nextVitals,
  ...nextTs,
  { ignores: [".next/**", "next-env.d.ts"] },
];
