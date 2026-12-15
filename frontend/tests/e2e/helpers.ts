import { expect, type Browser, type Locator, type Page } from "@playwright/test";

/** Fill that survives late hydration (dev-mode first compile can reset a just-filled field). */
export async function fillStable(input: Locator, value: string) {
  await expect(async () => {
    await input.fill(value);
    await expect(input).toHaveValue(value, { timeout: 500 });
  }).toPass({ timeout: 10_000 });
}

export const PASSWORD = "correct-horse-battery";
let counter = 0;
export const uniqueEmail = (prefix: string) =>
  `${prefix}-${Date.now().toString(36)}-${process.pid}-${counter++}@example.com`;

export async function signup(page: Page, company: string, email = uniqueEmail("owner"), name = "Ann Owner") {
  await page.goto("/signup");
  await fillStable(page.getByLabel("Company name"), company);
  await page.getByLabel("Your full name").fill(name);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
  return email;
}

export async function newPage(browser: Browser) {
  const context = await browser.newContext({ locale: "en-US" });
  return { context, page: await context.newPage() };
}

/** Owner invites `email` as `role` through the UI and returns the accept link. */
export async function inviteViaUi(page: Page, email: string, role: string) {
  await page.getByRole("link", { name: "Users" }).click();
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.locator("#invite-role").selectOption({ label: role });
  await page.getByRole("button", { name: "Send invitation" }).click();
  const link = await page.getByTestId("invite-link").innerText();
  expect(link).toContain("/accept-invite?token=");
  return link.replace(/^https?:\/\/[^/]+/, "");
}

// ---- Phase 2 helpers --------------------------------------------------------------------------
export const SEED_PASSWORD = "TestPassword123!";
// Obviously fake identifiers with valid check digits (same generators as backend/app/seed.py).
export const FAKE = { curp: "TEST000101HNEXXX09", rfc: "TEST000101XXX", nss: "00000009001", clabe: "000000000000009001" };

export async function login(page: Page, email: string, password = SEED_PASSWORD) {
  await page.goto("/login");
  await page.waitForLoadState("networkidle");
  await fillStable(page.getByLabel("Email"), email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
}

export async function createEmployeeViaUi(page: Page, first: string, last: string, extra: Record<string, string> = {}) {
  await page.goto("/employees/new");
  await page.waitForLoadState("networkidle");
  await fillStable(page.getByLabel("First name"), first);
  await page.getByLabel("Last name", { exact: true }).fill(last);
  await page.getByLabel("Hire date").fill("2024-03-01");
  for (const [label, value] of Object.entries(extra)) await page.getByLabel(label, { exact: true }).fill(value);
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page).toHaveURL(/\/employees\/[0-9a-f-]{36}$/);
  await expect(page.getByTestId("employee-name")).toContainText(first);
  return page.url();
}
