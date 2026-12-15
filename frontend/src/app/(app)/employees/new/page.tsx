"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { EmployeeForm } from "@/components/employee-form";
import { Alert } from "@/components/ui";
import { rawJson } from "@/lib/api/client";
import { errorMessage } from "@/lib/errors";
import { can, useMe } from "@/lib/me";

export default function NewEmployeePage() {
  const t = useTranslations();
  const router = useRouter();
  const qc = useQueryClient();
  const { data: me } = useMe();
  const create = useMutation({
    mutationFn: (payload: Record<string, unknown>) => rawJson<{ id: string }>("/api/employees", { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: (e) => {
      qc.invalidateQueries({ queryKey: ["employees"] });
      router.push(`/employees/${e.id}`);
    },
  });
  if (!me) return null;
  if (!can(me, "employees:manage")) return <Alert tone="info">{t("common.noAccess")}</Alert>;
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">{t("employees.newTitle")}</h1>
      <EmployeeForm mode="create" canPersonal canPayroll={can(me, "compensation:manage")} submitting={create.isPending}
        error={create.error ? errorMessage(create.error, (k) => t(k), (k) => t.has(k)) : null} onSubmit={(p) => create.mutate(p)} />
    </div>
  );
}
