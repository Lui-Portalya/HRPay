"use client";

import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { Alert } from "@/components/ui";
import { useMe } from "@/lib/me";

export default function MyProfileRedirect() {
  const t = useTranslations();
  const router = useRouter();
  const { data: me } = useMe();
  useEffect(() => {
    if (me?.employee_id) router.replace(`/employees/${me.employee_id}`);
  }, [me, router]);
  if (me && !me.employee_id) return <Alert tone="info">{t("employees.noLogin")}</Alert>;
  return <p>{t("common.loading")}</p>;
}
