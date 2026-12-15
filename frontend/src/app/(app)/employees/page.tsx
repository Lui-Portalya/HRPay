"use client";

import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useDeferredValue, useState } from "react";
import { Pager } from "@/components/pager";
import { Alert, Badge, Card, Input, Select } from "@/components/ui";
import { api, unwrap } from "@/lib/api/client";
import { useDepartments, useLocations } from "@/lib/catalogs";
import { can, useMe } from "@/lib/me";

const LIMIT = 25;

export default function EmployeesPage() {
  const t = useTranslations();
  const { data: me } = useMe();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [department, setDepartment] = useState("");
  const [location, setLocation] = useState("");
  const [offset, setOffset] = useState(0);
  const dq = useDeferredValue(q);
  const departments = useDepartments();
  const locations = useLocations();
  const list = useQuery({
    queryKey: ["employees", me?.company.id, dq, status, department, location, offset],
    enabled: !!me,
    queryFn: () =>
      unwrap(
        api.GET("/api/employees", {
          params: {
            query: {
              q: dq || undefined,
              status: (status || undefined) as "active" | "on_leave" | "terminated" | undefined,
              department_id: department || undefined,
              location_id: location || undefined,
              limit: LIMIT,
              offset,
            },
          },
        }),
      ),
  });
  const reset = <T,>(set: (v: T) => void) => (v: T) => {
    set(v);
    setOffset(0);
  };
  const manage = can(me, "employees:manage");

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold">{t("employees.title")}</h1>
        {manage && (
          <div className="flex gap-2">
            <Link className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50" href="/employees/import">
              {t("employees.import")}
            </Link>
            <Link className="rounded-md bg-indigo-600 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-700" href="/employees/new">
              {t("employees.add")}
            </Link>
          </div>
        )}
      </div>
      <div className="grid gap-2 sm:grid-cols-4">
        <Input aria-label={t("employees.search")} placeholder={t("employees.search")} value={q} onChange={(e) => reset(setQ)(e.target.value)} />
        <Select aria-label={t("employees.fields.status")} value={status} onChange={(e) => reset(setStatus)(e.target.value)}>
          <option value="">{t("employees.allStatuses")}</option>
          {(["active", "on_leave", "terminated"] as const).map((s) => <option key={s} value={s}>{t(`statuses.${s}`)}</option>)}
        </Select>
        <Select aria-label={t("employees.department")} value={department} onChange={(e) => reset(setDepartment)(e.target.value)}>
          <option value="">{t("employees.allDepartments")}</option>
          {departments.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </Select>
        <Select aria-label={t("employees.location")} value={location} onChange={(e) => reset(setLocation)(e.target.value)}>
          <option value="">{t("employees.allLocations")}</option>
          {locations.data?.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
        </Select>
      </div>
      {list.isError && <Alert>{t("common.genericError")}</Alert>}
      <Card className="overflow-x-auto p-0">
        <table className="w-full text-left text-sm" data-testid="employee-table">
          <thead className="bg-slate-50 text-slate-500">
            <tr>
              {["number", "name", "jobTitle", "department", "location", "manager"].map((c) => <th key={c} className="px-4 py-2">{t(`employees.${c}`)}</th>)}
              <th className="px-4 py-2">{t("common.status")}</th>
            </tr>
          </thead>
          <tbody>
            {list.data?.items.map((e) => (
              <tr key={e.id} className="border-t border-slate-100" data-testid={`employee-row-${e.employee_number}`}>
                <td className="px-4 py-2 text-slate-500">{e.employee_number}</td>
                <td className="px-4 py-2">
                  <Link className="font-medium text-indigo-700 hover:underline" href={`/employees/${e.id}`}>{e.full_name}</Link>
                  {e.work_email && <div className="text-xs text-slate-500">{e.work_email}</div>}
                </td>
                <td className="px-4 py-2">{e.job_title?.name ?? "—"}</td>
                <td className="px-4 py-2">{e.department?.name ?? "—"}</td>
                <td className="px-4 py-2">{e.location?.name ?? "—"}</td>
                <td className="px-4 py-2">{e.manager?.full_name ?? "—"}</td>
                <td className="px-4 py-2"><Badge tone={e.status === "active" ? "green" : e.status === "on_leave" ? "amber" : "slate"}>{t(`statuses.${e.status as "active"}`)}</Badge></td>
              </tr>
            ))}
          </tbody>
        </table>
        {list.data?.items.length === 0 && <p className="p-4 text-sm text-slate-500">{t("employees.empty")}</p>}
      </Card>
      {list.data && <Pager total={list.data.total} limit={LIMIT} offset={offset} onChange={setOffset} />}
    </div>
  );
}
