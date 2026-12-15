"use client";

import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { useState } from "react";
import { Badge, Card } from "@/components/ui";
import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { useMe } from "@/lib/me";

type Node = components["schemas"]["OrgChartNode"];

function NodeView({ node, depth }: { node: Node; depth: number }) {
  const t = useTranslations("chart");
  const [open, setOpen] = useState(depth < 2);
  return (
    <li>
      <div className="flex items-center gap-2 rounded-md px-2 py-1 hover:bg-slate-50" data-testid="chart-node">
        {node.children.length > 0 ? (
          <button aria-label={open ? "collapse" : "expand"} aria-expanded={open} className="w-5 text-slate-500" onClick={() => setOpen(!open)}>
            {open ? "▾" : "▸"}
          </button>
        ) : <span className="w-5" />}
        <Link href={`/employees/${node.id}`} className="font-medium text-indigo-700 hover:underline">{node.full_name}</Link>
        <span className="text-sm text-slate-500">{[node.job_title, node.department].filter(Boolean).join(" · ")}</span>
        {node.status === "on_leave" && <Badge tone="amber">on leave</Badge>}
        {node.children.length > 0 && <span className="text-xs text-slate-400">{t("reports", { count: node.children.length })}</span>}
      </div>
      {open && node.children.length > 0 && (
        <ul className="ml-5 border-l border-slate-200 pl-2">
          {node.children.map((c) => <NodeView key={c.id} node={c} depth={depth + 1} />)}
        </ul>
      )}
    </li>
  );
}

export default function OrgChartPage() {
  const t = useTranslations("chart");
  const { data: me } = useMe();
  const chart = useQuery({ queryKey: ["org-chart", me?.company.id], queryFn: () => unwrap(api.GET("/api/org/chart")), enabled: !!me });
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">{t("title")}</h1>
      <Card>
        {chart.data?.length === 0 && <p className="text-sm text-slate-500">{t("empty")}</p>}
        <ul className="space-y-1">{chart.data?.map((n) => <NodeView key={n.id} node={n} depth={0} />)}</ul>
      </Card>
    </div>
  );
}
