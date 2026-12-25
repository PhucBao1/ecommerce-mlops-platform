import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { formatCents } from "@ecom/ui";

import { ActionButton } from "@/components/action-button";
import { Page } from "@/components/parts";
import { PriceForm } from "@/components/price-form";
import { ProductForm } from "@/components/product-form";
import { api, getCategories, need } from "@/lib/api";
import { PRODUCT_STATUS } from "@/lib/labels";

export const metadata: Metadata = { title: "Sửa sản phẩm · Ecom Seller" };

export default async function ProductPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const { catalog, orders } = await api();
  const found = await catalog.GET("/v1/seller/products/{product_id}", { params: { path: { product_id: id } } });
  if (found.response.status === 404) notFound();
  const product = need(found);
  const [categories, stock] = await Promise.all([
    getCategories(),
    orders.GET("/v1/seller/stock", { params: { query: { variant_ids: product.default_variant_id } } }).then(need),
  ]);
  const url = `/api/catalog/products/${id}`;
  const available = stock.items[0]?.available ?? 0;
  return (
    <Page title={product.title} actions={product.status === "ACTIVE"
      ? <ActionButton url={`${url}:archive`} body={{ revision: product.revision }} label="Ẩn sản phẩm" confirm="Khách sẽ không thấy sản phẩm này nữa." />
      : <ActionButton url={`${url}:publish`} body={{ revision: product.revision }} label="Đăng bán" kind="primary" />}>
      <p className="mt-1 text-sm text-muted">
        {PRODUCT_STATUS[product.status]}, giá {formatCents(product.price_cents)}, còn {available} cái.{" "}
        <Link href={`/stock?q=${encodeURIComponent(product.title)}`} className="text-accent underline">Chỉnh tồn kho</Link>{" · "}
        <Link href={`/changes?product_id=${id}`} className="text-accent underline">Lịch sử thay đổi</Link>
      </p>
      <PriceForm key={`price-${product.revision}`} variantId={product.default_variant_id} revision={product.revision} priceCents={product.price_cents} />
      <ProductForm key={product.id} categories={categories} product={product} />
    </Page>
  );
}
