import { expect, test } from "@playwright/test";
import { inviteViaUi, newPage, PASSWORD, signup, uniqueEmail } from "./helpers";

test("owner invites an employee who joins with limited access", async ({ page, browser }) => {
  await signup(page, "Invite Co");
  const empEmail = uniqueEmail("emp");
  const link = await inviteViaUi(page, empEmail, "Employee");
  await expect(page.getByText("Pending invitations")).toBeVisible();
  await expect(page.getByText(empEmail)).toBeVisible();

  const { context, page: emp } = await newPage(browser);
  await emp.goto(link);
  await expect(emp.getByRole("heading", { name: "Join Invite Co" })).toBeVisible();
  await emp.getByLabel("Your full name").fill("Eve Employee");
  await emp.getByLabel("Password").fill(PASSWORD);
  await emp.getByRole("button", { name: "Accept invitation" }).click();
  await expect(emp).toHaveURL(/\/dashboard/);
  await expect(emp.getByTestId("role")).toHaveText("Employee");
  await expect(emp.getByRole("link", { name: "Users" })).toHaveCount(0);
  await expect(emp.getByRole("link", { name: "Audit log" })).toHaveCount(0);

  // Direct URL access is still blocked by the server, not just hidden in the UI.
  await emp.goto("/settings/users");
  await expect(emp.getByText("You don't have permission to view this page.")).toBeVisible();
  await context.close();

  // The invitation is single use.
  const ctx2 = await browser.newContext();
  const again = await ctx2.newPage();
  await again.goto(link);
  await expect(again.getByTestId("alert-error")).toContainText("invalid or has expired");
  await ctx2.close();

  // Back as owner: pending list is empty, member shows up, role can be changed.
  await page.reload();
  await expect(page.getByText("No pending invitations.")).toBeVisible();
  const row = page.getByTestId(`member-${empEmail}`);
  await expect(row).toBeVisible();
  await row.getByRole("combobox").selectOption({ label: "Manager" });
  await expect(row.getByRole("combobox")).toHaveValue("manager");
});

test("owner can suspend a member, who is then locked out", async ({ page, browser }) => {
  await signup(page, "Suspend Co");
  const email = uniqueEmail("sus");
  const link = await inviteViaUi(page, email, "Employee");
  const { context, page: emp } = await newPage(browser);
  await emp.goto(link);
  await emp.getByLabel("Your full name").fill("Sam");
  await emp.getByLabel("Password").fill(PASSWORD);
  await emp.getByRole("button", { name: "Accept invitation" }).click();
  await expect(emp).toHaveURL(/\/dashboard/);

  await page.reload();
  await page.getByTestId(`member-${email}`).getByRole("button", { name: "Suspend" }).click();
  await expect(page.getByTestId(`member-${email}`).getByText("Suspended")).toBeVisible();
  await emp.reload();
  await expect(emp).toHaveURL(/\/login/);
  await context.close();
});

test("tenants are isolated: company B never sees company A's people or audit trail", async ({ page, browser }) => {
  await signup(page, "Alpha Corp");
  const aliceInvite = uniqueEmail("alpha-member");
  await inviteViaUi(page, aliceInvite, "Employee");

  const { context, page: b } = await newPage(browser);
  await signup(b, "Beta Corp");
  await b.getByRole("link", { name: "Users" }).click();
  await expect(b.getByRole("heading", { name: "Users & roles" })).toBeVisible();
  await expect(b.getByText(aliceInvite)).toHaveCount(0);
  await b.getByRole("link", { name: "Audit log" }).click();
  await expect(b.getByText("invitation.created")).toHaveCount(0);
  await expect(b.getByText("company.created")).toHaveCount(1);
  await context.close();
});

test("one person in two companies can switch between them", async ({ page, browser }) => {
  const email = await signup(page, "Home Co");
  const { context, page: other } = await newPage(browser);
  await signup(other, "Guest Co");
  const link = await inviteViaUi(other, email, "Manager");
  await context.close();

  await page.goto(link);
  await expect(page.getByRole("heading", { name: "Join Guest Co" })).toBeVisible();
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Accept invitation" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
  await expect(page.getByTestId("role")).toHaveText("Manager");

  const switcher = page.getByLabel("Company", { exact: true });
  await expect(switcher).toHaveValue(/.+/);
  await switcher.selectOption({ label: "Home Co" });
  await expect(page.getByTestId("role")).toHaveText("Owner");
  await page.getByRole("link", { name: "Users" }).click();
  await expect(page.getByTestId(`member-${email}`)).toBeVisible();
});

test("company settings can be edited by an owner", async ({ page }) => {
  await signup(page, "Rename Co");
  await page.getByRole("link", { name: "Company" }).click();
  await page.getByLabel("Company name").fill("Renamed Co");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Saved")).toBeVisible();
  await expect(page.getByTestId("company-name")).toHaveText("Renamed Co");
  await page.getByRole("link", { name: "Audit log" }).click();
  await expect(page.getByText("company.updated")).toBeVisible();
});
