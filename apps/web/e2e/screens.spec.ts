import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

const PASSWORD = process.env.E2E_PASSWORD ?? "change-me-local-seed-password";
const WCAG_AA = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

async function login(page: Page, user: string): Promise<void> {
  await page.goto("/login");
  await page.fill("#user", user);
  await page.fill("#password", PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/$/);
}

/** No axe violations in either theme and no sideways scrolling on a phone. */
async function checkScreen(page: Page, name: string): Promise<void> {
  for (const theme of ["dark", "light"]) {
    const toggle = page.getByRole("button", { name: `${theme === "dark" ? "Dark" : "Light"} theme` });
    if (await toggle.isVisible()) await toggle.click();
    else await page.emulateMedia({ colorScheme: theme as "dark" | "light" }).then(() => page.reload());
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    const { violations } = await new AxeBuilder({ page }).withTags(WCAG_AA).analyze();
    expect(
      violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`),
      `${name}, ${theme}`,
    ).toEqual([]);
  }
  await page.setViewportSize({ width: 390, height: 844 });
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow, `${name}: sideways scrolling`).toBeLessThanOrEqual(0);
  await page.setViewportSize({ width: 1280, height: 900 });
}

test("every screen passes the accessibility checks in both themes", async ({ page }) => {
  await page.goto("/login");
  await checkScreen(page, "Login");

  // admin: the demo flows use most of the login allowance of the other users.
  await login(page, "admin");
  await expect(page.getByRole("heading", { level: 1 })).not.toHaveText("Overview");
  await checkScreen(page, "Overview without a transfer");
  await page.getByRole("link", { name: "Workspace", exact: true }).click();
  await checkScreen(page, "Workspace");
  await page.fill("#request", "Transfer SKU-1042 from IST-002 to IST-001");
  await page.getByRole("button", { name: "Create run" }).click();
  await expect(page.getByRole("button", { name: "Cancel run" })).toBeVisible({ timeout: 180_000 });
  await expect(page.getByRole("img", { name: /The transfer adds 26/ })).toBeVisible({ timeout: 180_000 });
  await checkScreen(page, "Runs");
  for (const name of ["Overview", "Knowledge", "Evaluations"]) {
    await page.getByRole("link", { name, exact: true }).click();
    await page.waitForLoadState("networkidle");
    await checkScreen(page, name);
  }
  await page.getByRole("button", { name: "Logout" }).click();

  await login(page, "manager-ist-2");
  await page.getByRole("link", { name: "Approvals", exact: true }).click();
  await expect(page.getByRole("button", { name: /^Reject/ }).first()).toBeVisible();
  await checkScreen(page, "Approvals");
  // Leave no open proposal behind for the other flows.
  await page.getByRole("button", { name: /^Reject/ }).first().click();
  await expect(page.getByRole("button", { name: /^Reject/ })).toHaveCount(0);
  await expect(page.getByRole("status")).toContainText("Transfer rejected");
  await checkScreen(page, "Approvals after a decision");
  await page.getByRole("button", { name: "Logout" }).click();

  await login(page, "admin");
  await page.getByRole("link", { name: "Runs", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Your runs" })).toBeVisible();
  await checkScreen(page, "Run list");
  await page.getByRole("row").filter({ hasText: "Rejected" }).first().getByRole("link").click();
  await expect(page.getByRole("region", { name: "Progress" })).toContainText("Rejected by");
  await page.getByText("Technical details").click();
  await checkScreen(page, "Rejected run");
});

test("the keyboard reaches the content first and the theme is remembered", async ({ page }) => {
  await login(page, "manager-ank");
  // Start at the top of the page, as after a page load.
  await page.evaluate(() => {
    document.body.tabIndex = -1;
    document.body.focus();
  });
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: "Skip to content" });
  await expect(skip).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("main")).toBeFocused();

  await page.getByRole("button", { name: "Dark theme" }).click();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
});

test("the UI loads nothing from other hosts", async ({ page, baseURL }) => {
  const foreign: string[] = [];
  page.on("request", (request) => {
    if (!request.url().startsWith(baseURL!) && !request.url().startsWith("data:")) foreign.push(request.url());
  });
  await page.goto("/login");
  const loaded = await page.evaluate(async () => {
    await document.fonts.ready;
    return [...document.fonts].filter((font) => font.status === "loaded").map((font) => font.family);
  });
  expect(loaded.join()).toContain("Schibsted Grotesk Variable");
  expect(foreign).toEqual([]);
});

test("every screen can be opened directly and the API keeps its paths", async ({ page, request }) => {
  for (const path of ["/", "/workspace", "/runs", "/approvals", "/knowledge", "/evaluations"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { name: "Sign in" }), path).toBeVisible();
  }
  for (const path of ["/runs", "/approvals", "/evaluations"]) {
    const response = await request.get(path, { headers: { Accept: "*/*" } });
    expect(response.status(), path).toBe(401);
    expect(response.headers()["content-type"], path).toContain("json");
  }

  await page.goto("/runs?run=run_unknown");
  await page.fill("#user", "manager-ank");
  await page.fill("#password", PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/runs\?run=run_unknown$/);
  await expect(page.getByRole("alert")).toBeVisible();
});
