"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";
import { Pager } from "@/components/pager";
import { Alert, Badge, Button, Card, Field, Input, Select } from "@/components/ui";
import { api, unwrap } from "@/lib/api/client";
import { errorMessage } from "@/lib/errors";
import { can, useMe } from "@/lib/me";

const ROLES = ["owner", "hr_admin", "manager", "employee", "payroll", "auditor"] as const;
const LIMIT = 20;

export default function UsersPage() {
  const t = useTranslations();
  const fmt = useFormatter();
  const qc = useQueryClient();
  const { data: me } = useMe();
  const [offset, setOffset] = useState(0);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<string>("employee");
  const manage = can(me, "users:manage");
  const invite = can(me, "invitations:manage");
  const isOwner = me?.role === "owner";
  const cid = me?.company.id;
  const err = (e: unknown) => errorMessage(e, (k) => t(k), (k) => t.has(k));

  const members = useQuery({
    queryKey: ["members", cid, offset],
    queryFn: () => unwrap(api.GET("/api/users", { params: { query: { limit: LIMIT, offset } } })),
    enabled: !!cid,
  });
  const invites = useQuery({
    queryKey: ["invitations", cid],
    queryFn: () => unwrap(api.GET("/api/invitations")),
    enabled: !!cid && invite,
  });
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["members", cid] });
    qc.invalidateQueries({ queryKey: ["invitations", cid] });
  };
  const update = useMutation({
    mutationFn: (v: { id: string; role?: string; status?: "active" | "suspended" }) =>
      unwrap(api.PATCH("/api/users/{membership_id}", { params: { path: { membership_id: v.id } }, body: { role: v.role, status: v.status } })),
    onSettled: refresh,
  });
  const remove = useMutation({
    mutationFn: (id: string) => unwrap(api.DELETE("/api/users/{membership_id}", { params: { path: { membership_id: id } } })),
    onSettled: refresh,
  });
  const create = useMutation({
    mutationFn: () => unwrap(api.POST("/api/invitations", { body: { email, role } })),
    onSuccess: () => {
      setEmail("");
      refresh();
    },
  });
  const revoke = useMutation({
    mutationFn: (id: string) => unwrap(api.DELETE("/api/invitations/{invitation_id}", { params: { path: { invitation_id: id } } })),
    onSettled: refresh,
  });

  if (me && !can(me, "users:read")) return <Alert tone="info">{t("common.noAccess")}</Alert>;

  const grantable = ROLES.filter((r) => r !== "owner" || isOwner);

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">{t("users.title")}</h1>
      {(update.error || remove.error) && <Alert>{err(update.error ?? remove.error)}</Alert>}

      <Card>
        <table className="w-full text-left text-sm">
          <thead className="text-slate-500">
            <tr>
              <th className="py-2">{t("common.name")}</th>
              <th>{t("common.email")}</th>
              <th>{t("common.role")}</th>
              <th>{t("common.status")}</th>
              {manage && <th>{t("common.actions")}</th>}
            </tr>
          </thead>
          <tbody>
            {members.data?.items.map((m) => {
              const self = m.user_id === me?.user.id;
              const locked = self || (m.role === "owner" && !isOwner);
              return (
                <tr key={m.id} className="border-t border-slate-100" data-testid={`member-${m.email}`}>
                  <td className="py-2">{m.full_name}</td>
                  <td>{m.email}</td>
                  <td>
                    {manage && !locked ? (
                      <Select
                        aria-label={`${t("common.role")} ${m.email}`}
                        className="w-auto py-1"
                        value={m.role}
                        onChange={(e) => update.mutate({ id: m.id, role: e.target.value })}
                      >
                        {grantable.map((r) => (
                          <option key={r} value={r}>{t(`roles.${r}`)}</option>
                        ))}
                      </Select>
                    ) : (
                      t(`roles.${m.role as (typeof ROLES)[number]}`)
                    )}
                  </td>
                  <td><Badge tone={m.status === "active" ? "green" : "amber"}>{t(`statuses.${m.status as "active" | "suspended"}`)}</Badge></td>
                  {manage && (
                    <td className="space-x-2">
                      {!locked && (
                        <>
                          <Button variant="secondary" onClick={() => update.mutate({ id: m.id, status: m.status === "active" ? "suspended" : "active" })}>
                            {m.status === "active" ? t("users.suspend") : t("users.reactivate")}
                          </Button>
                          <Button
                            variant="danger"
                            onClick={() => window.confirm(t("users.confirmRemove", { name: m.full_name })) && remove.mutate(m.id)}
                          >
                            {t("common.remove")}
                          </Button>
                        </>
                      )}
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
        {members.data && <Pager total={members.data.total} limit={LIMIT} offset={offset} onChange={setOffset} />}
      </Card>

      {invite && (
        <>
          <Card className="max-w-xl">
            <h2 className="mb-3 text-lg font-semibold">{t("users.invite")}</h2>
            <form
              className="space-y-3"
              onSubmit={(e) => {
                e.preventDefault();
                create.mutate();
              }}
            >
              {create.error && <Alert>{err(create.error)}</Alert>}
              {create.isSuccess && (
                <Alert tone="success">
                  {t("users.invited")}
                  {create.data.accept_url && (
                    <span className="mt-1 block break-all text-xs" data-testid="invite-link">{create.data.accept_url}</span>
                  )}
                </Alert>
              )}
              <Field label={t("common.email")} htmlFor="invite-email">
                <Input id="invite-email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
              </Field>
              <Field label={t("common.role")} htmlFor="invite-role">
                <Select id="invite-role" value={role} onChange={(e) => setRole(e.target.value)}>
                  {grantable.map((r) => (
                    <option key={r} value={r}>{t(`roles.${r}`)}</option>
                  ))}
                </Select>
              </Field>
              <Button type="submit" disabled={create.isPending}>{t("users.inviteSubmit")}</Button>
            </form>
          </Card>

          <Card>
            <h2 className="mb-3 text-lg font-semibold">{t("users.pending")}</h2>
            {invites.data?.length ? (
              <ul className="divide-y divide-slate-100 text-sm">
                {invites.data.map((i) => (
                  <li key={i.id} className="flex items-center justify-between py-2">
                    <span>
                      {i.email} · {t(`roles.${i.role as (typeof ROLES)[number]}`)}{" "}
                      <span className="text-slate-400">({t("users.expires", { date: fmt.dateTime(new Date(i.expires_at), { dateStyle: "medium" }) })})</span>
                    </span>
                    <Button variant="secondary" onClick={() => revoke.mutate(i.id)}>{t("common.revoke")}</Button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-slate-500">{t("users.none")}</p>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
