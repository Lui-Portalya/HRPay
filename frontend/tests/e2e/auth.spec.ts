import { expect, test } from "@playwright/test";
import { fillStable, PASSWORD, signup } from "./helpers";

test("unauthenticated visitors are sent to the login page", async ({ page }) => {
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login/);
  await expect(page.getByRole("heading", { name: "Sign in to HRPay" })).toBeVisible();
});

test("sign up creates a company, owner lands on dashboard", async ({ page }) => {
  await signup(page, "Acme Industries");
  await expect(page.getByTestId("company-name")).toHaveText("Acme Industries");
  await expect(page.getByTestId("role")).toHaveText("Owner");
  await expect(page.getByRole("link", { name: "Users" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Audit log" })).toBeVisible();
});

test("sign out, wrong password, then sign in again", async ({ page }) => {
  const email = await signup(page, "Roundtrip Co");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login/);

  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("not-the-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByTestId("alert-error")).toContainText("Incorrect email or password.");

  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
});

test("duplicate sign up is rejected with a clear message", async ({ page, browser }) => {
  const email = await signup(page, "First Co");
  const ctx = await browser.newContext();
  const other = await ctx.newPage();
  await other.goto("/signup");
  await other.getByLabel("Company name").fill("Second Co");
  await other.getByLabel("Your full name").fill("Dup");
  await other.getByLabel("Email").fill(email);
  await other.getByLabel("Password").fill(PASSWORD);
  await other.getByRole("button", { name: "Create account" }).click();
  await expect(other.getByTestId("alert-error")).toContainText("already exists");
  await ctx.close();
});

test("password reset via the (development) link", async ({ page }) => {
  const email = await signup(page, "Reset Co");
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.getByRole("link", { name: "Forgot your password?" }).click();
  await expect(page.getByRole("heading", { name: "Reset your password" })).toBeVisible();
  await page.waitForLoadState("networkidle");
  await fillStable(page.getByLabel("Email"), email);
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByText("reset link has been sent")).toBeVisible();
  const href = await page.getByRole("link", { name: /reset-password\?token=/ }).getAttribute("href");
  await page.goto(href!.replace(/^https?:\/\/[^/]+/, ""));
  await page.getByLabel("Password").fill("a-brand-new-password");
  await page.getByRole("button", { name: "Update password" }).click();
  await expect(page.getByText("Password updated")).toBeVisible();
  await page.getByRole("link", { name: "Sign in" }).click();
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("a-brand-new-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
});

test("language can be switched to Spanish and persists", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Language").selectOption("es-MX");
  await expect(page.getByRole("heading", { name: "Inicia sesión en HRPay" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Inicia sesión en HRPay" })).toBeVisible();
});
