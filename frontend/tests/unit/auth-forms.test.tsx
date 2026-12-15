import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { AcceptInviteForm, LoginForm, SignupForm } from "@/components/auth-forms";
import { can } from "@/lib/me";
import { routerMock } from "./setup";
import { server } from "./server";
import { ME, renderWithProviders } from "./render";

describe("LoginForm", () => {
  it("validates fields before calling the API", async () => {
    renderWithProviders(<LoginForm />);
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Enter a valid email")).toBeInTheDocument();
    expect(screen.getByText("Required")).toBeInTheDocument();
  });

  it("signs in and navigates to the dashboard", async () => {
    server.use(http.post("http://localhost:3000/api/auth/login", () => HttpResponse.json(ME)));
    renderWithProviders(<LoginForm />);
    await userEvent.type(screen.getByLabelText("Email"), "ann@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct-horse-battery");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(routerMock.push).toHaveBeenCalledWith("/dashboard"));
  });

  it("shows a translated message for bad credentials", async () => {
    server.use(
      http.post("http://localhost:3000/api/auth/login", () =>
        HttpResponse.json({ error: { code: "invalid_credentials", message: "x" } }, { status: 401 }),
      ),
    );
    renderWithProviders(<LoginForm />);
    await userEvent.type(screen.getByLabelText("Email"), "ann@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "wrong");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect email or password.");
    expect(routerMock.push).not.toHaveBeenCalled();
  });

  it("renders in Spanish (es-MX)", () => {
    renderWithProviders(<LoginForm />, "es-MX");
    expect(screen.getByRole("heading", { name: "Inicia sesión en HRPay" })).toBeInTheDocument();
    expect(screen.getByLabelText("Contraseña")).toBeInTheDocument();
  });
});

describe("SignupForm", () => {
  it("enforces the 10-character password minimum", async () => {
    renderWithProviders(<SignupForm />);
    await userEvent.type(screen.getByLabelText("Company name"), "Acme");
    await userEvent.type(screen.getByLabelText("Your full name"), "Ann");
    await userEvent.type(screen.getByLabelText("Email"), "ann@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "short");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText("At least 10 characters")).toBeInTheDocument();
  });

  it("reports an already-registered email", async () => {
    server.use(
      http.post("http://localhost:3000/api/auth/signup", () =>
        HttpResponse.json({ error: { code: "email_taken", message: "x" } }, { status: 409 }),
      ),
    );
    renderWithProviders(<SignupForm />);
    await userEvent.type(screen.getByLabelText("Company name"), "Acme");
    await userEvent.type(screen.getByLabelText("Your full name"), "Ann");
    await userEvent.type(screen.getByLabelText("Email"), "ann@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct-horse-battery");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("An account with this email already exists.");
  });
});

describe("AcceptInviteForm", () => {
  it("asks only for a password when the person already has an account", async () => {
    globalThis.__search = "token=abcdefghijklmnop";
    server.use(
      http.get("http://localhost:3000/api/auth/invitation", () =>
        HttpResponse.json({ email: "bob@example.com", company_name: "Acme", role: "manager", user_exists: true }),
      ),
    );
    renderWithProviders(<AcceptInviteForm />);
    expect(await screen.findByRole("heading", { name: "Join Acme" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Your full name")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toBeInTheDocument();
  });

  it("shows an error for an invalid or expired invitation", async () => {
    globalThis.__search = "token=abcdefghijklmnop";
    server.use(
      http.get("http://localhost:3000/api/auth/invitation", () =>
        HttpResponse.json({ error: { code: "not_found", message: "x" } }, { status: 404 }),
      ),
    );
    renderWithProviders(<AcceptInviteForm />);
    expect(await screen.findByRole("alert")).toHaveTextContent("invalid or has expired");
  });
});

describe("permissions helper", () => {
  it("can() reflects server-provided permissions", () => {
    expect(can(ME as never, "users:manage")).toBe(true);
    expect(can({ ...ME, permissions: ["company:read"] } as never, "users:manage")).toBe(false);
    expect(can(undefined, "users:manage")).toBe(false);
  });
});
