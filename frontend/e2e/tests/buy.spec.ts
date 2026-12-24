import { expect, test } from "@playwright/test";

import { addFromSearch, emptyCart, fillAddress, fillLogin, headline, login, placeOnlineOrder } from "./shop";

test("US-1.6 AC1, US-1.7 AC1 AC2 AC4, US-1.10 AC3: khách thêm giỏ, đăng nhập, mua thành công", async ({ page, browser }) => {
  // Dọn giỏ tài khoản bằng phiên khác, để giỏ khách được gộp vào giỏ rỗng
  const other = await browser.newPage({ baseURL: "http://shop.localhost" });
  await login(other);
  await emptyCart(other);
  await other.close();

  // Lô event gửi lúc rời trang (sendBeacon) không hiện ở page.on("request"): ghi lại ngay trong trang
  await page.addInitScript(() => {
    navigator.sendBeacon = () => false; // tracker chuyển sang fetch
    const original = window.fetch;
    window.fetch = (input, init) => {
      if (input === "/api/track") localStorage.setItem("e2e", (localStorage.getItem("e2e") ?? "") + String(init?.body));
      return original(input, init);
    };
  });
  const first = await addFromSearch(page, "tai nghe không dây");
  const second = await addFromSearch(page, "đèn ngủ");
  await page.getByRole("link", { name: /Giỏ hàng, 2/ }).click();
  await page.getByRole("link", { name: "Thanh toán" }).click();
  await fillLogin(page); // chưa đăng nhập → Keycloak → quay lại checkout
  await page.waitForURL(/\/checkout/);
  const review = page.getByRole("region", { name: /Xem lại đơn/ });
  await expect(review).toContainText(first);
  await expect(review).toContainText(second);

  // AC2: sai một trường, các trường khác giữ nguyên
  await fillAddress(page);
  await page.getByLabel("Số điện thoại").fill("123");
  await page.getByRole("button", { name: "Đặt hàng" }).click();
  await expect(page.getByText("Số điện thoại gồm 8–15 chữ số")).toBeVisible();
  await expect(page.getByLabel("Tỉnh/thành phố")).toHaveValue("Hà Nội");
  await page.getByLabel("Số điện thoại").fill("0900000000");
  await page.getByRole("button", { name: "Đặt hàng" }).click();

  await page.waitForURL(/pay\.localhost/);
  await expect(page.getByText("Môi trường thử nghiệm — không trừ tiền thật")).toBeVisible();
  await page.getByRole("button", { name: "Thanh toán thành công" }).click();
  await page.waitForURL(/\/orders\/ord_/);
  await expect(headline(page)).toHaveText("Đặt hàng thành công");
  await expect(page.getByRole("link", { name: /Giỏ hàng, 0/ })).toBeVisible();

  const tracked = await page.evaluate(() => localStorage.getItem("e2e"));
  for (const name of ["track.search.submitted.v1", "track.search_result.clicked.v1", "track.product.viewed.v1",
                      "track.cart_item.added.v1", "track.checkout.started.v1"]) {
    expect(tracked, name).toContain(name);
  }
});

test("US-1.10 AC1: thanh toán thất bại rồi thanh toán lại", async ({ page }) => {
  await login(page);
  await emptyCart(page);
  const title = await addFromSearch(page, "ốp lưng", 1);
  await placeOnlineOrder(page);
  await page.getByRole("button", { name: "Thanh toán thất bại" }).click();
  await expect(headline(page)).toHaveText("Đơn đã hủy");
  await expect(page.getByText("Thanh toán không thành công.")).toBeVisible();
  await page.getByRole("button", { name: "Thanh toán lại" }).click();
  await page.waitForURL(/\/checkout/);
  await expect(page.getByRole("region", { name: /Xem lại đơn/ })).toContainText(title);
});

test("US-1.9 AC1: bấm Đặt hàng hai lần chỉ có một đơn", async ({ page }) => {
  await login(page);
  await emptyCart(page);
  await addFromSearch(page, "chuột không dây");
  await page.goto("/checkout");
  await fillAddress(page);
  // Gửi hai request cùng khóa như khi mạng chập chờn, không chỉ dựa vào nút bị khóa
  let responses: { order_id: string }[] = [];
  await page.route("**/api/checkout", async (route) => {
    const twice = await Promise.all([route.fetch(), route.fetch()]);
    responses = await Promise.all(twice.map((r) => r.json()));
    await route.fulfill({ response: twice[0]! });
  });
  await page.getByRole("button", { name: "Đặt hàng" }).click();
  await page.waitForURL(/pay\.localhost/);
  expect(responses).toHaveLength(2);
  expect(responses[0]!.order_id).toBe(responses[1]!.order_id);
  await page.getByRole("button", { name: "Thanh toán thành công" }).click();
  await expect(headline(page)).toHaveText("Đặt hàng thành công");
});

test("US-1.11 AC2: hủy đơn đã trả tiền thì được hoàn", async ({ page }) => {
  await login(page);
  await emptyCart(page);
  await addFromSearch(page, "cáp hdmi");
  await placeOnlineOrder(page);
  await page.getByRole("button", { name: "Thanh toán thành công" }).click();
  await expect(headline(page)).toHaveText("Đặt hàng thành công");
  await page.getByRole("button", { name: "Hủy đơn" }).click();
  await page.getByRole("group", { name: "Xác nhận hủy đơn" }).getByRole("button", { name: "Hủy đơn" }).click();
  await expect(headline(page)).toHaveText("Đơn đã hủy");
  await expect(page.getByText("Đã hoàn tiền (giả lập).")).toBeVisible();
});

test("Thanh toán khi nhận hàng, đơn nằm trong Đơn của tôi", async ({ page }) => {
  await login(page);
  await emptyCart(page);
  const title = await addFromSearch(page, "gối ngủ");
  await page.goto("/checkout");
  await fillAddress(page);
  await page.getByLabel(/Thanh toán khi nhận hàng/).check();
  await page.getByRole("button", { name: "Đặt hàng" }).click();
  await page.waitForURL(/\/orders\/ord_/);
  await expect(headline(page)).toHaveText("Đặt hàng thành công");
  await page.getByRole("link", { name: "Đơn hàng", exact: true }).click();
  await expect(page.getByRole("main").getByRole("listitem").first()).toContainText(title);
});

test("US-1.11 AC1: không mở được đơn lạ", async ({ page }) => {
  await login(page);
  await page.goto("/orders/ord_00000000000000000000000000000000");
  await expect(headline(page)).toHaveText("Không tìm thấy trang này");
});
