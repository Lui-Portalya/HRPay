import { expect, test, type Page } from "@playwright/test";
import { fillStable, login, SEED_PASSWORD } from "./helpers";

const SUPERADMIN = "superadmin@platform.example.com";

async function platformLogin(page: Page, email = SUPERADMIN, password = SEED_PASSWORD) {
  await page.goto("/platform/login");
  await page.waitForLoadState("networkidle");
  await fillStable(page.getByLabel("Email"), email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

test.describe("platform super admin (seeded)", () => {
  test("super admin sees every company with counts, but no HR data", async ({ page }) => {
    await platformLogin(page);
    await expect(page).toHaveURL(/\/platform$/);
    await expect(page.getByTestId("platform-user")).toHaveText(SUPERADMIN);
    await expect(page.getByTestId("company-row-test-company-1")).toContainText("TEST Company 1 (FAKE DATA)");
    await expect(page.getByTestId("company-row-test-company-1")).toContainText("24");
    await expect(page.getByTestId("company-row-test-company-2")).toBeVisible();
    await expect(page.getByTestId("stat-companies")).not.toHaveText("0");
    await page.getByRole("link", { name: /TEST Company 1/ }).click();
    await expect(page.getByRole("cell", { name: "owner@company1.example.com" })).toBeVisible();
    await expect(page.getByText("Employee records, salaries and documents are not available here.")).toBeVisible();
    await expect(page.getByText("TEST000101")).toHaveCount(0);
  });

  test("a company login cannot use the console, and the console login cannot use the product", async ({ page }) => {
    await platformLogin(page, "owner@company1.example.com");
    await expect(page.getByTestId("alert-error")).toContainText("Incorrect email or password");
    await expect(page).toHaveURL(/\/platform\/login/);
    await platformLogin(page);
    await expect(page).toHaveURL(/\/platform$/);
    await page.goto("/dashboard");
    await expect(page).toHaveURL(/\/login/);
  });

  test("the console redirects to its login when signed out, and sign out ends the session", async ({ page }) => {
    await page.goto("/platform");
    await expect(page).toHaveURL(/\/platform\/login/);
    await platformLogin(page);
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page).toHaveURL(/\/platform\/login/);
    await page.goto("/platform");
    await expect(page).toHaveURL(/\/platform\/login/);
  });
});

test.describe("suspension (fresh company)", () => {
  test("suspending locks the company out, reactivating restores access", async ({ browser }) => {
    const email = `owner-${Date.now()}@suspendco.example.com`;
    const owner = await (await browser.newContext()).newPage();
    await owner.goto("/signup");
    await owner.waitForLoadState("networkidle");
    await fillStable(owner.getByLabel("Company name"), "Suspend Me Co");
    await owner.getByLabel("Your full name").fill("Test Owner");
    await owner.getByLabel("Email").fill(email);
    await owner.getByLabel("Password").fill(SEED_PASSWORD);
    await owner.getByRole("button", { name: /create/i }).click();
    await expect(owner).toHaveURL(/\/dashboard/);

    const ops = await (await browser.newContext()).newPage();
    await platformLogin(ops);
    await ops.getByLabel("Search companies").fill("Suspend Me");
    await ops.getByRole("link", { name: "Suspend Me Co" }).click();
    await ops.getByLabel("Reason (optional)").fill("Unpaid invoice (FAKE)");
    ops.once("dialog", (d) => d.accept());
    await ops.getByRole("button", { name: "Suspend", exact: true }).click();
    await expect(ops.getByTestId("suspended-note")).toContainText("Unpaid invoice (FAKE)");

    // the owner's open session is cut off at the next request
    await owner.goto("/employees");
    await expect(owner.getByText(/suspended/i).first()).toBeVisible();
    // and cannot sign in again
    const again = await (await browser.newContext()).newPage();
    await again.goto("/login");
    await again.waitForLoadState("networkidle");
    await fillStable(again.getByLabel("Email"), email);
    await again.getByLabel("Password").fill(SEED_PASSWORD);
    await again.getByRole("button", { name: "Sign in" }).click();
    await expect(again.getByTestId("alert-error")).toContainText("suspended");

    await ops.getByRole("button", { name: "Reactivate" }).click();
    await expect(ops.getByTestId("company-name")).toBeVisible();
    await again.getByRole("button", { name: "Sign in" }).click();
    await expect(again).toHaveURL(/\/dashboard/);
  });
});

void login;
