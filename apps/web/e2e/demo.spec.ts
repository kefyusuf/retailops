import { expect, type Page, test } from "@playwright/test";

const PASSWORD = process.env.E2E_PASSWORD ?? "change-me-local-seed-password";

async function login(page: Page, user: string): Promise<void> {
  await page.goto("/login");
  await page.fill("#user", user);
  await page.fill("#password", PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/$/);
}

async function logout(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Logout" }).click();
  await expect(page).toHaveURL(/\/login$/);
}

async function createRun(page: Page, request: string): Promise<void> {
  await page.getByRole("link", { name: "Workspace", exact: true }).click();
  await page.fill("#request", request);
  await page.fill("#idem", `e2e-${Date.now()}-${Math.floor(Math.random() * 1e9)}`);
  await page.getByRole("button", { name: "Create run" }).click();
  await expect(page).toHaveURL(/\/runs\?run=/);
}

async function createTransferRun(page: Page): Promise<string> {
  await login(page, "analyst-ist");
  // SPA navigation only: a full page load intentionally drops the in-memory token.
  await createRun(page, "Transfer SKU-1042 from IST-002 to IST-001");
  const runId = new URL(page.url()).searchParams.get("run") ?? "";
  expect(runId).toBeTruthy();
  await expect(page.getByText("Waiting for approval")).toBeVisible({
    timeout: 180_000,
  });
  return runId;
}

test("UC-03 manager approval completes exactly one transfer request", async ({ page }) => {
  const runId = await createTransferRun(page);
  await logout(page);

  await login(page, "manager-ist");
  await page.getByRole("link", { name: "Approvals", exact: true }).click();
  await expect(page.getByRole("heading", { name: /^Move 26 units of SKU-1042 from/ }).first()).toBeVisible();
  await page.getByRole("button", { name: "Approve transfer" }).first().click();

  await logout(page);
  await login(page, "analyst-ist");
  await page.getByRole("link", { name: "Runs", exact: true }).click();
  await page.locator(`a[href="/runs?run=${runId}"]`).click();
  await expect(page.getByText("Completed", { exact: true })).toBeVisible({ timeout: 180_000 });
  const transfer = page.getByRole("region", { name: "Progress" });
  await expect(transfer).toContainText("Approved by manager-ist", { timeout: 180_000 });
  await expect(transfer).toContainText(/Request number: \S+/, { timeout: 180_000 });
});

test("manager rejection is terminal with no execution", async ({ page }) => {
  const runId = await createTransferRun(page);
  await logout(page);

  await login(page, "manager-ist");
  await page.getByRole("link", { name: "Approvals", exact: true }).click();
  await page.getByRole("button", { name: "Reject transfer" }).first().click();

  await logout(page);
  await login(page, "analyst-ist");
  await page.getByRole("link", { name: "Runs", exact: true }).click();
  await page.locator(`a[href="/runs?run=${runId}"]`).click();
  await expect(page.getByText("Rejected", { exact: true })).toBeVisible({ timeout: 60_000 });
  await page.getByText("Technical details").click();
  await expect(page.getByText("stream: finished")).toBeVisible();
  const transfer = page.getByRole("region", { name: "Progress" });
  await expect(transfer).toContainText("Rejected by manager-ist");
  await expect(transfer).not.toContainText("Request number");
});

test("runs SSE reconnects after a dropped connection without duplicates", async ({ page }) => {
  let aborted = false;
  await page.route("**/events*", async (route) => {
    if (!aborted) {
      aborted = true;
      await route.abort();
      return;
    }
    await route.continue();
  });

  await login(page, "analyst-ist");
  await page.getByRole("link", { name: "Workspace", exact: true }).click();
  await page.fill("#request", "Inventory risk for SKU-1042 at IST-001");
  await page.fill("#idem", `e2e-sse-${Date.now()}`);
  await page.getByRole("button", { name: "Create run" }).click();
  await expect(page).toHaveURL(/\/runs\?run=/);

  await page.getByText("Technical details").click();
  // The dropped first stream must reconnect (cursor) and deliver events once.
  await expect(page.getByText("RUN_STARTED").first()).toBeVisible({ timeout: 60_000 });
  await expect
    .poll(async () => page.getByText("RUN_STARTED").count(), { timeout: 30_000 })
    .toBe(1);
});

test("evaluations screen shows the measured quality gates", async ({ page }) => {
  // manager-ist: the flows above already use the analyst login allowance (5/min).
  await login(page, "manager-ist");
  await page.getByRole("link", { name: "Evaluations" }).click();
  const citation = page.getByRole("row").filter({ hasText: "citation_correctness" });
  await expect(citation).toContainText("PASS");
});

test("UC-01 and UC-02 findings are readable on the Runs screen", async ({ page }) => {
  // manager-ist-2: the other flows use most of the analyst login allowance (5/min).
  await login(page, "manager-ist-2");
  const findings = page.getByRole("region", { name: "Findings" });

  await createRun(page, "Inventory risk for SKU-1042 at IST-001");
  await expect(findings).toContainText("0.5 days", { timeout: 180_000 });
  await expect(findings).not.toContainText("Hypothesis");
  // The numbers can be traced to the stored tool result.
  const stock = findings.locator("details", { hasText: "Stock query" });
  await stock.locator("summary").click();
  await expect(stock).toContainText('"available_units": 2');

  await createRun(page, "Sales decline investigation for SKU-1042 at IST-001");
  await expect(findings).toContainText("-50%", { timeout: 180_000 });
  await expect(findings).toContainText("Hypothesis");
  await expect(findings).toContainText("causation is not established");
});
