import { expect, test } from "@playwright/test";

import { fillLogin } from "./shop";

const SELLER = "http://seller.localhost";

/** Gọi LLM thật qua gateway (khoảng 0,0005 USD), nên chỉ chạy bằng `make e2e-llm`. */
test("@llm US-3.1, US-3.2: lưu nháp có gợi ý trong 30 giây, dùng, sửa, bỏ qua", async ({ page }, info) => {
  test.setTimeout(180_000);
  await page.goto(`${SELLER}/products/new`);
  await fillLogin(page, "seller1");
  await page.waitForURL(/products\/new/);
  const category = page.getByLabel("Danh mục");
  const option = await category.locator("option").filter({ hasText: /Headphones & Earbuds$/ }).first().getAttribute("value");
  await page.getByLabel("Tên sản phẩm").fill("Ecom E2E Bluetooth Earbuds, Black");
  await category.selectOption(option);
  await page.getByLabel("Giá bán (USD)").fill("20");
  await page.getByLabel("Điểm nổi bật").fill("Wireless in-ear earbuds with Bluetooth 5.3\nColor: Black\nFull charge in 1.5 hours");
  await page.getByRole("button", { name: "Lưu bản nháp" }).click();
  await page.waitForURL(/\/products\/prd_/);
  const url = page.url();

  // AC1
  const started = Date.now();
  const panel = page.getByRole("region", { name: "Gợi ý thuộc tính" });
  await expect(panel.getByText("Đề xuất bởi AI").first()).toBeVisible({ timeout: 30_000 });
  info.annotations.push({ type: "gợi ý sau (ms)", description: String(Date.now() - started) });
  console.log("gợi ý sau", Date.now() - started, "ms");
  await expect(panel.getByRole("listitem").filter({ hasText: "Màu sắc" })).toContainText("Black");
  await expect(panel.getByText(/Độ tin cậy \d+%/).first()).toBeVisible();
  // AC2: nội dung không nói gì về đầu cắm
  await expect(panel.getByText("Đầu cắm:")).toHaveCount(0);
  await page.screenshot({ path: info.outputPath("suggestions.png"), fullPage: true });

  await panel.getByRole("button", { name: /^Dùng Kiểu đeo/ }).click();
  await panel.getByRole("button", { name: /^Dùng Màu sắc/ }).click();
  await panel.getByRole("button", { name: /^Bỏ qua Thời gian sạc/ }).click();
  await expect(panel.getByText("Thời gian sạc:")).toHaveCount(0);
  await page.getByLabel("Giá trị thuộc tính 2").fill("Midnight Black"); // AC3
  await page.getByRole("button", { name: "Lưu thay đổi" }).click();
  await expect(page.getByText("Đã lưu.")).toBeVisible();
  await expect(panel.getByText("Kiểu đeo:")).toHaveCount(0, { timeout: 30_000 });
  await expect(panel.getByText("Kết nối:")).toBeVisible();

  await page.goto(`${SELLER}/quality`);
  const row = page.getByRole("row", { name: /Ecom E2E Bluetooth Earbuds/ }).first();
  await expect(row).toContainText("Kết nối");
  await page.screenshot({ path: info.outputPath("quality.png"), fullPage: true });

  await page.goto(url);
  await page.getByRole("button", { name: "Đăng bán" }).click();
  await page.getByRole("button", { name: "Ẩn sản phẩm" }).click();
  await page.getByRole("button", { name: "Ẩn sản phẩm" }).click();
  await expect(page.getByText("Đã ẩn, giá")).toBeVisible();
});
