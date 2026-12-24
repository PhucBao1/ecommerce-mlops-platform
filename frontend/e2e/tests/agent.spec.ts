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

/** Bật chế độ 4 với một hạn mức; tạo địa chỉ nếu tài khoản chưa có. */
async function panelWithLimit(page: Page, dollars: string) {
  await page.request.post("/api/me/addresses", { data: { label: "Nhà", full_name: "Người Mua Thử", phone: "0900000000", line: "1 Đường Thử Nghiệm", province: "Hà Nội" } });
  await page.getByRole("button", { name: "Hỏi trợ lý" }).click();
  await panel(page).getByRole("button", { name: "Cuộc mới" }).click();
  await panel(page).getByRole("button", { name: /Trợ lý được phép/ }).click();
  await panel(page).getByRole("radio", { name: /Mua trong hạn mức/ }).click();
  await panel(page).getByLabel(/Tối đa mỗi đơn/).fill(dollars);
  await panel(page).getByRole("button", { name: "Cho phép mua trong hạn mức" }).click();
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

  test("US-2.5 AC1 AC3, US-2.6, US-2.7 AC1 AC2: mua trong hạn mức, được báo, hủy từ thông báo, dừng quyền mua", async ({ page }) => {
    await panelWithLimit(page, "20");
    const limit = panel(page).getByRole("region", { name: "Hạn mức mua" });
    await expect(limit).toContainText("Còn 1 đơn");
    await ask(page, "mua tai nghe giúp mình");
    const card = panel(page).getByRole("region", { name: "Đặt đơn thay bạn" });
    await expect(card).toContainText("Đã xong");
    await expect(limit).toContainText("Không còn hạn mức nào");

    await page.getByRole("button", { name: /^Thông báo, [1-9]/ }).click({ timeout: 10_000 }); // AC1: < 10 giây
    const notice = page.getByRole("region", { name: "Thông báo" }).getByRole("listitem").filter({ hasText: "Trợ lý đã đặt đơn thay bạn" }).first();
    await notice.getByRole("button", { name: "Hủy đơn" }).click();
    await notice.getByRole("button", { name: "Hủy đơn" }).click();
    await expect(notice.getByRole("button", { name: "Hủy đơn" })).toHaveCount(0);
    await page.keyboard.press("Escape");
    await card.getByRole("link", { name: "Xem đơn" }).click();
    await expect(headline(page)).toHaveText("Đơn đã hủy");
    await expect(page.getByText("Trợ lý đặt thay bạn")).toBeVisible();

    await limit.getByRole("button", { name: "Dừng quyền mua" }).click();
    await expect(panel(page).getByRole("button", { name: "Trợ lý được phép: Chỉ tư vấn" })).toBeVisible();
  });

  test("US-2.8 AC1: link trong thông báo mở đúng thẻ đang chờ duyệt", async ({ page }) => {
    await openPanel(page, "Làm theo lời bạn");
    await ask(page, "thêm một cái vào giỏ");
    const approve = panel(page).getByRole("region", { name: "Thêm vào giỏ" }).getByRole("button", { name: "Duyệt" });
    await expect(approve).toBeVisible();
    const id = await page.evaluate(() => localStorage.getItem("ecom.agent.conversation"));
    await page.evaluate(() => localStorage.clear());
    await page.goto(`/?assistant=${id}`);
    await approve.click();
    await expect(cartCount(page, 1)).toBeVisible();
    await expect(page).toHaveURL(/shop\.localhost\/$/);
  });

  test("US-2.7 AC3: không có tùy chọn tắt báo đơn do trợ lý đặt", async ({ page }) => {
    await page.goto("/account");
    const section = page.getByRole("region", { name: "Thông báo", exact: true });
    await expect(section.getByRole("checkbox").first()).toBeVisible();
    await expect(section.getByRole("checkbox", { name: /trợ lý.*đặt đơn/i })).toHaveCount(0);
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
