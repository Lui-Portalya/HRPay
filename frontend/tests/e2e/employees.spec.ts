import { expect, test } from "@playwright/test";
import { createEmployeeViaUi, FAKE, fillStable, login, newPage, signup } from "./helpers";

const PDF = Buffer.from("%PDF-1.4\n% FAKE TEST DOCUMENT\n%%EOF\n");

test.describe("seeded fake data (read-only)", () => {
  test("HR admin sees the whole directory and can search and filter", async ({ page }) => {
    await login(page, "hr@company1.example.com");
    await page.getByRole("link", { name: "Employees" }).click();
    await expect(page.getByRole("heading", { name: "Employees" })).toBeVisible();
    await expect(page.getByText("1–25 of 24").or(page.getByText("1–24 of 24"))).toBeVisible();
    await page.getByLabel("Search name, email or number").fill("Test07");
    await expect(page.getByTestId("employee-row-C1-0007")).toBeVisible();
    await expect(page.getByTestId("employee-table").locator("tbody tr")).toHaveCount(1);
    await page.getByLabel("Search name, email or number").fill("");
    await page.getByLabel("Status", { exact: true }).selectOption("terminated");
    await expect(page.getByTestId("employee-table").locator("tbody tr")).toHaveCount(1);
    await expect(page.getByText("Resigned").or(page.getByTestId("employee-row-C1-0024"))).toBeVisible();
  });

  test("everything in the seeded data is obviously fake", async ({ page }) => {
    await login(page, "owner@company1.example.com");
    await page.goto("/employees");
    const rows = page.getByTestId("employee-table").locator("tbody tr");
    await expect(rows.first()).toBeVisible();
    for (const text of await rows.allInnerTexts()) {
      expect(text).toMatch(/Test/);
      expect(text).toMatch(/@company1\.example\.com/);
    }
    await expect(page.getByTestId("company-name")).toContainText("TEST Company 1 (FAKE DATA)");
  });

  test("employee role: directory yes, others' sensitive data no, own record yes", async ({ page }) => {
    await login(page, "employee@company1.example.com");
    await expect(page.getByRole("link", { name: "Users" })).toHaveCount(0);
    await page.getByRole("link", { name: "Employees" }).click();
    await expect(page.getByRole("link", { name: "Add employee" })).toHaveCount(0);
    // someone else
    await page.getByLabel("Search name, email or number").fill("Test08");
    await page.getByRole("link", { name: /Test08/ }).click();
    await expect(page.getByTestId("employee-name")).toContainText("Test08");
    await expect(page.getByRole("tab", { name: "Personal" })).toHaveCount(0);
    await expect(page.getByRole("tab", { name: "Payroll" })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Edit" })).toHaveCount(0);
    // me
    await page.getByRole("link", { name: "My profile" }).click();
    await expect(page.getByTestId("employee-name")).toContainText("Test Employee");
    await page.getByRole("tab", { name: "Personal" }).click();
    await expect(page.getByTestId("curp")).toContainText("TEST");
    await page.getByRole("tab", { name: "Payroll" }).click();
    await expect(page.getByTestId("current-salary")).toBeVisible();
    // no add-salary form for a non-payroll viewer
    await expect(page.getByRole("button", { name: "Add salary change" })).toHaveCount(0);
  });

  test("payroll role sees salary and CURP but cannot edit the employee record", async ({ page }) => {
    await login(page, "payroll@company1.example.com");
    await page.goto("/employees");
    await page.getByLabel("Search name, email or number").fill("Test09");
    await page.getByRole("link", { name: /Test09/ }).click();
    await page.getByRole("tab", { name: "Payroll" }).click();
    await expect(page.getByTestId("current-salary")).toBeVisible();
    await expect(page.getByRole("button", { name: "Add salary change" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Edit" })).toHaveCount(0);
    await expect(page.getByRole("tab", { name: "History" })).toHaveCount(0);
  });

  test("tenants are isolated: Company 2 only shows Company 2 people", async ({ page }) => {
    await login(page, "owner@company2.example.com");
    await page.goto("/employees");
    await expect(page.getByText(/of 10$/)).toBeVisible();
    await expect(page.getByTestId("employee-table")).not.toContainText("C1-");
    await expect(page.getByTestId("employee-row-C2-0001")).toBeVisible();
    await expect(page.getByTestId("employee-row-C1-0001")).toHaveCount(0);
  });

  test("multi-company login can switch companies", async ({ page }) => {
    await login(page, "multi@company1.example.com");
    await expect(page.getByTestId("role")).toHaveText("Employee");
    await page.getByLabel("Company", { exact: true }).selectOption({ label: "TEST Company 2 (FAKE DATA)" });
    await expect(page.getByTestId("role")).toHaveText("HR admin");
    await page.getByRole("link", { name: "Employees" }).click();
    await expect(page.getByTestId("employee-row-C2-0001")).toBeVisible();
  });

  test("org chart shows the reporting tree and expiring documents show on the dashboard", async ({ page }) => {
    await login(page, "hr@company1.example.com");
    await expect(page.getByTestId("expiring-docs")).toContainText("Passport copy (FAKE)");
    await expect(page.getByTestId("expiring-docs")).toContainText("Work permit (FAKE)");
    await page.getByRole("link", { name: "Org chart" }).click();
    const nodes = page.getByTestId("chart-node");
    await expect(nodes.first()).toContainText("Test Owner Company1");
    const before = await nodes.count();
    await page.getByRole("button", { name: "collapse" }).first().click();
    await expect.poll(async () => nodes.count()).toBeLessThan(before);
  });

  test("Spanish UI works across the HR screens", async ({ page }) => {
    await login(page, "hr@company1.example.com");
    await page.getByLabel("Language").selectOption("es-MX");
    await page.getByRole("link", { name: "Empleados" }).click();
    await expect(page.getByRole("heading", { name: "Empleados" })).toBeVisible();
    await page.getByRole("link", { name: "Organigrama" }).click();
    await expect(page.getByRole("heading", { name: "Organigrama" })).toBeVisible();
  });
});

test.describe("writing data (fresh company per test)", () => {
  test("organization structure: add, rename, delete; in-use items are protected", async ({ page }) => {
    await signup(page, "Org Co");
    await page.getByRole("link", { name: "Organization" }).click();
    await page.getByLabel("Name (new)").fill("Engineering");
    await page.getByRole("button", { name: "Add" }).click();
    await expect(page.getByRole("cell", { name: "Engineering", exact: true })).toBeVisible();
    await expect(page.getByLabel("Name (new)")).toHaveValue("");
    await page.getByLabel("Name (new)").fill("Platform");
    await page.getByLabel("Parent (new)").selectOption({ label: "Engineering" });
    await page.getByRole("button", { name: "Add" }).click();
    await expect(page.getByRole("row", { name: /Platform/ })).toContainText("Engineering");
    await expect(page.getByLabel("Name (new)")).toHaveValue("");
    // duplicate name -> friendly error
    await page.getByLabel("Name (new)").fill("engineering");
    await page.getByRole("button", { name: "Add" }).click();
    await expect(page.getByTestId("alert-error")).toContainText("already exists");
    // an employee in a department blocks deletion
    await page.goto("/employees/new");
    await page.waitForLoadState("networkidle");
    await fillStable(page.getByLabel("First name"), "Dept");
    await page.getByLabel("Last name", { exact: true }).fill("Member");
    await page.getByLabel("Hire date").fill("2024-01-01");
    await page.getByLabel("Department", { exact: true }).selectOption({ label: "Platform" });
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page).toHaveURL(/\/employees\/[0-9a-f-]{36}$/);
    await page.goto("/settings/organization");
    page.once("dialog", (d) => d.accept());
    await page.getByRole("row", { name: /Platform/ }).getByRole("button", { name: "Remove" }).click();
    await expect(page.getByTestId("alert-error")).toContainText("still in use");
  });

  test("create an employee with Mexican IDs and salary, then see them in each tab", async ({ page }) => {
    await signup(page, "Create Co");
    await createEmployeeViaUi(page, "Test100", "Created", {
      "Work email": "test100@createco.example.com", CURP: FAKE.curp, RFC: FAKE.rfc, "NSS (IMSS)": FAKE.nss,
      CLABE: FAKE.clabe, Bank: "Test Bank (FAKE)", "Initial salary: Daily salary": "812.5",
    });
    await page.getByRole("tab", { name: "Personal" }).click();
    await expect(page.getByTestId("curp")).toHaveText(FAKE.curp);
    await page.getByRole("tab", { name: "Payroll" }).click();
    await expect(page.getByTestId("current-salary")).toContainText("812.50");
    await expect(page.getByText(FAKE.clabe)).toBeVisible();
    await page.getByRole("tab", { name: "History" }).click();
    await expect(page.getByTestId("history-entry")).toContainText("Record created");
    await page.goto("/employees");
    await expect(page.getByTestId("employee-row-E0001")).toContainText("Test100 Created");
  });

  test("invalid CURP/CLABE are caught in the form; duplicates are caught by the server", async ({ page }) => {
    await signup(page, "Validate Co");
    await page.goto("/employees/new");
    await page.waitForLoadState("networkidle");
    await fillStable(page.getByLabel("First name"), "Bad");
    await page.getByLabel("Last name", { exact: true }).fill("Ids");
    await page.getByLabel("Hire date").fill("2024-01-01");
    await page.getByLabel("CURP").fill("NOT-A-CURP");
    await page.getByLabel("CLABE").fill("123");
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByText("Invalid CURP format")).toBeVisible();
    await expect(page.getByText("CLABE must be 18 digits")).toBeVisible();
    // right format but wrong check digit -> server-side validation
    await page.getByLabel("CURP").fill("TEST000101HNEXXX00");
    await page.getByLabel("CLABE").fill(FAKE.clabe);
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByTestId("alert-error")).toContainText("Invalid CURP");
    // valid one works, a second employee with the same CURP is rejected
    await page.getByLabel("CURP").fill(FAKE.curp);
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page).toHaveURL(/\/employees\/[0-9a-f-]{36}$/);
    await page.goto("/employees/new");
    await page.waitForLoadState("networkidle");
    await fillStable(page.getByLabel("First name"), "Dup");
    await page.getByLabel("Last name", { exact: true }).fill("Curp");
    await page.getByLabel("Hire date").fill("2024-01-01");
    await page.getByLabel("CURP").fill(FAKE.curp);
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByTestId("alert-error")).toContainText("Another employee already has this value");
  });

  test("edit an employee and see the change in the history (secrets are not shown)", async ({ page }) => {
    await signup(page, "Edit Co");
    const url = await createEmployeeViaUi(page, "Test200", "Before");
    await page.getByRole("link", { name: "Edit" }).click();
    await page.waitForLoadState("networkidle");
    await expect(page.getByLabel("Last name", { exact: true })).toHaveValue("Before");
    await page.getByLabel("Last name", { exact: true }).fill("After");
    await page.getByLabel("CURP").fill(FAKE.curp);
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page).toHaveURL(url);
    await expect(page.getByTestId("employee-name")).toContainText("Test200 After");
    await page.getByRole("tab", { name: "History" }).click();
    const first = page.getByTestId("history-entry").first();
    await expect(first).toContainText("last_name");
    await expect(first).toContainText("After");
    await expect(first).toContainText("curp");
    await expect(page.getByTestId("history-entry").first()).not.toContainText(FAKE.curp);
  });

  test("terminating an employee sets the status and keeps them out of the org chart", async ({ page }) => {
    await signup(page, "Term Co");
    await createEmployeeViaUi(page, "Test300", "Leaver");
    await page.getByRole("link", { name: "Edit" }).click();
    await page.waitForLoadState("networkidle");
    await page.getByLabel("Status", { exact: true }).selectOption("terminated");
    await page.getByLabel("Termination reason").fill("Resigned (FAKE)");
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByText("Terminated").first()).toBeVisible();
    await expect(page.getByText("Resigned (FAKE)")).toBeVisible();
    await page.goto("/org/chart");
    await expect(page.getByText("No employees yet.")).toBeVisible();
  });

  test("documents: upload, download, delete, and wrong types are refused", async ({ page }) => {
    await signup(page, "Docs Co");
    await createEmployeeViaUi(page, "Test400", "Docs");
    await page.getByRole("tab", { name: "Documents" }).click();
    await expect(page.getByText("No documents.")).toBeVisible();
    await page.getByLabel("Title").fill("Contract (FAKE)");
    await page.getByLabel(/^File/).setInputFiles({ name: "contract.pdf", mimeType: "application/pdf", buffer: PDF });
    await page.getByRole("button", { name: "Upload document" }).click();
    const doc = page.getByTestId("doc-Contract (FAKE)");
    await expect(doc).toContainText("contract.pdf");
    const href = await doc.getByRole("link", { name: "Download" }).getAttribute("href");
    const res = await page.request.get(href!);
    expect(res.status()).toBe(200);
    expect(res.headers()["content-type"]).toBe("application/pdf");
    expect((await res.body()).toString()).toContain("FAKE TEST DOCUMENT");
    // a text file renamed .pdf is rejected by content sniffing
    await page.getByLabel("Title").fill("Not a pdf");
    await page.getByLabel(/^File/).setInputFiles({ name: "evil.pdf", mimeType: "application/pdf", buffer: Buffer.from("hello") });
    await page.getByRole("button", { name: "Upload document" }).click();
    await expect(page.getByTestId("alert-error")).toContainText("Only PDF, PNG and JPEG");
    page.once("dialog", (d) => d.accept());
    await doc.getByRole("button", { name: "Remove" }).click();
    await expect(page.getByText("No documents.")).toBeVisible();
  });

  test("CSV import: validate, see errors, fix, import, and the hierarchy is created", async ({ page }) => {
    await signup(page, "Import Co");
    await page.goto("/employees/import");
    await page.waitForLoadState("networkidle");
    const header = "employee_number,first_name,last_name,work_email,hire_date,department,job_title,manager_employee_number\n";
    const bad = header + "I-1,Test1,Boss,boss@importco.example.com,2020-01-01,Engineering,Director,\nI-2,Test2,Bad,not-an-email,2020-01-01,Engineering,Engineer,I-1\n";
    await page.getByLabel("CSV file").setInputFiles({ name: "bad.csv", mimeType: "text/csv", buffer: Buffer.from(bad) });
    await page.getByLabel(/Create missing/).check();
    await page.getByRole("button", { name: "Validate" }).click();
    await expect(page.getByTestId("import-summary")).toContainText("1 of 2 rows valid");
    await expect(page.getByText(/Row 3/)).toBeVisible();
    await expect(page.getByRole("button", { name: /Import \d+ employees/ })).toHaveCount(0);

    const good = header + "I-1,Test1,Boss,boss@importco.example.com,2020-01-01,Engineering,Director,\nI-2,Test2,Report,rep@importco.example.com,2021-01-01,Engineering,Engineer,I-1\n";
    await page.getByLabel("CSV file").setInputFiles({ name: "good.csv", mimeType: "text/csv", buffer: Buffer.from(good) });
    await page.getByLabel(/Create missing/).check();
    await page.getByRole("button", { name: "Validate" }).click();
    await expect(page.getByTestId("import-summary")).toContainText("2 of 2 rows valid");
    await page.getByRole("button", { name: "Import 2 employees" }).click();
    await expect(page.getByTestId("import-done")).toContainText("Imported 2 employees");
    await page.goto("/employees");
    await expect(page.getByTestId("employee-row-I-2")).toContainText("Test1 Boss");
    await page.goto("/org/chart");
    await expect(page.getByTestId("chart-node")).toHaveCount(2);
  });

  test("salary change history and a manager can be assigned", async ({ page, browser }) => {
    await signup(page, "Salary Co");
    await createEmployeeViaUi(page, "Test500", "Boss");
    await createEmployeeViaUi(page, "Test501", "Worker");
    await page.getByRole("link", { name: "Edit" }).click();
    await page.waitForLoadState("networkidle");
    await page.getByLabel("Manager", { exact: true }).selectOption({ label: "Test500 Boss (E0001)" });
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByText("Test500 Boss").first()).toBeVisible();
    await page.getByRole("tab", { name: "Payroll" }).click();
    await page.getByLabel("Effective date").fill("2024-04-01");
    await page.getByLabel("Daily salary", { exact: true }).fill("400");
    await page.getByRole("button", { name: "Add salary change" }).click();
    await expect(page.getByTestId("current-salary")).toContainText("400.00");
    await page.getByLabel("Effective date").fill("2025-01-01");
    await page.getByLabel("Daily salary", { exact: true }).fill("450");
    await page.getByRole("button", { name: "Add salary change" }).click();
    await expect(page.getByTestId("current-salary")).toContainText("450.00");
    await expect(page.getByRole("row", { name: /\$400\.00/ })).toBeVisible();
    void browser; void newPage;
  });
});
