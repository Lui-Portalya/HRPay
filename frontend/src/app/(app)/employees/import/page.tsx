"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useState } from "react";
import { Alert, Button, Card, Field, Input } from "@/components/ui";
import { rawJson } from "@/lib/api/client";
import { errorMessage } from "@/lib/errors";
import { can, useMe } from "@/lib/me";
import type { components } from "@/lib/api/schema";

type Report = components["schemas"]["ImportReport"];

const TEMPLATE =
  "employee_number,first_name,last_name,work_email,hire_date,department,job_title,manager_employee_number\n" +
  "T-001,Test,Boss,boss@company.example.com,2020-01-15,Engineering,Director,\n" +
  "T-002,Test,Report,report@company.example.com,2021-06-01,Engineering,Engineer,T-001\n";

export default function ImportPage() {
  const t = useTranslations();
  const qc = useQueryClient();
  const { data: me } = useMe();
  const [file, setFile] = useState<File | null>(null);
  const [createMissing, setCreateMissing] = useState(false);
  const run = useMutation({
    mutationFn: async (dry: boolean) => {
      const text = await file!.text();
      return rawJson<Report>(`/api/employees/import?dry_run=${dry}&create_missing=${createMissing}`, {
        method: "POST", body: text, headers: { "Content-Type": "text/csv" },
      });
    },
    onSuccess: (r) => {
      if (!r.dry_run) qc.invalidateQueries({ queryKey: ["employees"] });
    },
  });
  if (!me) return null;
  if (!can(me, "employees:manage")) return <Alert tone="info">{t("common.noAccess")}</Alert>;
  const r = run.data;
  const allValid = !!r && r.dry_run && r.total > 0 && r.valid === r.total && !r.header_errors.length;
  return (
    <div className="space-y-4">
      <Link href="/employees" className="text-sm text-indigo-600 hover:underline">← {t("employees.back")}</Link>
      <h1 className="text-2xl font-semibold">{t("import.title")}</h1>
      <Card className="space-y-4">
        <p className="text-sm text-slate-600">{t("import.intro")}</p>
        <a className="text-sm text-indigo-600 underline" download="employees-template.csv" href={`data:text/csv;charset=utf-8,${encodeURIComponent(TEMPLATE)}`}>{t("import.template")}</a>
        {run.error && <Alert>{errorMessage(run.error, (k) => t(k), (k) => t.has(k))}</Alert>}
        <Field label={t("import.file")} htmlFor="csv-file">
          <Input id="csv-file" type="file" accept=".csv,text/csv" onChange={(e) => { setFile(e.target.files?.[0] ?? null); run.reset(); }} />
        </Field>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={createMissing} onChange={(e) => { setCreateMissing(e.target.checked); run.reset(); }} />
          {t("import.createMissing")}
        </label>
        <p className="text-xs text-slate-500">{t("import.allOrNothing")}</p>
        <div className="flex gap-2">
          <Button disabled={!file || run.isPending} onClick={() => run.mutate(true)}>{t("import.validate")}</Button>
          {allValid && <Button variant="secondary" disabled={run.isPending} onClick={() => run.mutate(false)}>{t("import.run", { count: r.total })}</Button>}
        </div>
      </Card>
      {r && r.header_errors.length > 0 && (
        <Alert>
          <p className="font-medium">{t("import.headerErrors")}</p>
          <ul className="list-disc pl-5">{r.header_errors.map((h) => <li key={h}>{h}</li>)}</ul>
        </Alert>
      )}
      {r && !r.dry_run && <Alert tone="success"><span data-testid="import-done">{t("import.done", { count: r.created })}</span></Alert>}
      {r && r.rows.length > 0 && (
        <Card>
          <p className="mb-2 text-sm font-medium" data-testid="import-summary">{t("import.summary", { valid: r.valid, total: r.total })}</p>
          <ul className="space-y-1 text-sm">
            {r.rows.filter((x) => !x.ok).map((x) => (
              <li key={x.row} className="text-red-700">{t("import.row", { row: x.row })}: {x.errors.join("; ")}</li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
