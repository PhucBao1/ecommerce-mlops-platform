import type { Metadata } from "next";

import { Page } from "@/components/parts";
import { ProductForm } from "@/components/product-form";
import { getCategories } from "@/lib/api";

export const metadata: Metadata = { title: "Đăng sản phẩm · Ecom Seller" };

export default async function NewProductPage() {
  return (
    <Page title="Đăng sản phẩm">
      <p className="mt-1 text-sm text-muted">Lưu thành bản nháp trước. Khách chỉ thấy sau khi bạn bấm “Đăng bán”.</p>
      <ProductForm categories={await getCategories()} />
    </Page>
  );
}
