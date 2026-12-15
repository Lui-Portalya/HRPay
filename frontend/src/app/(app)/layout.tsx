"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { LocaleSwitcher } from "@/components/locale-switcher";
import { Alert, Button, Select } from "@/components/ui";
import { api, ApiError, unwrap } from "@/lib/api/client";
import { can, useMe, useSetMe } from "@/lib/me";
import { cn } from "@/lib/utils";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const t = useTranslations();
  const router = useRouter();
  const pathname = usePathname();
  const qc = useQueryClient();
  const setMe = useSetMe();
  const { data: me, error, isLoading } = useMe();

  useEffect(() => {
    if (error instanceof ApiError && error.status === 401) router.replace("/login");
  }, [error, router]);

  const switchCompany = useMutation({
    mutationFn: (company_id: string) => unwrap(api.POST("/api/auth/switch-company", { body: { company_id } })),
    onSuccess: (next) => {
      setMe(next);
      router.push("/dashboard");
    },
  });
  const logout = useMutation({
    mutationFn: () => api.POST("/api/auth/logout"),
    onSettled: () => {
      qc.clear();
      router.replace("/login");
    },
  });

  if (error instanceof ApiError && error.code === "company_suspended") {
    return (
      <main className="mx-auto mt-24 max-w-md space-y-4 p-4">
        <Alert>{t("errors.company_suspended")}</Alert>
        <Button variant="secondary" onClick={() => logout.mutate()}>{t("common.signOut")}</Button>
      </main>
    );
  }
  if (isLoading || !me) return <p className="p-8 text-slate-500">{t("common.loading")}</p>;

  const nav = [
    { href: "/dashboard", label: t("nav.dashboard"), show: true },
    { href: "/employees", label: t("nav.employees"), show: can(me, "employees:read") },
    { href: "/org/chart", label: t("nav.orgChart"), show: can(me, "employees:read") },
    { href: "/profile", label: t("nav.profile"), show: !!me.employee_id },
    { href: "/settings/organization", label: t("nav.organization"), show: can(me, "org:read") },
    { href: "/settings/company", label: t("nav.company"), show: can(me, "company:read") },
    { href: "/settings/users", label: t("nav.users"), show: can(me, "users:read") },
    { href: "/settings/audit", label: t("nav.audit"), show: can(me, "audit:read") },
  ].filter((n) => n.show);

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-4 px-4 py-3">
          <span className="text-lg font-bold text-indigo-700">HRPay</span>
          {me.memberships.length > 1 ? (
            <Select
              aria-label={t("nav.company")}
              className="w-auto py-1"
              value={me.company.id}
              onChange={(e) => switchCompany.mutate(e.target.value)}
            >
              {me.memberships.map((m) => (
                <option key={m.company_id} value={m.company_id}>
                  {m.company_name}
                </option>
              ))}
            </Select>
          ) : (
            <span data-testid="company-name" className="text-sm font-medium text-slate-700">{me.company.name}</span>
          )}
          <nav className="flex gap-1" aria-label="Main">
            {nav.map((n) => (
              <Link
                key={n.href}
                href={n.href}
                className={cn(
                  "rounded-md px-3 py-1.5 text-sm font-medium",
                  pathname.startsWith(n.href) ? "bg-indigo-50 text-indigo-700" : "text-slate-600 hover:bg-slate-100",
                )}
              >
                {n.label}
              </Link>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <LocaleSwitcher />
            <span className="text-sm text-slate-500">{me.user.email}</span>
            <Button variant="secondary" onClick={() => logout.mutate()}>
              {t("common.signOut")}
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl space-y-6 px-4 py-8">{children}</main>
    </div>
  );
}
