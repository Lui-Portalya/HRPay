"use client";

import { useMutation } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { LocaleSwitcher } from "@/components/locale-switcher";
import { Alert, Button, Card, Field, Input } from "@/components/ui";
import { rawJson } from "@/lib/api/client";
import { errorMessage } from "@/lib/errors";

export default function PlatformLogin() {
  const t = useTranslations();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const login = useMutation({
    mutationFn: () => rawJson("/api/platform/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
    onSuccess: () => router.push("/platform"),
  });
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-4 p-4">
      <div className="w-full max-w-md space-y-4">
        <div className="flex items-center justify-between">
          <span className="text-xl font-bold text-slate-800">HRPay · {t("platform.title")}</span>
          <LocaleSwitcher />
        </div>
        <Card>
          <h1 className="mb-1 text-lg font-semibold">{t("platform.loginTitle")}</h1>
          <p className="mb-4 text-sm text-slate-500">{t("platform.loginNote")}</p>
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); login.mutate(); }}>
            {login.error && <Alert>{errorMessage(login.error, (k) => t(k), (k) => t.has(k))}</Alert>}
            <Field label={t("common.email")} htmlFor="email"><Input id="email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
            <Field label={t("common.maskedFieldLabel")} htmlFor="password"><Input id="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
            <Button type="submit" className="w-full" disabled={login.isPending}>{t("auth.signIn")}</Button>
          </form>
        </Card>
      </div>
    </main>
  );
}
