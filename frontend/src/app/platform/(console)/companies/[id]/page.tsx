"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { Alert, Badge, Button, Card, Field, Input } from "@/components/ui";
import { rawJson } from "@/lib/api/client";
import { errorMessage } from "@/lib/errors";
import type { components } from "@/lib/api/schema";

type Detail = components["schemas"]["PlatformCompanyDetail"];

export default function PlatformCompany() {
  const t = useTranslations();
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const [reason, setReason] = useState("");
  const company = useQuery({ queryKey: ["platform-company", id], queryFn: () => rawJson<Detail>(`/api/platform/companies/${id}`) });
  const setStatus = useMutation({
    mutationFn: (status: "active" | "suspended") =>
      rawJson<Detail>(`/api/platform/companies/${id}/status`, { method: "PATCH", body: JSON.stringify({ status, reason: reason || null }) }),
    onSuccess: (d) => {
      qc.setQueryData(["platform-company", id], d);
      qc.invalidateQueries({ queryKey: ["platform-companies"] });
      qc.invalidateQueries({ queryKey: ["platform-stats"] });
      setReason("");
    },
  });
  const c = company.data;
  if (!c) return <p>{t("common.loading")}</p>;
  const suspended = c.status === "suspended";
  return (
    <>
      <Link href="/platform" className="text-sm text-indigo-600 hover:underline">{t("platform.back")}</Link>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold" data-testid="company-name">{c.name}</h1>
        <Badge tone={suspended ? "amber" : "green"}>{t(`platform.company_status.${c.status as "active"}`)}</Badge>
      </div>
      <p className="text-sm text-slate-500">{c.slug} · {c.timezone} · {c.currency} · {t("platform.members")}: {c.member_count} · {t("platform.employees")}: {c.employee_count}</p>
      <p className="text-xs text-slate-500">{t("platform.privacy")}</p>
      {setStatus.error && <Alert>{errorMessage(setStatus.error, (k) => t(k), (k) => t.has(k))}</Alert>}
      <Card className="space-y-3">
        {suspended ? (
          <>
            <p className="text-sm" data-testid="suspended-note">{c.suspended_reason ? t("platform.suspendedBecause", { reason: c.suspended_reason }) : t("platform.suspendedNoReason")}</p>
            <Button disabled={setStatus.isPending} onClick={() => setStatus.mutate("active")}>{t("platform.reactivate")}</Button>
          </>
        ) : (
          <div className="flex flex-wrap items-end gap-2">
            <div className="w-80"><Field label={t("platform.reason")} htmlFor="reason"><Input id="reason" value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} /></Field></div>
            <Button variant="danger" disabled={setStatus.isPending} onClick={() => window.confirm(t("platform.confirmSuspend", { name: c.name })) && setStatus.mutate("suspended")}>{t("platform.suspend")}</Button>
          </div>
        )}
      </Card>
      <Card className="overflow-x-auto p-0">
        <h2 className="px-4 pt-3 font-semibold">{t("platform.accounts")}</h2>
        <table className="w-full text-left text-sm">
          <thead className="text-slate-500"><tr><th className="px-4 py-2">{t("common.name")}</th><th className="px-4 py-2">{t("common.email")}</th><th className="px-4 py-2">{t("common.role")}</th><th className="px-4 py-2">{t("common.status")}</th><th className="px-4 py-2">{t("platform.lastLogin")}</th></tr></thead>
          <tbody>
            {c.members.map((m) => (
              <tr key={m.user_id} className="border-t border-slate-100">
                <td className="px-4 py-2">{m.full_name}</td><td className="px-4 py-2">{m.email}</td>
                <td className="px-4 py-2">{t(`roles.${m.role}` as "roles.owner")}</td><td className="px-4 py-2">{m.status}</td>
                <td className="px-4 py-2">{m.last_login_at ? new Date(m.last_login_at).toLocaleString() : t("platform.never")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </>
  );
}
