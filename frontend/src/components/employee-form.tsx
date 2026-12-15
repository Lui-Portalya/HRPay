"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useTranslations } from "next-intl";
import { useForm, type UseFormRegister } from "react-hook-form";
import { z } from "zod";
import { Alert, Button, Card, Field, Input, Select } from "@/components/ui";
import { useCostCenters, useDepartments, useJobTitles, useLocations } from "@/lib/catalogs";
import type { components } from "@/lib/api/schema";
import { useQuery } from "@tanstack/react-query";
import { api, unwrap } from "@/lib/api/client";

export type EmployeeDetail = components["schemas"]["EmployeeDetail"];

const opt = z.string();
const re = (rx: RegExp, msg: string) => z.string().refine((v) => v === "" || rx.test(v.trim()), msg);

function makeSchema(t: (k: string) => string) {
  return z.object({
    first_name: z.string().min(1, t("validation.required")),
    last_name: z.string().min(1, t("validation.required")),
    mother_last_name: opt,
    employee_number: opt,
    work_email: z.string().refine((v) => v === "" || /^\S+@\S+\.\S+$/.test(v), t("validation.email")),
    status: z.enum(["active", "on_leave", "terminated"]),
    employment_type: z.enum(["full_time", "part_time", "contractor", "intern"]),
    contract_type: opt,
    work_schedule: opt,
    hire_date: z.string().min(1, t("validation.required")),
    termination_date: opt,
    termination_reason: opt,
    department_id: opt, location_id: opt, cost_center_id: opt, job_title_id: opt, manager_id: opt,
    personal_email: z.string().refine((v) => v === "" || /^\S+@\S+\.\S+$/.test(v), t("validation.email")),
    phone: opt, birth_date: opt, nationality: opt, street: opt, neighborhood: opt, city: opt, state: opt, postal_code: opt, country: opt,
    curp: re(/^[A-Z]{4}\d{6}[HMX][A-Z]{2}[A-Z]{3}[A-Z0-9]\d$/i, t("employees.validation.curp")),
    rfc: re(/^[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}$/i, t("employees.validation.rfc")),
    nss: re(/^\d{11}$/, t("employees.validation.nss")),
    pay_frequency: opt, bank_name: opt,
    clabe: re(/^\d{18}$/, t("employees.validation.clabe")),
    infonavit_credit_number: opt, infonavit_discount_type: opt,
    infonavit_discount_value: z.string().refine((v) => v === "" || !Number.isNaN(Number(v)), t("employees.validation.number")),
    fonacot_credit_number: opt,
    daily_salary: z.string().refine((v) => v === "" || Number(v) > 0, t("employees.validation.number")),
    sbc_daily: z.string().refine((v) => v === "" || Number(v) > 0, t("employees.validation.number")),
  });
}
export type FormValues = z.infer<ReturnType<typeof makeSchema>>;

const PERSONAL = ["personal_email", "phone", "birth_date", "nationality", "street", "neighborhood", "city", "state", "postal_code", "country", "curp", "rfc", "nss"] as const;
const PAYROLL = ["pay_frequency", "bank_name", "clabe", "infonavit_credit_number", "infonavit_discount_type", "infonavit_discount_value", "fonacot_credit_number"] as const;
const REFS = ["department_id", "location_id", "cost_center_id", "job_title_id", "manager_id"] as const;
const CORE_TEXT = ["employee_number", "first_name", "last_name", "mother_last_name", "work_email", "status", "employment_type", "contract_type", "work_schedule", "hire_date", "termination_date", "termination_reason"] as const;

const nn = (s: string | undefined) => (s === undefined || s.trim() === "" ? null : s.trim());

export function toDefaults(e?: EmployeeDetail): FormValues {
  const p = (e?.personal ?? {}) as Record<string, string | null>;
  const pay = (e?.payroll ?? {}) as Record<string, string | null>;
  const s = (v: unknown) => (v === null || v === undefined ? "" : String(v));
  return {
    first_name: s(e?.first_name), last_name: s(e?.last_name), mother_last_name: s(e?.mother_last_name),
    employee_number: s(e?.employee_number), work_email: s(e?.work_email),
    status: (e?.status as FormValues["status"]) ?? "active", employment_type: (e?.employment_type as FormValues["employment_type"]) ?? "full_time",
    contract_type: s(e?.contract_type), work_schedule: s(e?.work_schedule), hire_date: s(e?.hire_date),
    termination_date: s(e?.termination_date), termination_reason: s(e?.termination_reason),
    department_id: s(e?.department?.id), location_id: s(e?.location?.id), cost_center_id: s(e?.cost_center?.id),
    job_title_id: s(e?.job_title?.id), manager_id: s(e?.manager?.id),
    personal_email: s(p.personal_email), phone: s(p.phone), birth_date: s(p.birth_date), nationality: s(p.nationality),
    street: s(p.street), neighborhood: s(p.neighborhood), city: s(p.city), state: s(p.state),
    postal_code: s(p.postal_code), country: s(p.country), curp: s(p.curp), rfc: s(p.rfc), nss: s(p.nss),
    pay_frequency: s(pay.pay_frequency), bank_name: s(pay.bank_name), clabe: s(pay.clabe),
    infonavit_credit_number: s(pay.infonavit_credit_number), infonavit_discount_type: s(pay.infonavit_discount_type),
    infonavit_discount_value: s(pay.infonavit_discount_value), fonacot_credit_number: s(pay.fonacot_credit_number),
    daily_salary: "", sbc_daily: "",
  };
}

/** Builds the API payload. Create omits blanks; update sends null to clear a field. */
export function toPayload(v: FormValues, opts: { mode: "create" | "update"; personal: boolean; payroll: boolean }) {
  const update = opts.mode === "update";
  const pick = (keys: readonly string[]) =>
    Object.fromEntries(keys.map((k) => [k, nn(v[k as keyof FormValues] as string)]).filter(([, val]) => update || val !== null));
  const core = pick([...CORE_TEXT, ...REFS]);
  if (update) {
    for (const required of ["first_name", "last_name", "hire_date", "status", "employment_type"]) core[required] = nn(v[required as keyof FormValues] as string) ?? undefined;
    if (!core.employee_number) delete core.employee_number;
  }
  const payload: Record<string, unknown> = { ...core };
  if (opts.personal) {
    const p = pick(PERSONAL);
    if (update || Object.keys(p).length) payload.personal = p;
  }
  if (opts.payroll) {
    const p = pick(PAYROLL);
    if (p.infonavit_discount_value) p.infonavit_discount_value = Number(p.infonavit_discount_value);
    if (update || Object.keys(p).length) payload.payroll = p;
    if (!update && nn(v.daily_salary)) {
      payload.compensation = { effective_date: v.hire_date, daily_salary: Number(v.daily_salary), sbc_daily: nn(v.sbc_daily) ? Number(v.sbc_daily) : null };
    }
  }
  return payload;
}

function Text({ name, label, register, error, type = "text", ...rest }: { name: keyof FormValues; label: string; register: UseFormRegister<FormValues>; error?: string; type?: string } & React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <Field label={label} htmlFor={name} error={error}>
      <Input id={name} type={type} {...rest} {...register(name)} />
    </Field>
  );
}

export function EmployeeForm({
  initial, mode, canPersonal, canPayroll, submitting, error, onSubmit,
}: {
  initial?: EmployeeDetail; mode: "create" | "update"; canPersonal: boolean; canPayroll: boolean;
  submitting?: boolean; error?: string | null; onSubmit: (payload: Record<string, unknown>) => void;
}) {
  const t = useTranslations();
  const schema = makeSchema((k) => t(k));
  const form = useForm<FormValues>({ resolver: zodResolver(schema), defaultValues: toDefaults(initial) });
  const { register, formState: { errors } } = form;
  const departments = useDepartments();
  const locations = useLocations();
  const centers = useCostCenters();
  const titles = useJobTitles();
  const people = useQuery({
    queryKey: ["people-options"],
    queryFn: () => unwrap(api.GET("/api/employees", { params: { query: { limit: 200 } } })),
  });
  const f = (k: string) => t(`employees.fields.${k}`);
  const e = (k: keyof FormValues) => errors[k]?.message as string | undefined;
  const sel = (name: keyof FormValues, label: string, options: { value: string; label: string }[], blank = true) => (
    <Field label={label} htmlFor={name} error={e(name)}>
      <Select id={name} {...register(name)}>
        {blank && <option value="">—</option>}
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </Select>
    </Field>
  );
  const enumOpts = (group: string, values: string[]) => values.map((v) => ({ value: v, label: t(`enums.${group}.${v}`) }));
  const status = form.watch("status");
  const grid = "grid gap-4 sm:grid-cols-2 lg:grid-cols-3";

  return (
    <form onSubmit={form.handleSubmit((v) => onSubmit(toPayload(v, { mode, personal: canPersonal, payroll: canPayroll })))} noValidate className="space-y-6">
      {error && <Alert>{error}</Alert>}
      <Card>
        <h2 className="mb-4 text-lg font-semibold">{t("employees.sections.core")}</h2>
        <div className={grid}>
          <Text name="first_name" label={f("first_name")} register={register} error={e("first_name")} />
          <Text name="last_name" label={f("last_name")} register={register} error={e("last_name")} />
          <Text name="mother_last_name" label={f("mother_last_name")} register={register} />
          <Text name="employee_number" label={f("employee_number")} register={register} />
          <Text name="work_email" label={f("work_email")} register={register} error={e("work_email")} type="email" />
          <Text name="hire_date" label={f("hire_date")} register={register} error={e("hire_date")} type="date" />
          {sel("status", f("status"), (["active", "on_leave", "terminated"] as const).map((s) => ({ value: s, label: t(`statuses.${s}`) })), false)}
          {sel("employment_type", f("employment_type"), enumOpts("employment_type", ["full_time", "part_time", "contractor", "intern"]), false)}
          {sel("contract_type", f("contract_type"), enumOpts("contract_type", ["indefinite", "fixed_term", "project", "initial_training", "probation"]))}
          {sel("work_schedule", f("work_schedule"), enumOpts("work_schedule", ["day", "night", "mixed"]))}
          {sel("department_id", f("department_id"), (departments.data ?? []).map((d) => ({ value: d.id, label: d.name })))}
          {sel("location_id", f("location_id"), (locations.data ?? []).map((d) => ({ value: d.id, label: d.name })))}
          {sel("cost_center_id", f("cost_center_id"), (centers.data ?? []).map((d) => ({ value: d.id, label: `${d.code} · ${d.name}` })))}
          {sel("job_title_id", f("job_title_id"), (titles.data ?? []).map((d) => ({ value: d.id, label: d.name })))}
          {sel("manager_id", f("manager_id"), (people.data?.items ?? []).filter((p) => p.id !== initial?.id).map((p) => ({ value: p.id, label: `${p.full_name} (${p.employee_number})` })))}
          {status === "terminated" && <Text name="termination_date" label={f("termination_date")} register={register} type="date" />}
          {status === "terminated" && <Text name="termination_reason" label={f("termination_reason")} register={register} />}
        </div>
      </Card>

      {canPersonal && (
        <Card>
          <h2 className="mb-1 text-lg font-semibold">{t("employees.sections.personal")}</h2>
          <p className="mb-4 text-xs text-slate-500">{t("employees.sensitiveNote")}</p>
          <div className={grid}>
            {(["personal_email", "phone", "birth_date", "curp", "rfc", "nss", "nationality", "street", "neighborhood", "city", "state", "postal_code", "country"] as const).map((k) => (
              <Text key={k} name={k} label={f(k)} register={register} error={e(k)} type={k === "birth_date" ? "date" : k === "personal_email" ? "email" : "text"} />
            ))}
          </div>
        </Card>
      )}

      {canPayroll && (
        <Card>
          <h2 className="mb-1 text-lg font-semibold">{t("employees.sections.payroll")}</h2>
          <p className="mb-4 text-xs text-slate-500">{t("employees.sensitiveNote")}</p>
          <div className={grid}>
            {sel("pay_frequency", f("pay_frequency"), enumOpts("pay_frequency", ["weekly", "biweekly", "monthly"]))}
            <Text name="bank_name" label={f("bank_name")} register={register} />
            <Text name="clabe" label={f("clabe")} register={register} error={e("clabe")} inputMode="numeric" />
            <Text name="infonavit_credit_number" label={f("infonavit_credit_number")} register={register} />
            {sel("infonavit_discount_type", f("infonavit_discount_type"), enumOpts("infonavit_type", ["percentage", "fixed_amount", "vsm"]))}
            <Text name="infonavit_discount_value" label={f("infonavit_discount_value")} register={register} error={e("infonavit_discount_value")} />
            <Text name="fonacot_credit_number" label={f("fonacot_credit_number")} register={register} />
            {mode === "create" && (
              <>
                <Text name="daily_salary" label={`${t("employees.sections.salary")}: ${f("daily_salary")}`} register={register} error={e("daily_salary")} inputMode="decimal" />
                <Text name="sbc_daily" label={f("sbc_daily")} register={register} error={e("sbc_daily")} inputMode="decimal" />
              </>
            )}
          </div>
        </Card>
      )}
      <Button type="submit" disabled={submitting}>{t("common.save")}</Button>
    </form>
  );
}
