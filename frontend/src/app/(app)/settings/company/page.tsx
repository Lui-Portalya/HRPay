"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Alert, Button, Card, Field, Input, Select } from "@/components/ui";
import { api, unwrap } from "@/lib/api/client";
import { can, useMe, useSetMe } from "@/lib/me";

const schema = z.object({
  name: z.string().min(2),
  locale: z.enum(["en", "es-MX"]),
  timezone: z.string().min(1),
  currency: z.string().regex(/^[A-Z]{3}$/),
});

export default function CompanySettingsPage() {
  const t = useTranslations();
  const { data: me } = useMe();
  const setMe = useSetMe();
  const editable = can(me, "company:update");
  const form = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    values: me && {
      name: me.company.name,
      locale: me.company.locale as "en" | "es-MX",
      timezone: me.company.timezone,
      currency: me.company.currency,
    },
  });
  const save = useMutation({
    mutationFn: (body: z.infer<typeof schema>) => unwrap(api.PATCH("/api/company", { body })),
    onSuccess: (company) => me && setMe({ ...me, company }),
  });
  if (!me) return null;
  return (
    <Card className="max-w-xl">
      <h1 className="mb-4 text-xl font-semibold">{t("company.title")}</h1>
      {!editable && <div className="mb-4"><Alert tone="info">{t("company.readOnly")}</Alert></div>}
      <form className="space-y-4" onSubmit={form.handleSubmit((v) => save.mutate(v))} noValidate>
        {save.isError && <Alert>{t("common.genericError")}</Alert>}
        {save.isSuccess && <Alert tone="success">{t("common.saved")}</Alert>}
        <Field label={t("company.name")} htmlFor="name" error={form.formState.errors.name?.message}>
          <Input id="name" disabled={!editable} {...form.register("name")} />
        </Field>
        <Field label={t("company.locale")} htmlFor="locale">
          <Select id="locale" disabled={!editable} {...form.register("locale")}>
            <option value="en">English</option>
            <option value="es-MX">Español (MX)</option>
          </Select>
        </Field>
        <Field label={t("company.timezone")} htmlFor="timezone">
          <Input id="timezone" disabled={!editable} {...form.register("timezone")} />
        </Field>
        <Field label={t("company.currency")} htmlFor="currency" error={form.formState.errors.currency?.message}>
          <Input id="currency" disabled={!editable} maxLength={3} {...form.register("currency")} />
        </Field>
        {editable && <Button type="submit" disabled={save.isPending}>{t("common.save")}</Button>}
      </form>
    </Card>
  );
}
