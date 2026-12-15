"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useParams, useRouter } from "next/navigation";
import { EmployeeForm, type EmployeeDetail } from "@/components/employee-form";
import { Alert } from "@/components/ui";
import { rawJson } from "@/lib/api/client";
import { errorMessage } from "@/lib/errors";
import { can, useMe } from "@/lib/me";

export default function EditEmployeePage() {
  const t = useTranslations();
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const { data: me } = useMe();
  const emp = useQuery({ queryKey: ["employee", id], queryFn: () => rawJson<EmployeeDetail>(`/api/employees/${id}`) });
  const save = useMutation({
    mutationFn: (payload: Record<string, unknown>) => rawJson<EmployeeDetail>(`/api/employees/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["employee", id] });
      qc.invalidateQueries({ queryKey: ["employees"] });
      router.push(`/employees/${id}`);
    },
  });
  if (!me || !emp.data) return <p>{t("common.loading")}</p>;
  if (!can(me, "employees:manage")) return <Alert tone="info">{t("common.noAccess")}</Alert>;
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">{t("employees.editTitle")}: {emp.data.full_name}</h1>
      <EmployeeForm mode="update" initial={emp.data} canPersonal={emp.data.access.personal}
        canPayroll={emp.data.access.payroll && emp.data.access.compensation_manage} submitting={save.isPending}
        error={save.error ? errorMessage(save.error, (k) => t(k), (k) => t.has(k)) : null} onSubmit={(p) => save.mutate(p)} />
    </div>
  );
}
