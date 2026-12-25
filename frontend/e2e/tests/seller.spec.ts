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
test("US-3.1, 3.4, 3.6, 3.7, 3.9, 3.13–3.15: đăng hàng, bán có mã, gửi, trả một món, nhận tiền", async ({ browser }) => {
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

  // US-3.9
  const code = `E2E${Date.now().toString(36)}`.toUpperCase();
  await sellerPage(seller, "/coupons");
  await seller.getByLabel("Mã", { exact: true }).fill(code);
  await seller.getByLabel("Giảm (%)").fill("10");
  await seller.getByRole("button", { name: "Tạo mã" }).click();
  await expect(seller.getByRole("row", { name: new RegExp(code) })).toContainText("0/100");

  await buyer.goto(`http://shop.localhost/login?callbackUrl=/p/${id}`);
  await fillLogin(buyer);
  await buyer.waitForURL(new RegExp(`/p/${id}`));
  await expect(headline(buyer)).toHaveText(NAME);
  for (let i = 0; i < 2; i++) {
    const added = buyer.waitForResponse((r) => r.url().includes("/api/cart") && r.request().method() === "POST");
    await buyer.getByRole("button", { name: "Thêm vào giỏ" }).click();
    expect((await added).status()).toBe(200);
  }
  await buyer.goto("http://shop.localhost/cart");
  await buyer.goto("http://shop.localhost/checkout");
  await fillAddress(buyer);
  await buyer.getByLabel(/khi nhận hàng/).check();
  await buyer.getByLabel("Mã giảm giá").fill("KHONGCO");
  await buyer.getByRole("button", { name: "Áp dụng" }).click();
  await expect(buyer.getByText("Không có mã này")).toBeVisible();
  await buyer.getByLabel("Mã giảm giá").fill(code);
  await buyer.getByRole("button", { name: "Áp dụng" }).click();
  await expect(buyer.getByText("$36.00")).toBeVisible();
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

  // US-3.14, US-3.15: trả một trong hai cái, hoàn đúng giá đã giảm
  await buyer.getByRole("button", { name: "Trả hàng / Hoàn tiền" }).click();
  await buyer.getByLabel(`Số lượng trả, ${NAME}`).selectOption("1");
  await buyer.getByLabel("Lý do").selectOption("defective");
  await buyer.getByRole("button", { name: "Gửi yêu cầu" }).click();
  await expect(buyer.getByText("Hoàn $18.00")).toBeVisible();
  await expect(buyer.getByRole("button", { name: "Đã nhận được hàng" })).toHaveCount(0); // US-3.13 AC2
  await sellerPage(seller, "/returns");
  const request = seller.getByRole("listitem").filter({ hasText: NAME });
  await request.getByRole("button", { name: "Đồng ý trả hàng" }).click();
  await expect(request).toContainText("Chờ khách gửi hàng");
  await buyer.reload();
  await buyer.getByRole("button", { name: "Tôi đã gửi hàng" }).click();
  await expect(buyer.getByText("Hàng đang về shop")).toBeVisible();
  await seller.reload();
  await request.getByRole("button", { name: "Đã nhận, còn bán được" }).click();
  await expect(async () => {
    await buyer.reload();
    await expect(buyer.locator("#returns").getByText("Đã hoàn tiền")).toBeVisible({ timeout: 2000 });
  }).toPass({ timeout: 60_000, intervals: [3000] });
  await sellerPage(seller, `/stock?q=${encodeURIComponent(NAME)}`);
  await expect(seller.getByRole("row", { name: new RegExp(NAME) }).first()).toContainText("19");

  await buyer.getByRole("button", { name: "Đã nhận được hàng" }).click();
  await expect(headline(buyer)).toHaveText("Đơn đã hoàn thành");
  await sellerPage(seller, "/revenue");
  await expect(async () => {
    await seller.reload();
    await expect(seller.getByRole("row", { name: new RegExp(order.slice(4, 12), "i") })).toContainText("$17.10", { timeout: 2000 });
  }).toPass({ timeout: 60_000, intervals: [3000] });
  await seller.getByLabel("Số tiền muốn rút (USD)").fill("1");
  await seller.getByRole("button", { name: "Rút $1.00" }).click();
  await expect(seller.getByRole("table", { name: "Các lần rút tiền" }).getByText("$1.00").first()).toBeVisible();

  // Dọn: hàng thử và mã thử không nằm lại trên sàn
  await sellerPage(seller, "/coupons");
  await expect(seller.getByRole("row", { name: new RegExp(code) })).toContainText("1/100");
  await seller.getByRole("button", { name: `Dừng mã ${code}` }).click();
  await seller.getByRole("button", { name: "Dừng mã", exact: true }).click();
  await expect(seller.getByRole("row", { name: new RegExp(code) })).toContainText("Đã kết thúc");
  await sellerPage(seller, `/products/${id}`);
  await seller.getByRole("button", { name: "Ẩn sản phẩm" }).click();
  await seller.getByRole("button", { name: "Ẩn sản phẩm" }).click();
  await expect(seller.getByText(/^Đã ẩn/)).toBeVisible();
});
