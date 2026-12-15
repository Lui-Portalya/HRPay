import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { EmployeeForm, toDefaults, toPayload, type EmployeeDetail } from "@/components/employee-form";
import { ApiError } from "@/lib/api/client";
import { errorMessage } from "@/lib/errors";
import { server } from "./server";
import { ME, renderWithProviders } from "./render";

const O = "http://localhost:3000";
beforeEach(() => {
  server.use(
    http.get(`${O}/api/auth/me`, () => HttpResponse.json(ME)),
    http.get(`${O}/api/departments`, () => HttpResponse.json([{ id: "d1", name: "Engineering", code: null, parent_id: null }])),
    http.get(`${O}/api/locations`, () => HttpResponse.json([])),
    http.get(`${O}/api/cost-centers`, () => HttpResponse.json([])),
    http.get(`${O}/api/job-titles`, () => HttpResponse.json([])),
    http.get(`${O}/api/employees`, () => HttpResponse.json({ items: [], total: 0, limit: 200, offset: 0 })),
  );
});

const blank = toDefaults();

describe("toPayload", () => {
  it("create: omits blank fields and nests optional sections only when used", () => {
    const p = toPayload({ ...blank, first_name: "Test", last_name: "One", hire_date: "2024-01-01" }, { mode: "create", personal: true, payroll: true });
    expect(p).toEqual({ first_name: "Test", last_name: "One", hire_date: "2024-01-01", status: "active", employment_type: "full_time" });
  });

  it("create: includes personal, payroll and an initial salary effective on the hire date", () => {
    const p = toPayload(
      { ...blank, first_name: "T", last_name: "O", hire_date: "2024-02-01", curp: "TEST000101HNEXXX09", clabe: "000000000000009001",
        infonavit_discount_value: "20", daily_salary: "812.5", sbc_daily: "" },
      { mode: "create", personal: true, payroll: true },
    );
    expect(p.personal).toEqual({ curp: "TEST000101HNEXXX09" });
    expect(p.payroll).toEqual({ clabe: "000000000000009001", infonavit_discount_value: 20 });
    expect(p.compensation).toEqual({ effective_date: "2024-02-01", daily_salary: 812.5, sbc_daily: null });
  });

  it("create: sensitive sections are not sent when the user may not edit them", () => {
    const p = toPayload({ ...blank, first_name: "T", last_name: "O", hire_date: "2024-02-01", curp: "TEST000101HNEXXX09", daily_salary: "5" },
      { mode: "create", personal: false, payroll: false });
    expect(p).not.toHaveProperty("personal");
    expect(p).not.toHaveProperty("payroll");
    expect(p).not.toHaveProperty("compensation");
  });

  it("update: blanks become null so fields can be cleared, but never required fields or the number", () => {
    const p = toPayload({ ...blank, first_name: "T", last_name: "O", hire_date: "2024-02-01", phone: "" },
      { mode: "update", personal: true, payroll: false });
    expect(p.department_id).toBeNull();
    expect(p.work_email).toBeNull();
    expect(p).not.toHaveProperty("employee_number");
    expect((p.personal as Record<string, unknown>).phone).toBeNull();
    expect(p).not.toHaveProperty("payroll");
  });

  it("toDefaults maps an API record back into form strings", () => {
    const d = toDefaults({
      first_name: "A", last_name: "B", hire_date: "2020-01-01", status: "on_leave", employment_type: "part_time",
      employee_number: "E1", department: { id: "d1", name: "X" }, personal: { curp: "C", emergency_contacts: [] },
      payroll: { bank_name: "Test Bank", current_compensation: null },
    } as unknown as EmployeeDetail);
    expect(d).toMatchObject({ status: "on_leave", department_id: "d1", curp: "C", bank_name: "Test Bank", phone: "" });
  });
});

describe("EmployeeForm", () => {
  const renderForm = (props: Partial<React.ComponentProps<typeof EmployeeForm>> = {}) => {
    const onSubmit = vi.fn();
    renderWithProviders(<EmployeeForm mode="create" canPersonal canPayroll onSubmit={onSubmit} {...props} />);
    return onSubmit;
  };

  it("shows only the sections the user may edit", () => {
    renderForm({ canPersonal: false, canPayroll: false });
    expect(screen.getByRole("heading", { name: "Employment" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Personal data" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Payroll data" })).not.toBeInTheDocument();
  });

  it("blocks submit with format errors for CURP, RFC, NSS and CLABE", async () => {
    const onSubmit = renderForm();
    await userEvent.type(screen.getByLabelText("First name"), "Test");
    await userEvent.type(screen.getByLabelText("Last name"), "One");
    await userEvent.type(screen.getByLabelText("Hire date"), "2024-01-01");
    await userEvent.type(screen.getByLabelText("CURP"), "nope");
    await userEvent.type(screen.getByLabelText("RFC"), "x");
    await userEvent.type(screen.getByLabelText("NSS (IMSS)"), "123");
    await userEvent.type(screen.getByLabelText("CLABE"), "1");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Invalid CURP format")).toBeInTheDocument();
    expect(screen.getByText("Invalid RFC format")).toBeInTheDocument();
    expect(screen.getByText("NSS must be 11 digits")).toBeInTheDocument();
    expect(screen.getByText("CLABE must be 18 digits")).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("requires first name, last name and hire date", async () => {
    const onSubmit = renderForm();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect((await screen.findAllByText("Required")).length).toBe(3);
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("submits a clean payload for valid data", async () => {
    const onSubmit = renderForm();
    await userEvent.type(screen.getByLabelText("First name"), "Test");
    await userEvent.type(screen.getByLabelText("Last name"), "One");
    await userEvent.type(screen.getByLabelText("Hire date"), "2024-01-01");
    await userEvent.type(screen.getByLabelText("CURP"), "TEST000101HNEXXX09");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1));
    expect(onSubmit.mock.calls[0][0]).toMatchObject({ first_name: "Test", personal: { curp: "TEST000101HNEXXX09" } });
  });

  it("shows the termination fields only for terminated employees", async () => {
    renderForm();
    expect(screen.queryByLabelText("Termination reason")).not.toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Status"), "terminated");
    expect(screen.getByLabelText("Termination reason")).toBeInTheDocument();
  });

  it("renders in Spanish", () => {
    renderWithProviders(<EmployeeForm mode="create" canPersonal canPayroll onSubmit={vi.fn()} />, "es-MX");
    expect(screen.getByLabelText("Apellido paterno")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Datos de nómina" })).toBeInTheDocument();
  });
});

describe("errorMessage", () => {
  const t = (k: string) => k;
  it("lists validation errors by field", () => {
    const e = new ApiError(422, "validation_error", "Invalid request", [{ field: "personal.curp", message: "Invalid CURP" }]);
    expect(errorMessage(e, t, () => false)).toBe("personal.curp: Invalid CURP");
  });
  it("uses a translation when one exists, else the generic message", () => {
    expect(errorMessage(new ApiError(409, "duplicate_identifier", "x"), t, (k) => k === "errors.duplicate_identifier")).toBe("errors.duplicate_identifier");
    expect(errorMessage(new ApiError(500, "boom", "x"), t, () => false)).toBe("common.genericError");
    expect(errorMessage(new Error("x"), t, () => true)).toBe("common.genericError");
  });
});
