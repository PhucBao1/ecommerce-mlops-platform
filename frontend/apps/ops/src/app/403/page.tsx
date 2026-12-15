import { Forbidden } from "@ecom/ui";

export default function ForbiddenPage() {
  return (
    <Forbidden
      appName="Ecom Ops"
      requiredRole="vận hành (ops) hoặc quản trị (admin)"
      alternativeHref="http://shop.localhost"
      alternativeLabel="Về trang mua sắm"
    />
  );
}
