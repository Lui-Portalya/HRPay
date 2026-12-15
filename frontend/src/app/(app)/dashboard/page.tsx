"use client";

import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { Card } from "@/components/ui";
import { rawJson } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { can, useMe } from "@/lib/me";

type Expiring = components["schemas"]["ExpiringDocumentOut"];

export default function DashboardPage() {
  const t = useTranslations();
  const { data: me } = useMe();
  const expiring = useQuery({
    queryKey: ["expiring-docs", me?.company.id],
    queryFn: () => rawJson<Expiring[]>("/api/documents/expiring?days=30"),
    enabled: !!me && can(me, "documents:read"),
  });
  if (!me) return null;
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">{t("dashboard.welcome", { name: me.user.full_name })}</h1>
      <div className="grid gap-4 sm:grid-cols-2">
        <Card>
          <p className="text-sm text-slate-500">{t("dashboard.company")}</p>
          <p className="text-lg font-medium">{me.company.name}</p>
        </Card>
        <Card>
          <p className="text-sm text-slate-500">{t("dashboard.yourRole")}</p>
          <p className="text-lg font-medium" data-testid="role">{t(`roles.${me.role}`)}</p>
        </Card>
      </div>
      {me.employee_id && (
        <Link className="inline-block text-sm text-indigo-600 hover:underline" href="/profile">{t("dashboardMore.myProfile")} →</Link>
      )}
      {expiring.data && expiring.data.length > 0 && (
        <Card>
          <h2 className="mb-2 font-semibold">{t("docs.expiring")}</h2>
          <ul className="space-y-1 text-sm" data-testid="expiring-docs">
            {expiring.data.map((d) => (
              <li key={d.id}>
                <Link className="text-indigo-700 hover:underline" href={`/employees/${d.employee_id}`}>{d.employee_name}</Link> · {d.title} ·{" "}
                <span className={d.days_left < 0 ? "text-red-600" : "text-amber-700"}>
                  {d.days_left < 0 ? t("docs.expired", { days: -d.days_left }) : t("docs.daysLeft", { days: d.days_left })}
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}
      <p className="text-sm text-slate-500">{t("dashboard.next")}</p>
    </div>
  );
}
