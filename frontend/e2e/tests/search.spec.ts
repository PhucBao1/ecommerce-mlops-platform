import { expect, test } from "@playwright/test";

const results = "Kết quả";

test("US-1.2 AC1: hiểu giá trong câu gõ, bộ lọc hiện đúng", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("combobox", { name: "Tìm sản phẩm" }).fill("tai nghe dưới 50 đô");
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Giá đến")).toHaveValue("50");
  const prices = await page.getByRole("region", { name: results }).getByText(/^\$[\d.,]+$/).allTextContents();
  expect(prices.length).toBeGreaterThan(5);
  for (const p of prices) expect(Number(p.replace(/[$,]/g, ""))).toBeLessThanOrEqual(50);
});

test("US-1.3 AC1: lọc đổi URL, Back về đúng trạng thái", async ({ page }) => {
  await page.goto("/search?q=headphones");
  const filters = page.getByRole("form", { name: "Bộ lọc" });
  const brand = filters.getByRole("group", { name: "Thương hiệu" }).getByRole("checkbox").first();
  const name = await brand.getAttribute("value");
  await brand.check();
  await filters.getByRole("button", { name: "Áp dụng" }).click();
  await expect(page).toHaveURL((url) => url.searchParams.get("brand") === name);
  await expect(filters.getByRole("checkbox", { name: new RegExp(name!) })).toBeChecked();
  await page.goBack();
  await expect(page).toHaveURL((url) => !url.searchParams.has("brand"));
  await expect(filters.getByRole("group", { name: "Thương hiệu" }).getByRole("checkbox").first()).not.toBeChecked();
});

test("US-1.3 AC2: không có kết quả thì gợi ý truy vấn khác", async ({ page }) => {
  await page.goto("/search?q=xyzzy");
  await expect(page.getByText("Không có sản phẩm nào khớp.")).toBeVisible();
  await page.getByRole("region", { name: results }).getByRole("link").first().click();
  await expect(page.getByText("Không có sản phẩm nào khớp.")).toHaveCount(0);
});

test("US-1.3 AC3: gợi ý khi gõ, chọn bằng bàn phím", async ({ page }) => {
  await page.goto("/");
  const box = page.getByRole("combobox", { name: "Tìm sản phẩm" });
  await box.pressSequentially("tai ng");
  const options = page.getByRole("option");
  await expect(options.first()).toBeVisible();
  expect(await options.count()).toBeLessThanOrEqual(8);
  const text = await options.first().locator("span").first().textContent();
  await box.press("ArrowDown");
  await box.press("Enter");
  await expect(page).toHaveURL((url) => url.searchParams.get("q") === text);
});
