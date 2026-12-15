"use client";

import { useQuery } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";
import { Pager } from "@/components/pager";
import { Alert, Card, Input } from "@/components/ui";
import { api, unwrap } from "@/lib/api/client";
import { can, useMe } from "@/lib/me";

const LIMIT = 25;

export default function AuditPage() {
  const t = useTranslations();
  const fmt = useFormatter();
  const { data: me } = useMe();
  const [offset, setOffset] = useState(0);
  const [action, setAction] = useState("");
  const cid = me?.company.id;
  const logs = useQuery({
    queryKey: ["audit", cid, action, offset],
    queryFn: () => unwrap(api.GET("/api/audit-logs", { params: { query: { limit: LIMIT, offset, action: action || undefined } } })),
    enabled: !!cid,
  });
  if (me && !can(me, "audit:read")) return <Alert tone="info">{t("common.noAccess")}</Alert>;
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">{t("audit.title")}</h1>
      <div className="max-w-xs">
        <Input
          aria-label={t("audit.filter")}
          placeholder={t("audit.filter")}
          value={action}
          onChange={(e) => {
            setAction(e.target.value);
            setOffset(0);
          }}
        />
      </div>
      <Card>
        <table className="w-full text-left text-sm">
          <thead className="text-slate-500">
            <tr>
              <th className="py-2">{t("audit.when")}</th>
              <th>{t("audit.who")}</th>
              <th>{t("audit.action")}</th>
              <th>{t("audit.entity")}</th>
            </tr>
          </thead>
          <tbody>
            {logs.data?.items.map((l) => (
              <tr key={l.id} className="border-t border-slate-100">
                <td className="py-2">{fmt.dateTime(new Date(l.created_at), { dateStyle: "medium", timeStyle: "short" })}</td>
                <td>{l.actor_email ?? "—"}</td>
                <td><code className="text-xs">{l.action}</code></td>
                <td>{l.entity_type}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {logs.data?.items.length === 0 && <p className="py-4 text-sm text-slate-500">{t("audit.empty")}</p>}
        {logs.data && <Pager total={logs.data.total} limit={LIMIT} offset={offset} onChange={setOffset} />}
      </Card>
    </div>
  );
}
