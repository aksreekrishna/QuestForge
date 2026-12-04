import AxeBuilder from "@axe-core/playwright";
import { type Page, expect, test } from "@playwright/test";

const PASSWORD = "correct-horse-9";
async function register(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("Email").fill(`e2e+${Date.now()}${Math.floor(Math.random() * 1e6)}@example.com`);
  await page.getByLabel(/^Password/).fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("link", { name: "Forge" })).toHaveAttribute("aria-current", "page");
}
async function forge(page: Page, theme: string) {
  await page.getByLabel("Theme").fill(theme);
  await page.getByRole("button", { name: "Forge quest" }).click();
  await expect(page.getByRole("heading", { level: 2 }).first()).toBeVisible({ timeout: 20_000 });
  await expect(page).toHaveURL(/#\/library\/\d+/);
}

test("create, edit, version, generate code, trash and restore", async ({ page }) => {
  await register(page);
  await forge(page, "lighthouse keeper");
  await page.getByLabel("Title").fill("Edited by e2e");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Saved as a new version.")).toBeVisible();
  await page.getByRole("button", { name: "History" }).click();
  await expect(page.getByText(/^v2 ·/)).toBeVisible();
  await page.getByRole("button", { name: "Generate" }).click();
  await expect(page.getByRole("button", { name: "Copy" })).toBeVisible();
  await page.getByRole("button", { name: "Move to trash" }).click();
  await page.getByRole("button", { name: "Show trash" }).click();
  await page.getByRole("link", { name: /Edited by e2e/ }).click();
  await page.getByRole("button", { name: "Restore" }).click();
  await expect(page.getByText("Restored from trash.")).toBeVisible();
});

test("another account cannot open someone else's quest", async ({ page, browser }) => {
  await register(page);
  await forge(page, "private quest");
  const url = page.url();
  const other = await browser.newPage();
  await register(other);
  await other.goto(url);
  await expect(other.getByRole("alert")).toContainText("not found");
  await other.close();
});

test("keyboard users can skip to content and reach every nav link", async ({ page }) => {
  await register(page);
  await page.keyboard.press("Tab");
  await expect(page.locator(".skip")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("main")).toBeFocused();
  for (const name of ["Library", "Assistant", "Forge"]) {
    await page.getByRole("link", { name }).focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("link", { name })).toHaveAttribute("aria-current", "page");
  }
});

for (const route of ["forge", "library", "chat"]) {
  test(`no serious accessibility violations and no sideways scroll on #/${route}`, async ({ page }) => {
    await register(page);
    await page.goto(`/#/${route}`);
    await expect(page.getByRole("main")).toBeVisible();
    const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
    expect(axe.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  });
}
