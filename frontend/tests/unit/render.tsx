import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import en from "../../messages/en.json";
import esMX from "../../messages/es-MX.json";

export const ME = {
  user: { id: "u1", email: "ann@example.com", full_name: "Ann Owner" },
  company: { id: "c1", name: "Acme", slug: "acme", locale: "en", timezone: "America/Mexico_City", currency: "MXN" },
  role: "owner",
  permissions: ["company:read", "company:update", "users:read", "users:manage", "invitations:manage", "audit:read", "org:read", "org:manage", "employees:read", "employees:manage", "employees:read_sensitive", "compensation:read", "compensation:manage", "documents:read", "documents:manage"],
  memberships: [{ company_id: "c1", company_name: "Acme", role: "owner" }],
  employee_id: null,
};

export function renderWithProviders(ui: React.ReactElement, locale: "en" | "es-MX" = "en") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <NextIntlClientProvider locale={locale} messages={locale === "en" ? en : esMX}>
      <QueryClientProvider client={client}>{ui}</QueryClientProvider>
    </NextIntlClientProvider>,
  );
}
