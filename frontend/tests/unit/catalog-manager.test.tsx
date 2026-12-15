import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { CatalogManager } from "@/components/catalog-manager";
import { server } from "./server";
import { ME, renderWithProviders } from "./render";

const O = "http://localhost:3000";
const fields = [{ key: "name", label: "Name", required: true }, { key: "code", label: "Code" }];

function setup(permissions = ME.permissions, items: unknown[] = []) {
  server.use(
    http.get(`${O}/api/auth/me`, () => HttpResponse.json({ ...ME, permissions })),
    http.get(`${O}/api/departments`, () => HttpResponse.json(items)),
  );
}

describe("CatalogManager", () => {
  it("lists items and lets a manager add one (button stays disabled until the required field is set)", async () => {
    let posted: unknown;
    setup(ME.permissions, [{ id: "1", name: "Sales", code: "SAL" }]);
    server.use(http.post(`${O}/api/departments`, async ({ request }) => {
      posted = await request.json();
      return HttpResponse.json({ id: "2", name: "Ops", code: null }, { status: 201 });
    }));
    renderWithProviders(<CatalogManager path="/api/departments" fields={fields} />);
    expect(await screen.findByText("Sales")).toBeInTheDocument();
    await screen.findByLabelText("Name (new)"); // permissions (from /me) arrive after the list
    const add = screen.getByRole("button", { name: "Add" });
    expect(add).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Name (new)"), "Ops");
    expect(add).toBeEnabled();
    await userEvent.click(add);
    await waitFor(() => expect(posted).toEqual({ name: "Ops", code: null }));
    await waitFor(() => expect(screen.getByLabelText("Name (new)")).toHaveValue(""));
  });

  it("is read-only without org:manage", async () => {
    setup(["company:read", "org:read", "employees:read"], [{ id: "1", name: "Sales", code: null }]);
    renderWithProviders(<CatalogManager path="/api/departments" fields={fields} />);
    expect(await screen.findByText("Sales")).toBeInTheDocument();
    await screen.findByText("You can view but not change the organization structure.");
    expect(screen.queryByRole("button", { name: "Add" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Remove" })).not.toBeInTheDocument();
    expect(screen.getByText("You can view but not change the organization structure.")).toBeInTheDocument();
  });

  it("shows a friendly message for duplicates and for items in use", async () => {
    setup(ME.permissions, [{ id: "1", name: "Sales", code: null }]);
    server.use(
      http.post(`${O}/api/departments`, () => HttpResponse.json({ error: { code: "duplicate", message: "x" } }, { status: 409 })),
      http.delete(`${O}/api/departments/1`, () => HttpResponse.json({ error: { code: "in_use", message: "x" } }, { status: 409 })),
    );
    renderWithProviders(<CatalogManager path="/api/departments" fields={fields} />);
    await screen.findByText("Sales");
    await userEvent.type(await screen.findByLabelText("Name (new)"), "Sales");
    await userEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("That name/code already exists.");
    window.confirm = () => true;
    await userEvent.click(within(screen.getByText("Sales").closest("tr")!).getByRole("button", { name: "Remove" }));
    expect(await screen.findByText("It is still in use and cannot be deleted.")).toBeInTheDocument();
  });
});
