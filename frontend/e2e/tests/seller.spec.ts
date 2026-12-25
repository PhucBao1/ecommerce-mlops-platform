import { expect, test, type Page } from "@playwright/test";

import { fillAddress, fillLogin, headline } from "./shop";

const SELLER = "http://seller.localhost";
const NAME = `Ecom E2E Cable ${Date.now()}`;

async function sellerPage(page: Page, path = "/") {
  await page.goto(SELLER + path);
  if (/auth\.localhost/.test(page.url()) || /\/login/.test(page.url())) await fillLogin(page, "seller1");
  await page.waitForURL(new RegExp(`seller\\.localhost${path.replace(/[?]/g, "\\?")}`));
}

/** Vòng đời một món hàng, từ lúc đăng tới lúc người bán rút được tiền. */
test("US-3.1, 3.4, 3.6, 3.7, 3.13: đăng hàng, bán, gửi, nhận tiền", async ({ browser }) => {
  test.setTimeout(420_000);
  const seller = await (await browser.newContext()).newPage();
  const buyer = await (await browser.newContext()).newPage();

  await sellerPage(seller, "/products/new");
  await seller.getByLabel("Tên sản phẩm").fill(NAME);
  await seller.getByLabel("Danh mục").selectOption({ index: 5 });
  await seller.getByLabel("Giá bán (USD)").fill("20");
  await seller.getByLabel("Điểm nổi bật").fill("Braided\nUSB-C");
  await seller.getByRole("button", { name: "Lưu bản nháp" }).click();
  await seller.waitForURL(/\/products\/prd_/);
  const id = seller.url().split("/").pop()!;
  expect((await buyer.goto(`http://shop.localhost/p/${id}`))!.status()).toBe(404); // nháp: khách chưa thấy
  await seller.getByRole("button", { name: "Đăng bán" }).click();
  await expect(seller.getByText("Đang bán, giá $20.00")).toBeVisible();

  // US-3.6: đổi quá 50% bị chặn; đổi nhầm thì hoàn tác
  await seller.getByLabel("Giá bán (USD)").fill("2");
  await seller.getByRole("button", { name: "Đổi giá" }).click();
  await expect(seller.getByText("từ $10.00 tới $30.00")).toBeVisible();
  await seller.getByLabel("Giá bán (USD)").fill("12.50");
  await seller.getByRole("button", { name: "Đổi giá" }).click();
  await expect(seller.getByText("Đang bán, giá $12.50")).toBeVisible();
  await sellerPage(seller, `/changes?product_id=${id}`);
  await seller.getByRole("button", { name: /^Hoàn tác: Đổi giá/ }).click();
  await expect(seller.getByText("Giá: $12.50 → $20.00")).toBeVisible();

  // US-3.4
  await sellerPage(seller, `/stock?q=${encodeURIComponent(NAME)}`);
  await seller.getByLabel(`Số lượng, ${NAME}`).fill("20");
  await seller.getByRole("button", { name: `Lưu tồn kho, ${NAME}` }).click();
  await expect(seller.getByText("+20").first()).toBeVisible();

  await buyer.goto(`http://shop.localhost/login?callbackUrl=/p/${id}`);
  await fillLogin(buyer);
  await buyer.waitForURL(new RegExp(`/p/${id}`));
  await expect(headline(buyer)).toHaveText(NAME);
  await buyer.getByRole("button", { name: "Thêm vào giỏ" }).click();
  await expect(buyer.getByText("Đã thêm vào giỏ.")).toBeVisible();
  await buyer.goto("http://shop.localhost/cart");
  await buyer.goto("http://shop.localhost/checkout");
  await fillAddress(buyer);
  await buyer.getByLabel(/khi nhận hàng/).check();
  await buyer.getByRole("button", { name: "Đặt hàng" }).click();
  await expect(headline(buyer)).toHaveText("Đặt hàng thành công");
  const order = buyer.url().split("/").pop()!.split("?")[0]!;

  // US-3.7: người bán thấy tên và địa chỉ, không thấy số điện thoại
  await sellerPage(seller, `/orders/${order}`);
  await expect(seller.getByText("Người Mua Thử")).toBeVisible();
  await expect(seller.getByText(/090/)).toHaveCount(0);
  await seller.getByRole("button", { name: "Đã gửi" }).click();
  await expect(seller.getByText(/bạn gửi lúc/)).toBeVisible();
  await sellerPage(seller, "/revenue");
  await expect(seller.getByRole("row", { name: new RegExp(order.slice(4, 12), "i") })).toContainText("Đang giữ");

  // US-3.13: vận chuyển giả lập giao sau khoảng 2 phút, khách xác nhận thì shop nhận tiền trừ phí 5%
  await expect(async () => {
    await buyer.reload();
    await expect(buyer.getByRole("button", { name: "Đã nhận được hàng" })).toBeVisible({ timeout: 2000 });
  }).toPass({ timeout: 300_000, intervals: [10_000] });
  await buyer.getByRole("button", { name: "Đã nhận được hàng" }).click();
  await expect(headline(buyer)).toHaveText("Đơn đã hoàn thành");
  await expect(async () => {
    await seller.reload();
    await expect(seller.getByRole("row", { name: new RegExp(order.slice(4, 12), "i") })).toContainText("$19.00", { timeout: 2000 });
  }).toPass({ timeout: 60_000, intervals: [3000] });
  await seller.getByLabel("Số tiền muốn rút (USD)").fill("1");
  await seller.getByRole("button", { name: "Rút $1.00" }).click();
  await expect(seller.getByRole("table", { name: "Các lần rút tiền" }).getByText("$1.00").first()).toBeVisible();

  // Dọn: hàng thử không nằm lại trên sàn
  await sellerPage(seller, `/products/${id}`);
  await seller.getByRole("button", { name: "Ẩn sản phẩm" }).click();
  await seller.getByRole("button", { name: "Ẩn sản phẩm" }).click();
  await expect(seller.getByText(/^Đã ẩn/)).toBeVisible();
});
