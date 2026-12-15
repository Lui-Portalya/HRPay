"use client";

import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useDeferredValue, useState } from "react";
import { Pager } from "@/components/pager";
import { Badge, Card, Input, Select } from "@/components/ui";
import { rawJson } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

type Company = components["schemas"]["PlatformCompanyOut"];
type Stats = components["schemas"]["PlatformStatsOut"];
const LIMIT = 25;

export default function PlatformCompanies() {
  const t = useTranslations("platform");
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const dq = useDeferredValue(q);
  const stats = useQuery({ queryKey: ["platform-stats"], queryFn: () => rawJson<Stats>("/api/platform/stats") });
  const list = useQuery({
    queryKey: ["platform-companies", dq, status, offset],
    queryFn: () => {
      const p = new URLSearchParams({ limit: String(LIMIT), offset: String(offset) });
      if (dq) p.set("q", dq);
      if (status) p.set("status", status);
      return rawJson<{ items: Company[]; total: number }>(`/api/platform/companies?${p}`);
    },
  });
  const s = stats.data;
  return (
    <>
      <h1 className="text-2xl font-semibold">{t("companies")}</h1>
      <p className="text-sm text-slate-500">{t("privacy")}</p>
      {s && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5" data-testid="platform-stats">
          {([["companies", s.companies], ["active", s.active_companies], ["suspended", s.suspended_companies], ["users", s.users], ["employees", s.employees]] as const).map(([k, v]) => (
            <Card key={k} className="p-3"><div className="text-xs text-slate-500">{t(`stats.${k}`)}</div><div className="text-2xl font-semibold" data-testid={`stat-${k}`}>{v}</div></Card>
          ))}
        </div>
      )}
      <div className="grid gap-2 sm:grid-cols-3">
        <Input aria-label={t("searchCompanies")} placeholder={t("searchCompanies")} value={q} onChange={(e) => { setQ(e.target.value); setOffset(0); }} />
        <Select aria-label={t("allStatuses")} value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
          <option value="">{t("allStatuses")}</option>
          <option value="active">{t("company_status.active")}</option>
          <option value="suspended">{t("company_status.suspended")}</option>
        </Select>
      </div>
      <Card className="overflow-x-auto p-0">
        <table className="w-full text-left text-sm" data-testid="company-table">
          <thead className="bg-slate-50 text-slate-500"><tr>
            <th className="px-4 py-2">{t("companies")}</th><th className="px-4 py-2">{t("members")}</th><th className="px-4 py-2">{t("employees")}</th><th className="px-4 py-2">{t("created")}</th><th className="px-4 py-2" />
          </tr></thead>
          <tbody>
            {list.data?.items.map((c) => (
              <tr key={c.id} className="border-t border-slate-100" data-testid={`company-row-${c.slug}`}>
                <td className="px-4 py-2"><Link className="font-medium text-indigo-700 hover:underline" href={`/platform/companies/${c.id}`}>{c.name}</Link><div className="text-xs text-slate-500">{c.slug}</div></td>
                <td className="px-4 py-2">{c.member_count}</td>
                <td className="px-4 py-2">{c.employee_count}</td>
                <td className="px-4 py-2">{new Date(c.created_at).toLocaleDateString()}</td>
                <td className="px-4 py-2"><Badge tone={c.status === "active" ? "green" : "amber"}>{t(`company_status.${c.status as "active"}`)}</Badge></td>
              </tr>
            ))}
          </tbody>
        </table>
        {list.data?.items.length === 0 && <p className="p-4 text-sm text-slate-500">{t("empty")}</p>}
      </Card>
      {list.data && <Pager total={list.data.total} limit={LIMIT} offset={offset} onChange={setOffset} />}
    </>
  );
}
