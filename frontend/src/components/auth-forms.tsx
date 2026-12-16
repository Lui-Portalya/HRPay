"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Alert, Button, Card, Field, Input } from "@/components/ui";
import { api, unwrap } from "@/lib/api/client";
import { errorMessage } from "@/lib/errors";
import { useSetMe } from "@/lib/me";

function useErr() {
  const t = useTranslations();
  return (e: unknown) => errorMessage(e, (k) => t(k), (k) => t.has(k));
}

// ---------------------------------------------------------------- login
export function LoginForm() {
  const t = useTranslations();
  const err = useErr();
  const router = useRouter();
  const setMe = useSetMe();
  const schema = z.object({
    email: z.string().email(t("validation.email")),
    password: z.string().min(1, t("validation.required")),
  });
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  const login = useMutation({
    mutationFn: (body: z.infer<typeof schema>) => unwrap(api.POST("/api/auth/login", { body })),
    onSuccess: (me) => {
      setMe(me);
      router.push("/dashboard");
    },
  });
  return (
    <Card>
      <h1 className="mb-4 text-lg font-semibold">{t("auth.loginTitle")}</h1>
      <form className="space-y-4" onSubmit={form.handleSubmit((v) => login.mutate(v))} noValidate>
        {login.error && <Alert>{err(login.error)}</Alert>}
        <Field label={t("common.email")} htmlFor="email" error={form.formState.errors.email?.message}>
          <Input id="email" type="email" autoComplete="email" {...form.register("email")} />
        </Field>
        <Field label={t("common.maskedFieldLabel")} htmlFor="password" error={form.formState.errors.password?.message}>
          <Input id="password" type="password" autoComplete="current-password" {...form.register("password")} />
        </Field>
        <Button type="submit" className="w-full" disabled={login.isPending}>
          {t("auth.loginSubmit")}
        </Button>
      </form>
      <div className="mt-4 space-y-1 text-sm text-slate-600">
        <p><Link className="text-indigo-600 hover:underline" href="/forgot-password">{t("auth.forgot")}</Link></p>
        <p>{t("auth.noAccount")} <Link className="text-indigo-600 hover:underline" href="/signup">{t("auth.createAccount")}</Link></p>
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------- signup
export function SignupForm() {
  const t = useTranslations();
  const err = useErr();
  const router = useRouter();
  const setMe = useSetMe();
  const schema = z.object({
    company_name: z.string().min(2, t("validation.required")),
    full_name: z.string().min(1, t("validation.required")),
    email: z.string().email(t("validation.email")),
    password: z.string().min(10, t("validation.passwordMin")),
  });
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  const signup = useMutation({
    mutationFn: (body: z.infer<typeof schema>) => unwrap(api.POST("/api/auth/signup", { body })),
    onSuccess: (me) => {
      setMe(me);
      router.push("/dashboard");
    },
  });
  const e = form.formState.errors;
  return (
    <Card>
      <h1 className="mb-4 text-lg font-semibold">{t("auth.signupTitle")}</h1>
      <form className="space-y-4" onSubmit={form.handleSubmit((v) => signup.mutate(v))} noValidate>
        {signup.error && <Alert>{err(signup.error)}</Alert>}
        <Field label={t("auth.companyName")} htmlFor="company_name" error={e.company_name?.message}>
          <Input id="company_name" autoComplete="organization" {...form.register("company_name")} />
        </Field>
        <Field label={t("auth.fullName")} htmlFor="full_name" error={e.full_name?.message}>
          <Input id="full_name" autoComplete="name" {...form.register("full_name")} />
        </Field>
        <Field label={t("common.email")} htmlFor="email" error={e.email?.message}>
          <Input id="email" type="email" autoComplete="email" {...form.register("email")} />
        </Field>
        <Field label={t("common.maskedFieldLabel")} htmlFor="password" error={e.password?.message}>
          <Input id="password" type="password" autoComplete="new-password" {...form.register("password")} />
        </Field>
        <Button type="submit" className="w-full" disabled={signup.isPending}>
          {t("auth.signupSubmit")}
        </Button>
      </form>
      <p className="mt-4 text-sm text-slate-600">
        {t("auth.haveAccount")} <Link className="text-indigo-600 hover:underline" href="/login">{t("auth.signIn")}</Link>
      </p>
    </Card>
  );
}

// ---------------------------------------------------------------- accept invite
export function AcceptInviteForm() {
  const t = useTranslations();
  const err = useErr();
  const router = useRouter();
  const setMe = useSetMe();
  const token = useSearchParams().get("token") ?? "";
  const lookup = useQuery({
    queryKey: ["invitation", token],
    queryFn: () => unwrap(api.GET("/api/auth/invitation", { params: { query: { token } } })),
    enabled: token.length >= 10,
    retry: false,
  });
  const existing = lookup.data?.user_exists ?? false;
  const schema = z.object({
    full_name: z.string().optional(),
    password: z.string().min(1, t("validation.required")),
  });
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  const accept = useMutation({
    mutationFn: (v: z.infer<typeof schema>) =>
      unwrap(api.POST("/api/auth/accept-invite", { body: { token, full_name: v.full_name || null, password: v.password } })),
    onSuccess: (me) => {
      setMe(me);
      router.push("/dashboard");
    },
  });
  if (token.length < 10 || lookup.isError) return <Alert>{t("auth.inviteInvalid")}</Alert>;
  if (!lookup.data) return <p>{t("common.loading")}</p>;
  return (
    <Card>
      <h1 className="mb-1 text-lg font-semibold">{t("auth.inviteTitle", { company: lookup.data.company_name })}</h1>
      <p className="mb-4 text-sm text-slate-600">
        {t("auth.inviteIntro", { role: t(`roles.${lookup.data.role}`), email: lookup.data.email })}
      </p>
      <form className="space-y-4" onSubmit={form.handleSubmit((v) => accept.mutate(v))} noValidate>
        {accept.error && <Alert>{err(accept.error)}</Alert>}
        {existing ? (
          <Alert tone="info">{t("auth.inviteExisting")}</Alert>
        ) : (
          <Field label={t("auth.fullName")} htmlFor="full_name">
            <Input id="full_name" autoComplete="name" {...form.register("full_name")} />
          </Field>
        )}
        <Field label={t("common.maskedFieldLabel")} htmlFor="password" error={form.formState.errors.password?.message}>
          <Input id="password" type="password" autoComplete={existing ? "current-password" : "new-password"} {...form.register("password")} />
        </Field>
        <Button type="submit" className="w-full" disabled={accept.isPending}>
          {t("auth.inviteSubmit")}
        </Button>
      </form>
    </Card>
  );
}

// ---------------------------------------------------------------- forgot / reset
export function ForgotPasswordForm() {
  const t = useTranslations();
  const schema = z.object({ email: z.string().email(t("validation.email")) });
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  const req = useMutation({
    mutationFn: (body: z.infer<typeof schema>) => unwrap(api.POST("/api/auth/password-reset/request", { body })),
  });
  return (
    <Card>
      <h1 className="mb-1 text-lg font-semibold">{t("auth.forgotTitle")}</h1>
      <p className="mb-4 text-sm text-slate-600">{t("auth.forgotIntro")}</p>
      {req.isSuccess ? (
        <div className="space-y-2">
          <Alert tone="success">{t("auth.forgotSent")}</Alert>
          {req.data.reset_url && (
            <p className="break-all text-xs text-slate-500">
              {t("auth.devLink")} <a className="text-indigo-600 underline" href={req.data.reset_url}>{req.data.reset_url}</a>
            </p>
          )}
        </div>
      ) : (
        <form className="space-y-4" onSubmit={form.handleSubmit((v) => req.mutate(v))} noValidate>
          <Field label={t("common.email")} htmlFor="email" error={form.formState.errors.email?.message}>
            <Input id="email" type="email" autoComplete="email" {...form.register("email")} />
          </Field>
          <Button type="submit" className="w-full" disabled={req.isPending}>{t("auth.forgotSubmit")}</Button>
        </form>
      )}
      <p className="mt-4 text-sm"><Link className="text-indigo-600 hover:underline" href="/login">{t("auth.signIn")}</Link></p>
    </Card>
  );
}

export function ResetPasswordForm() {
  const t = useTranslations();
  const err = useErr();
  const token = useSearchParams().get("token") ?? "";
  const schema = z.object({ password: z.string().min(10, t("validation.passwordMin")) });
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  const confirm = useMutation({
    mutationFn: (v: z.infer<typeof schema>) =>
      unwrap(api.POST("/api/auth/password-reset/confirm", { body: { token, password: v.password } })),
  });
  return (
    <Card>
      <h1 className="mb-4 text-lg font-semibold">{t("auth.resetTitle")}</h1>
      {confirm.isSuccess ? (
        <div className="space-y-2">
          <Alert tone="success">{t("auth.resetDone")}</Alert>
          <Link className="text-sm text-indigo-600 hover:underline" href="/login">{t("auth.signIn")}</Link>
        </div>
      ) : (
        <form className="space-y-4" onSubmit={form.handleSubmit((v) => confirm.mutate(v))} noValidate>
          {confirm.error && <Alert>{err(confirm.error)}</Alert>}
          <Field label={t("common.maskedFieldLabel")} htmlFor="password" error={form.formState.errors.password?.message}>
            <Input id="password" type="password" autoComplete="new-password" {...form.register("password")} />
          </Field>
          <Button type="submit" className="w-full" disabled={confirm.isPending}>{t("auth.resetSubmit")}</Button>
        </form>
      )}
    </Card>
  );
}
