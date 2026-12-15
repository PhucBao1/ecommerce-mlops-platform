import { Forbidden } from "@ecom/ui";

export default function ForbiddenPage() {
  return (
    <Forbidden
      appName="Ecom Shop"
      requiredRole="người mua (buyer)"
      alternativeHref="http://shop.localhost"
      alternativeLabel="Về trang mua sắm"
    />
  );
}
