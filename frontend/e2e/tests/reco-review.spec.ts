import { execFileSync } from "node:child_process";

import { expect, test, type Page } from "@playwright/test";

import { addFromSearch, emptyCart, fillAddress, headline, login } from "./shop";

/** Giao hàng giả lập là việc của ops: lấy token ops ở client chỉ dùng cho máy dev. */
async function deliver(page: Page, orderId: string) {
  const token = await page.request.post("http://auth.localhost/realms/ecom/protocol/openid-connect/token", {
    form: { grant_type: "password", client_id: "dev-cli", username: "ops1", password: process.env.KC_DEV_USER_PASSWORD! },
  });
  expect(token.ok()).toBe(true);
  // cart-order không mở ra ngoài mạng compose, nên gọi từ trong container; token đi qua stdin
  const script = `
import sys, urllib.request
token, order = sys.stdin.read().split()
for step in ("ship", "deliver"):
    r = urllib.request.Request(f"http://localhost:8000/v1/orders/{order}:{step}", method="POST", headers={"Authorization": f"Bearer {token}"})
    urllib.request.urlopen(r)
`;
  const { access_token } = (await token.json()) as { access_token: string };
  execFileSync("docker", ["exec", "-i", "cart-order", "python", "-c", script], { input: `${access_token} ${orderId}` });
}

const block = (page: Page, name: string | RegExp) => page.getByRole("region", { name });

test("US-1.5 AC1 AC2: xem sản phẩm rồi trang chủ gợi ý theo đó; khách mới thấy hàng thịnh hành", async ({ page }) => {
  await page.goto("/");
  const home = block(page, "Gợi ý cho bạn");
  await expect(home.getByRole("heading")).toHaveText("Đang được mua nhiều");
  await page.goto(`/search?q=${encodeURIComponent("tai nghe không dây")}&in_stock=1`);
  await page.getByRole("region", { name: "Kết quả" }).getByRole("link").first().click();
  await page.waitForURL(/\/p\//);
  const viewed = page.url().match(/prd_[a-z0-9]+/)![0];
  await expect(block(page, "Sản phẩm tương tự").getByRole("link").first()).toBeVisible();
  // Lượt xem đi qua tracking → Kafka → service gợi ý
  await expect(async () => {
    await page.goto("/");
    await expect(home.getByRole("heading")).toHaveText("Gợi ý cho bạn", { timeout: 1000 });
  }).toPass({ timeout: 30_000 });
  const links = home.getByRole("link");
  expect(await links.count()).toBeGreaterThanOrEqual(8);
  for (const link of await links.all()) expect(await link.getAttribute("href")).not.toContain(viewed);
  await expect(home.getByText(/^Vì bạn quan tâm/).first()).toBeVisible();
});

test("US-1.5 AC2: tắt cá nhân hóa thì trang chủ chỉ có hàng thịnh hành", async ({ page }) => {
  await login(page);
  const toggle = page.getByLabel(/Gợi ý theo sở thích/);
  const set = async (on: boolean) => {
    await page.goto("/account");
    await toggle.setChecked(on);
    await page.getByRole("button", { name: "Lưu" }).click();
    await expect(page.getByText("Đã lưu")).toBeVisible();
  };
  await set(false);
  await page.goto("/");
  await expect(block(page, "Gợi ý cho bạn").getByRole("heading")).toHaveText("Đang được mua nhiều");
  await set(true);
});

test("Lượt hiển thị và lượt bấm gợi ý được ghi nhận", async ({ page }) => {
  await page.addInitScript(() => {
    navigator.sendBeacon = () => false;
    const original = window.fetch;
    window.fetch = (input, init) => {
      if (input === "/api/track") localStorage.setItem("e2e", (localStorage.getItem("e2e") ?? "") + String(init?.body));
      return original(input, init);
    };
  });
  await page.goto("/");
  const first = block(page, "Gợi ý cho bạn").getByRole("link").first();
  await first.scrollIntoViewIfNeeded();
  await first.click();
  await page.waitForURL(/source=reco/);
  await expect.poll(() => page.evaluate(() => localStorage.getItem("e2e")), { timeout: 10_000 }).toContain("track.recommendation.clicked.v1");
  expect(await page.evaluate(() => localStorage.getItem("e2e"))).toContain("track.recommendation.impressed.v1");
});

test("US-1.12 AC1, US-1.4 AC2: nhận hàng rồi viết đánh giá, trang sản phẩm có nhãn đã mua", async ({ page }) => {
  await login(page);
  await emptyCart(page);
  const title = await addFromSearch(page, "bàn chải");
  const product = page.url().match(/\/p\/(prd_[a-z0-9]+)/)![1];
  await page.goto("/checkout");
  await fillAddress(page);
  await page.getByLabel(/Thanh toán khi nhận hàng/).check();
  await page.getByRole("button", { name: "Đặt hàng" }).click();
  await page.waitForURL(/\/orders\/ord_/);
  await expect(headline(page)).toHaveText("Đặt hàng thành công");
  await expect(page.getByRole("button", { name: /Viết đánh giá/ })).toHaveCount(0); // chưa nhận hàng

  await deliver(page, page.url().match(/ord_[0-9a-f]+/)![0]);
  await page.reload();
  await page.getByRole("button", { name: `Viết đánh giá cho ${title}` }).click();
  await page.getByRole("button", { name: "Gửi đánh giá" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "chọn số sao" })).toBeVisible();
  await page.getByRole("radio", { name: /^5 sao/ }).check({ force: true });
  const text = `Dùng tốt, giao nhanh, rất hài lòng ${Date.now().toString(36)}`;
  await page.getByLabel("Nhận xét").fill(text);
  await page.getByRole("button", { name: "Gửi đánh giá" }).click();
  await expect(page.getByText("Bạn đã đánh giá 5 sao")).toBeVisible();

  // Sắp xếp theo hữu ích nên review mới không chắc ở trang đầu: lật tới khi thấy
  await page.goto(`/p/${product}?stars=5`);
  const reviews = page.getByRole("region", { name: "Đánh giá" });
  const mine = reviews.getByRole("listitem").filter({ hasText: text });
  const more = reviews.getByRole("link", { name: "Xem tiếp" });
  for (let i = 0; i < 10 && (await mine.count()) === 0 && (await more.count()) > 0; i++) {
    const url = page.url();
    await more.click();
    await page.waitForURL((u) => u.toString() !== url);
    await expect(reviews.getByRole("listitem").first()).toBeVisible();
  }
  await expect(mine).toContainText("Đã mua hàng");
  await expect(mine).toContainText(/Khách hàng #/);
});
