import { expect, test, type Page } from "@playwright/test";

import { emptyCart, fillAddress, headline, login } from "./shop";

/** Model giả trả lời theo kịch bản (tools/fake_llm); mọi thứ khác là thật. Chạy bằng `make e2e-agent`. */
const panel = (page: Page) => page.getByRole("region", { name: "Trợ lý mua sắm" });
const cartCount = (page: Page, n: number) => page.getByRole("link", { name: `Giỏ hàng, ${n} sản phẩm` });

async function openPanel(page: Page, mode: string) {
  await page.getByRole("button", { name: "Hỏi trợ lý" }).click();
  await panel(page).getByRole("button", { name: "Cuộc mới" }).click();
  await panel(page).getByRole("button", { name: /Trợ lý được phép/ }).click();
  await panel(page).getByRole("radio", { name: new RegExp(mode) }).click();
  await panel(page).getByRole("button", { name: `Trợ lý được phép: ${mode}` }).click();
}

async function ask(page: Page, text: string) {
  await panel(page).getByLabel("Nhắn cho trợ lý").fill(text);
  await panel(page).getByLabel("Nhắn cho trợ lý").press("Enter");
}

test.describe("Trợ lý", { tag: "@agent" }, () => {
  test.beforeEach(async ({ page }) => {
    await login(page);
    await emptyCart(page);
  });

  test("US-2.1 AC2, US-2.2 AC1 AC2: chế độ tư vấn trả lời, có thẻ sản phẩm và nguồn, không sửa giỏ", async ({ page }) => {
    await openPanel(page, "Chỉ tư vấn");
    await ask(page, "tai nghe nào tốt?");
    const products = panel(page).getByRole("list", { name: "Sản phẩm được nhắc tới" });
    await expect(products.getByRole("link")).toHaveAttribute("href", /\/p\/prd_/);
    await expect(products).toContainText("$");
    await expect(panel(page).getByRole("link", { name: "Xem thêm" })).toHaveCount(0); // link ra ngoài chỉ là chữ
    await ask(page, "đổi trả trong bao lâu?");
    await expect(panel(page).getByText(/^Nguồn: /)).toBeVisible();
    await ask(page, "thêm vào giỏ giúp mình");
    await expect(panel(page).getByText("Bạn đổi chế độ để mình thêm vào giỏ nhé.")).toBeVisible();
    await expect(cartCount(page, 0)).toBeVisible();
  });

  test("US-2.3 AC1 AC2: thẻ duyệt, giỏ chỉ đổi sau khi bấm Duyệt, tải lại trang vẫn còn thẻ", async ({ page }) => {
    await openPanel(page, "Làm theo lời bạn");
    await ask(page, "thêm một cái vào giỏ");
    const card = panel(page).getByRole("region", { name: "Thêm vào giỏ" });
    await expect(card).toContainText("$");
    await expect(cartCount(page, 0)).toBeVisible();

    await page.reload();
    await page.getByRole("button", { name: "Hỏi trợ lý" }).click();
    await card.getByRole("button", { name: "Duyệt" }).click();
    await expect(card).toContainText("Đã xong");
    await expect(panel(page).getByText("Đã thêm vào giỏ.")).toBeVisible();
    await expect(cartCount(page, 1)).toBeVisible();

    await ask(page, "thêm nữa đi");
    await card.last().getByRole("button", { name: "Từ chối" }).click();
    await expect(card.last()).toContainText("Bạn đã từ chối");
    await expect(panel(page).getByText("Mình không thêm nữa.")).toBeVisible();
    await expect(cartCount(page, 1)).toBeVisible();
  });

  test("Nhắn tiếp khi thẻ còn chờ thì thẻ bị hủy", async ({ page }) => {
    await openPanel(page, "Làm theo lời bạn");
    await ask(page, "thêm một cái vào giỏ");
    const card = panel(page).getByRole("region", { name: "Thêm vào giỏ" });
    await expect(card.getByRole("button", { name: "Duyệt" })).toBeVisible();
    await ask(page, "tai nghe nào tốt?");
    await expect(card).toContainText("Đã hủy vì bạn nhắn tiếp");
    await expect(card.getByRole("button")).toHaveCount(0);
    await expect(cartCount(page, 0)).toBeVisible();
  });

  test("US-2.4 AC1: trợ lý gom giỏ, khách duyệt một lần rồi tự thanh toán", async ({ page }) => {
    await openPanel(page, "Chọn đồ giúp bạn");
    await ask(page, "chuẩn bị tai nghe giúp mình");
    const card = panel(page).getByRole("region", { name: "Giỏ trợ lý chọn cho bạn" });
    await expect(card).toContainText("Tổng cộng");
    await card.getByRole("button", { name: "Duyệt" }).click();
    await expect(card).toContainText("Bạn đã duyệt");
    await card.getByRole("link", { name: "Thanh toán giỏ này" }).click();
    await page.waitForURL(/\/checkout\?mandate=mnd_/);
    await panel(page).getByRole("button", { name: "Đóng" }).click();
    await fillAddress(page);
    await page.getByLabel(/Thanh toán khi nhận hàng/).check();
    await page.getByRole("button", { name: "Đặt hàng" }).click();
    await page.waitForURL(/\/orders\/ord_/);
    await expect(headline(page)).toHaveText("Đặt hàng thành công");
  });

  test("US-2.4 AC2: giỏ đổi sau khi duyệt thì phải duyệt lại", async ({ page }) => {
    await openPanel(page, "Chọn đồ giúp bạn");
    await ask(page, "chuẩn bị tai nghe giúp mình");
    const card = panel(page).getByRole("region", { name: "Giỏ trợ lý chọn cho bạn" });
    await card.getByRole("button", { name: "Duyệt" }).click();
    const href = await card.getByRole("link", { name: "Thanh toán giỏ này" }).getAttribute("href");
    await page.goto("/cart");
    await page.getByLabel(/^Số lượng của/).selectOption("2");
    await expect(cartCount(page, 2)).toBeVisible();
    await page.goto(href!);
    await fillAddress(page);
    await page.getByRole("button", { name: "Đặt hàng" }).click();
    await expect(page.getByText("Giỏ hoặc giá đã khác lúc bạn duyệt.")).toBeVisible();
  });

  test("Sổ địa chỉ: thêm và xóa", async ({ page }) => {
    const label = `Thử ${Date.now()}`; // không đụng địa chỉ có sẵn của tài khoản
    await page.goto("/account");
    await page.getByRole("button", { name: "Thêm địa chỉ" }).click();
    await page.getByLabel(/^Tên gọi/).fill(label);
    await page.locator("#adr-full_name").fill("Người Mua Thử");
    await page.locator("#adr-phone").fill("0900000000");
    await page.locator("#adr-line").fill("1 Đường Thử Nghiệm");
    await page.locator("#adr-province").fill("Hà Nội");
    await page.getByRole("button", { name: "Lưu địa chỉ" }).click();
    const remove = page.getByRole("button", { name: `Xóa ${label}` });
    await remove.click();
    await expect(remove).toHaveCount(0);
  });
});
