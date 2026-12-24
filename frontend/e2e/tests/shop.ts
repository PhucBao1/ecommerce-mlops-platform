import { expect, type Page } from "@playwright/test";

const PASSWORD = process.env.KC_DEV_USER_PASSWORD;

/** Điền form Keycloak bằng user mẫu của realm dev; mật khẩu lấy từ file env, không ghi ở đây. */
export async function fillLogin(page: Page, user = "buyer1") {
  if (!PASSWORD) throw new Error("Thiếu KC_DEV_USER_PASSWORD (chạy qua `make e2e`)");
  await page.waitForURL(/auth\.localhost/);
  await page.locator("#username").fill(user);
  await page.locator("#password").fill(PASSWORD);
  await page.locator("#kc-login").click();
}

export async function login(page: Page, user?: string) {
  await page.goto("/login?callbackUrl=/cart");
  await fillLogin(page, user);
  await page.waitForURL(/shop\.localhost\/cart/);
}

export async function emptyCart(page: Page) {
  await page.goto("/cart");
  const remove = page.getByRole("button", { name: /^Xóa/ });
  for (let left = await remove.count(); left > 0; left--) {
    await remove.first().click();
    await expect(remove).toHaveCount(left - 1);
  }
}

/** Tìm, mở sản phẩm còn hàng thứ `nth`, thêm vào giỏ. Trả tên sản phẩm. */
export async function addFromSearch(page: Page, query: string, nth = 0): Promise<string> {
  await page.goto(`/search?q=${encodeURIComponent(query)}&in_stock=1`);
  await page.getByRole("region", { name: "Kết quả" }).getByRole("link").nth(nth).click();
  await page.waitForURL(/\/p\//);
  const title = (await page.getByRole("heading", { level: 1 }).textContent())!;
  await page.getByRole("button", { name: "Thêm vào giỏ" }).click();
  await expect(page.getByText("Đã thêm vào giỏ.")).toBeVisible();
  return title;
}

export async function fillAddress(page: Page) {
  await page.getByLabel("Họ và tên").fill("Người Mua Thử");
  await page.getByLabel("Số điện thoại").fill("090 000 0000");
  await page.getByLabel(/^Địa chỉ/).fill("1 Đường Thử Nghiệm, Phường Mẫu");
  await page.getByLabel("Tỉnh/thành phố").fill("Hà Nội");
}

/** Đặt hàng và chờ trang của cổng thanh toán giả lập. */
export async function placeOnlineOrder(page: Page) {
  await page.goto("/checkout");
  await fillAddress(page);
  await page.getByRole("button", { name: "Đặt hàng" }).click();
  await page.waitForURL(/pay\.localhost\/pay\//);
  await expect(page.getByText("Môi trường thử nghiệm — không trừ tiền thật")).toBeVisible();
}

export const headline = (page: Page) => page.getByRole("heading", { level: 1 });
