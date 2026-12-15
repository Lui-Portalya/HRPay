"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { LocaleSwitcher } from "@/components/locale-switcher";
import { Button } from "@/components/ui";
import { ApiError, rawFetch, rawJson } from "@/lib/api/client";

export default function PlatformShell({ children }: { children: React.ReactNode }) {
  const t = useTranslations();
  const router = useRouter();
  const qc = useQueryClient();
  const me = useQuery({ queryKey: ["platform-me"], queryFn: () => rawJson<{ email: string }>("/api/platform/me"), retry: false });
  useEffect(() => {
    if (me.error instanceof ApiError && me.error.status === 401) router.replace("/platform/login");
  }, [me.error, router]);
  const logout = useMutation({
    mutationFn: () => rawFetch("/api/platform/auth/logout", { method: "POST" }),
    onSettled: () => {
      qc.clear();
      router.replace("/platform/login");
    },
  });
  if (!me.data) return <p className="p-6">{t("common.loading")}</p>;
  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-700 bg-slate-800 text-white">
        <div className="mx-auto flex max-w-6xl items-center gap-4 px-4 py-3">
          <Link href="/platform" className="font-bold">HRPay · {t("platform.title")}</Link>
          <div className="ml-auto flex items-center gap-3 text-sm">
            <LocaleSwitcher />
            <span data-testid="platform-user" className="text-slate-300">{me.data.email}</span>
            <Button variant="secondary" onClick={() => logout.mutate()}>{t("common.signOut")}</Button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl space-y-4 px-4 py-6">{children}</main>
    </div>
  );
}
