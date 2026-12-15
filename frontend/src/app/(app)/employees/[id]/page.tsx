"use client";

import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import type { EmployeeDetail } from "@/components/employee-form";
import { DocumentsTab, HistoryTab, Overview, PayrollTab, PersonalTab } from "@/components/employee-profile";
import { Alert } from "@/components/ui";
import { ApiError, rawJson } from "@/lib/api/client";
import { cn } from "@/lib/utils";

export default function EmployeeProfilePage() {
  const t = useTranslations();
  const { id } = useParams<{ id: string }>();
  const [tab, setTab] = useState("overview");
  const emp = useQuery({ queryKey: ["employee", id], queryFn: () => rawJson<EmployeeDetail>(`/api/employees/${id}`), retry: false });
  if (emp.error instanceof ApiError && emp.error.status === 404) return <Alert tone="info">{t("employees.empty")}</Alert>;
  if (!emp.data) return <p>{t("common.loading")}</p>;
  const e = emp.data;
  const tabs = [
    { id: "overview", show: true },
    { id: "personal", show: e.access.personal && !!e.personal },
    { id: "payroll", show: e.access.payroll && !!e.payroll },
    { id: "documents", show: e.access.documents },
    { id: "history", show: e.access.manage },
  ].filter((x) => x.show);
  return (
    <div className="space-y-4">
      <Link href="/employees" className="text-sm text-indigo-600 hover:underline">← {t("employees.back")}</Link>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h1 className="text-2xl font-semibold" data-testid="employee-name">{e.full_name}</h1>
          <p className="text-sm text-slate-500">{[e.job_title?.name, e.department?.name].filter(Boolean).join(" · ")}</p>
        </div>
        {e.access.manage && (
          <Link href={`/employees/${e.id}/edit`} className="rounded-md bg-indigo-600 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-700">
            {t("employees.edit")}
          </Link>
        )}
      </div>
      <div role="tablist" className="flex gap-1 border-b border-slate-200">
        {tabs.map((x) => (
          <button key={x.id} role="tab" aria-selected={tab === x.id} onClick={() => setTab(x.id)}
            className={cn("rounded-t-md px-4 py-2 text-sm font-medium", tab === x.id ? "border border-b-0 border-slate-200 bg-white text-indigo-700" : "text-slate-600 hover:bg-slate-100")}>
            {t(`employees.tabs.${x.id}` as "employees.tabs.overview")}
          </button>
        ))}
      </div>
      {tab === "overview" && <Overview e={e} />}
      {tab === "personal" && e.personal && <PersonalTab e={e} />}
      {tab === "payroll" && e.payroll && <PayrollTab e={e} />}
      {tab === "documents" && <DocumentsTab e={e} />}
      {tab === "history" && <HistoryTab e={e} />}
    </div>
  );
}
