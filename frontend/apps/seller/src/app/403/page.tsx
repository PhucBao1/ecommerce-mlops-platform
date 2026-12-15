import { Forbidden } from "@ecom/ui";

export default function ForbiddenPage() {
  return (
    <Forbidden
      appName="Ecom Seller"
      requiredRole="người bán (seller)"
      alternativeHref="http://shop.localhost"
      alternativeLabel="Về trang mua sắm"
    />
  );
}
