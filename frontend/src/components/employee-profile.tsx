"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";
import { Alert, Badge, Button, Card, Field, Input, Select } from "@/components/ui";
import { ApiError, rawFetch, rawJson } from "@/lib/api/client";
import { errorMessage } from "@/lib/errors";
import { useMe } from "@/lib/me";
import type { components } from "@/lib/api/schema";
import type { EmployeeDetail } from "./employee-form";

type Comp = components["schemas"]["CompensationOut"];
type Doc = components["schemas"]["DocumentOut"];
type Change = components["schemas"]["EmployeeChangeOut"];

function useErr() {
  const t = useTranslations();
  return (e: unknown) => {
    if (e instanceof ApiError && t.has(`docs.errors.${e.code}`)) return t(`docs.errors.${e.code}`);
    return errorMessage(e, (k) => t(k), (k) => t.has(k));
  };
}

function Dl({ rows }: { rows: [string, React.ReactNode][] }) {
  return (
    <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2 lg:grid-cols-3">
      {rows.map(([k, v]) => (
        <div key={k}>
          <dt className="text-xs uppercase tracking-wide text-slate-500">{k}</dt>
          <dd className="text-sm">{v === null || v === undefined || v === "" ? "—" : v}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Overview({ e }: { e: EmployeeDetail }) {
  const t = useTranslations();
  const fmt = useFormatter();
  const qc = useQueryClient();
  const err = useErr();
  const f = (k: string) => t(`employees.fields.${k}`);
  const date = (d: string | null) => (d ? fmt.dateTime(new Date(d + "T00:00:00"), { dateStyle: "medium" }) : null);
  const members = useQuery({
    queryKey: ["members-all"],
    queryFn: () => rawJson<{ items: { user_id: string; email: string; full_name: string }[] }>("/api/users?limit=200"),
    enabled: e.access.manage,
  });
  const [userId, setUserId] = useState("");
  const link = useMutation({
    mutationFn: (uid: string | null) => rawJson(`/api/employees/${e.id}/link-user`, { method: "POST", body: JSON.stringify({ user_id: uid }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["employee", e.id] }),
  });
  return (
    <Card className="space-y-6">
      <Dl rows={[
        [f("employee_number"), e.employee_number], [f("work_email"), e.work_email],
        [f("status"), <Badge key="s" tone={e.status === "active" ? "green" : e.status === "on_leave" ? "amber" : "slate"}>{t(`statuses.${e.status as "active"}`)}</Badge>],
        [f("job_title_id"), e.job_title?.name], [f("department_id"), e.department?.name], [f("location_id"), e.location?.name],
        [f("cost_center_id"), e.cost_center?.name], [f("manager_id"), e.manager?.full_name],
        [f("hire_date"), date(e.hire_date)],
        [f("employment_type"), t(`enums.employment_type.${e.employment_type}` as "enums.employment_type.full_time")],
        [f("contract_type"), e.contract_type ? t(`enums.contract_type.${e.contract_type}` as "enums.contract_type.indefinite") : null],
        [f("work_schedule"), e.work_schedule ? t(`enums.work_schedule.${e.work_schedule}` as "enums.work_schedule.day") : null],
        ...(e.status === "terminated" ? ([[f("termination_date"), date(e.termination_date)], [f("termination_reason"), e.termination_reason]] as [string, React.ReactNode][]) : []),
      ]} />
      {e.access.manage && (
        <div className="border-t border-slate-100 pt-4">
          {link.error && <div className="mb-2"><Alert>{err(link.error)}</Alert></div>}
          {e.user_id ? (
            <div className="flex items-center gap-3 text-sm">
              <Badge tone="green">{t("employees.hasLogin")}</Badge>
              <Button variant="secondary" onClick={() => link.mutate(null)}>{t("employees.unlink")}</Button>
            </div>
          ) : (
            <div className="flex items-end gap-2">
              <div className="w-72">
                <Field label={t("employees.noLogin")} htmlFor="link-user">
                  <Select id="link-user" value={userId} onChange={(ev) => setUserId(ev.target.value)}>
                    <option value="">—</option>
                    {members.data?.items.map((m) => <option key={m.user_id} value={m.user_id}>{m.full_name} ({m.email})</option>)}
                  </Select>
                </Field>
              </div>
              <Button disabled={!userId} onClick={() => link.mutate(userId)}>{t("employees.linkLogin")}</Button>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}

export function PersonalTab({ e }: { e: EmployeeDetail }) {
  const t = useTranslations();
  const fmt = useFormatter();
  const qc = useQueryClient();
  const err = useErr();
  const p = e.personal!;
  const f = (k: string) => t(`employees.fields.${k}`);
  const [contacts, setContacts] = useState(p.emergency_contacts.map(({ name, relationship, phone }) => ({ name, relationship, phone })));
  const save = useMutation({
    mutationFn: () => rawJson(`/api/employees/${e.id}/emergency-contacts`, { method: "PUT", body: JSON.stringify({ contacts }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["employee", e.id] }),
  });
  const upd = (i: number, k: "name" | "relationship" | "phone", v: string) => setContacts(contacts.map((c, j) => (j === i ? { ...c, [k]: v } : c)));
  return (
    <div className="space-y-4">
      <Card className="space-y-3">
        <p className="text-xs text-slate-500">{t("employees.sensitiveNote")}</p>
        <Dl rows={[
          [f("personal_email"), p.personal_email], [f("phone"), p.phone],
          [f("birth_date"), p.birth_date ? fmt.dateTime(new Date(p.birth_date + "T00:00:00"), { dateStyle: "long" }) : null],
          [f("curp"), p.curp && <code data-testid="curp">{p.curp}</code>], [f("rfc"), p.rfc], [f("nss"), p.nss],
          [f("nationality"), p.nationality], [f("street"), p.street], [f("neighborhood"), p.neighborhood],
          [f("city"), p.city], [f("state"), p.state], [f("postal_code"), p.postal_code], [f("country"), p.country],
        ]} />
      </Card>
      <Card>
        <h3 className="mb-3 font-semibold">{t("employees.emergency")}</h3>
        {save.error && <div className="mb-2"><Alert>{err(save.error)}</Alert></div>}
        {contacts.length === 0 && <p className="text-sm text-slate-500">—</p>}
        <ul className="space-y-2">
          {contacts.map((c, i) => (
            <li key={i} className="grid grid-cols-1 gap-2 sm:grid-cols-4">
              {e.access.manage ? (
                <>
                  <Input aria-label={t("employees.contactName")} value={c.name} onChange={(ev) => upd(i, "name", ev.target.value)} />
                  <Input aria-label={t("employees.relationship")} value={c.relationship} onChange={(ev) => upd(i, "relationship", ev.target.value)} />
                  <Input aria-label={f("phone")} value={c.phone} onChange={(ev) => upd(i, "phone", ev.target.value)} />
                  <Button variant="danger" onClick={() => setContacts(contacts.filter((_, j) => j !== i))}>{t("common.remove")}</Button>
                </>
              ) : (
                <span className="text-sm sm:col-span-4">{c.name} · {c.relationship} · {c.phone}</span>
              )}
            </li>
          ))}
        </ul>
        {e.access.manage && (
          <div className="mt-3 flex gap-2">
            <Button variant="secondary" onClick={() => setContacts([...contacts, { name: "", relationship: "", phone: "" }])}>{t("employees.addContact")}</Button>
            <Button disabled={save.isPending || contacts.some((c) => !c.name || !c.relationship || !c.phone)} onClick={() => save.mutate()}>{t("common.save")}</Button>
          </div>
        )}
      </Card>
    </div>
  );
}

export function PayrollTab({ e }: { e: EmployeeDetail }) {
  const t = useTranslations();
  const fmt = useFormatter();
  const qc = useQueryClient();
  const err = useErr();
  const { data: me } = useMe();
  const currency = me?.company.currency ?? "MXN";
  const money = (v: string | null | undefined) => (v ? fmt.number(Number(v), { style: "currency", currency }) : null);
  const p = e.payroll!;
  const f = (k: string) => t(`employees.fields.${k}`);
  const history = useQuery({ queryKey: ["compensation", e.id], queryFn: () => rawJson<Comp[]>(`/api/employees/${e.id}/compensation`) });
  const [form, setForm] = useState({ effective_date: "", daily_salary: "", sbc_daily: "", reason: "" });
  const add = useMutation({
    mutationFn: () =>
      rawJson(`/api/employees/${e.id}/compensation`, {
        method: "POST",
        body: JSON.stringify({ effective_date: form.effective_date, daily_salary: Number(form.daily_salary), sbc_daily: form.sbc_daily ? Number(form.sbc_daily) : null, reason: form.reason || null }),
      }),
    onSuccess: () => {
      setForm({ effective_date: "", daily_salary: "", sbc_daily: "", reason: "" });
      qc.invalidateQueries({ queryKey: ["compensation", e.id] });
      qc.invalidateQueries({ queryKey: ["employee", e.id] });
    },
  });
  const cur = p.current_compensation;
  return (
    <div className="space-y-4">
      <Card className="space-y-3">
        <p className="text-xs text-slate-500">{t("employees.sensitiveNote")}</p>
        <Dl rows={[
          [t("employees.currentSalary"), cur ? <strong data-testid="current-salary">{money(cur.daily_salary)}</strong> : t("employees.noSalary")],
          [f("sbc_daily"), money(cur?.sbc_daily)],
          [f("pay_frequency"), p.pay_frequency ? t(`enums.pay_frequency.${p.pay_frequency}` as "enums.pay_frequency.weekly") : null],
          [f("bank_name"), p.bank_name], [f("clabe"), p.clabe],
          [f("infonavit_credit_number"), p.infonavit_credit_number],
          [f("infonavit_discount_type"), p.infonavit_discount_type ? t(`enums.infonavit_type.${p.infonavit_discount_type}` as "enums.infonavit_type.vsm") : null],
          [f("infonavit_discount_value"), p.infonavit_discount_value], [f("fonacot_credit_number"), p.fonacot_credit_number],
        ]} />
      </Card>
      <Card>
        <h3 className="mb-3 font-semibold">{t("employees.salaryHistory")}</h3>
        <table className="w-full text-left text-sm">
          <thead className="text-slate-500"><tr>
            <th className="py-1">{f("effective_date")}</th><th>{f("daily_salary")}</th><th>{f("sbc_daily")}</th><th>{f("reason")}</th></tr></thead>
          <tbody>
            {history.data?.map((h) => (
              <tr key={h.id} className="border-t border-slate-100">
                <td className="py-1">{fmt.dateTime(new Date(h.effective_date + "T00:00:00"), { dateStyle: "medium" })}</td>
                <td>{money(h.daily_salary)}</td><td>{money(h.sbc_daily) ?? "—"}</td><td>{h.reason ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {e.access.compensation_manage && (
          <form className="mt-4 grid gap-3 border-t border-slate-100 pt-4 sm:grid-cols-5" onSubmit={(ev) => { ev.preventDefault(); add.mutate(); }}>
            <div className="sm:col-span-5 text-sm font-medium">{t("employees.addSalary")}</div>
            {add.error && <div className="sm:col-span-5"><Alert>{err(add.error)}</Alert></div>}
            <Field label={f("effective_date")} htmlFor="comp-date"><Input id="comp-date" type="date" required value={form.effective_date} onChange={(ev) => setForm({ ...form, effective_date: ev.target.value })} /></Field>
            <Field label={f("daily_salary")} htmlFor="comp-salary"><Input id="comp-salary" inputMode="decimal" required value={form.daily_salary} onChange={(ev) => setForm({ ...form, daily_salary: ev.target.value })} /></Field>
            <Field label={f("sbc_daily")} htmlFor="comp-sbc"><Input id="comp-sbc" inputMode="decimal" value={form.sbc_daily} onChange={(ev) => setForm({ ...form, sbc_daily: ev.target.value })} /></Field>
            <Field label={f("reason")} htmlFor="comp-reason"><Input id="comp-reason" value={form.reason} onChange={(ev) => setForm({ ...form, reason: ev.target.value })} /></Field>
            <div className="flex items-end"><Button type="submit" disabled={add.isPending}>{t("employees.addSalary")}</Button></div>
          </form>
        )}
      </Card>
    </div>
  );
}

export function DocumentsTab({ e }: { e: EmployeeDetail }) {
  const t = useTranslations();
  const fmt = useFormatter();
  const qc = useQueryClient();
  const err = useErr();
  const docs = useQuery({ queryKey: ["documents", e.id], queryFn: () => rawJson<Doc[]>(`/api/employees/${e.id}/documents`) });
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("other");
  const [expires, setExpires] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const upload = useMutation({
    mutationFn: async () => {
      const q = new URLSearchParams({ title, filename: file!.name, category });
      if (expires) q.set("expires_on", expires);
      await rawFetch(`/api/employees/${e.id}/documents?${q}`, { method: "POST", body: file!, headers: { "Content-Type": "application/octet-stream" } });
    },
    onSuccess: () => {
      setTitle(""); setFile(null); setExpires("");
      qc.invalidateQueries({ queryKey: ["documents", e.id] });
      qc.invalidateQueries({ queryKey: ["expiring-docs"] });
    },
  });
  const remove = useMutation({
    mutationFn: (id: string) => rawJson(`/api/documents/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["documents", e.id] }),
  });
  const canManage = e.access.manage;
  return (
    <div className="space-y-4">
      <Card>
        {remove.error && <div className="mb-2"><Alert>{err(remove.error)}</Alert></div>}
        {docs.data?.length === 0 && <p className="text-sm text-slate-500">{t("docs.none")}</p>}
        <ul className="divide-y divide-slate-100 text-sm">
          {docs.data?.map((d) => (
            <li key={d.id} className="flex flex-wrap items-center justify-between gap-2 py-2" data-testid={`doc-${d.title}`}>
              <div>
                <div className="font-medium">{d.title} <Badge>{t(`enums.doc_category.${d.category}` as "enums.doc_category.other")}</Badge></div>
                <div className="text-xs text-slate-500">
                  {d.filename} · {Math.max(1, Math.round(d.size_bytes / 1024))} KB · {t("docs.uploaded", { date: fmt.dateTime(new Date(d.uploaded_at), { dateStyle: "medium" }) })}
                  {d.expires_on && <> · {t("docs.expires")} {fmt.dateTime(new Date(d.expires_on + "T00:00:00"), { dateStyle: "medium" })}</>}
                </div>
              </div>
              <div className="flex gap-2">
                <a className="rounded-md border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-50" href={`/api/documents/${d.id}/download`}>{t("docs.download")}</a>
                {canManage && <Button variant="danger" onClick={() => window.confirm(t("docs.confirmDelete")) && remove.mutate(d.id)}>{t("common.remove")}</Button>}
              </div>
            </li>
          ))}
        </ul>
      </Card>
      {canManage && (
        <Card>
          <h3 className="mb-3 font-semibold">{t("docs.upload")}</h3>
          {upload.error && <div className="mb-2"><Alert>{err(upload.error)}</Alert></div>}
          <form className="grid gap-3 sm:grid-cols-4" onSubmit={(ev) => { ev.preventDefault(); if (file) upload.mutate(); }}>
            <Field label={t("docs.docTitle")} htmlFor="doc-title"><Input id="doc-title" required value={title} onChange={(ev) => setTitle(ev.target.value)} /></Field>
            <Field label={t("docs.category")} htmlFor="doc-cat">
              <Select id="doc-cat" value={category} onChange={(ev) => setCategory(ev.target.value)}>
                {["contract", "identification", "tax", "medical", "other"].map((c) => <option key={c} value={c}>{t(`enums.doc_category.${c}` as "enums.doc_category.other")}</option>)}
              </Select>
            </Field>
            <Field label={t("docs.expires")} htmlFor="doc-exp"><Input id="doc-exp" type="date" value={expires} onChange={(ev) => setExpires(ev.target.value)} /></Field>
            <Field label={t("docs.file")} htmlFor="doc-file"><Input id="doc-file" type="file" accept="application/pdf,image/png,image/jpeg" required onChange={(ev) => setFile(ev.target.files?.[0] ?? null)} /></Field>
            <div className="sm:col-span-4"><Button type="submit" disabled={upload.isPending || !file}>{t("docs.upload")}</Button></div>
          </form>
        </Card>
      )}
    </div>
  );
}

export function HistoryTab({ e }: { e: EmployeeDetail }) {
  const t = useTranslations();
  const fmt = useFormatter();
  const hist = useQuery({ queryKey: ["history", e.id], queryFn: () => rawJson<Change[]>(`/api/employees/${e.id}/history`) });
  const show = (v: unknown) => (v === null || v === undefined ? "—" : String(v));
  return (
    <Card>
      {hist.data?.length === 0 && <p className="text-sm text-slate-500">{t("employees.historyEmpty")}</p>}
      <ul className="space-y-3 text-sm">
        {hist.data?.map((h) => (
          <li key={h.id} className="border-b border-slate-100 pb-2" data-testid="history-entry">
            <div className="text-xs text-slate-500">
              {fmt.dateTime(new Date(h.changed_at), { dateStyle: "medium", timeStyle: "short" })}
              {h.changed_by_email && <> · {t("employees.by", { who: h.changed_by_email })}</>}
            </div>
            <ul className="mt-1 space-y-0.5">
              {Object.entries(h.changes).map(([k, v]) => (
                <li key={k}>
                  {k === "event" ? t("employees.created2") : (
                    <>
                      <code className="text-xs">{k}</code>:{" "}
                      {Array.isArray(v) ? <>{show(v[0])} → <strong>{show(v[1])}</strong></> : t("employees.changedValue")}
                    </>
                  )}
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
    </Card>
  );
}
