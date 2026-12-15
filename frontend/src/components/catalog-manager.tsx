"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { Alert, Button, Card, Input, Select } from "@/components/ui";
import { rawJson } from "@/lib/api/client";
import { errorMessage } from "@/lib/errors";
import { can, useMe } from "@/lib/me";

type Row = Record<string, string | null> & { id: string };
export type FieldDef = { key: string; label: string; required?: boolean; parent?: boolean; width?: string };

/** Generic list + inline add/edit/delete for the small organisation catalogs. */
export function CatalogManager({ path, fields, nameKey = "name" }: { path: string; fields: FieldDef[]; nameKey?: string }) {
  const t = useTranslations();
  const qc = useQueryClient();
  const { data: me } = useMe();
  const manage = can(me, "org:manage");
  const key = ["catalog", me?.company.id, path];
  const list = useQuery({ queryKey: key, queryFn: () => rawJson<Row[]>(path), enabled: !!me });
  const blank = Object.fromEntries(fields.map((f) => [f.key, ""])) as Record<string, string>;
  const [draft, setDraft] = useState(blank);
  const [editing, setEditing] = useState<string | null>(null);
  const [edit, setEdit] = useState(blank);
  const err = (e: unknown) => errorMessage(e, (k) => t(k), (k) => t.has(k)) ;
  const msg = (e: unknown) => {
    const code = (e as { code?: string })?.code;
    return code && t.has(`org.errors.${code}`) ? t(`org.errors.${code}`) : err(e);
  };
  const body = (v: Record<string, string>) => Object.fromEntries(fields.map((f) => [f.key, v[f.key].trim() === "" ? null : v[f.key].trim()]));
  const done = () => qc.invalidateQueries({ queryKey: key });

  const create = useMutation({
    mutationFn: () => rawJson(path, { method: "POST", body: JSON.stringify(body(draft)) }),
    onSuccess: () => {
      setDraft(blank);
      done();
    },
  });
  const update = useMutation({
    mutationFn: (id: string) => rawJson(`${path}/${id}`, { method: "PATCH", body: JSON.stringify(body(edit)) }),
    onSuccess: () => {
      setEditing(null);
      done();
    },
  });
  const remove = useMutation({ mutationFn: (id: string) => rawJson(`${path}/${id}`, { method: "DELETE" }), onSettled: done });

  const cell = (f: FieldDef, v: Record<string, string>, set: (x: Record<string, string>) => void, label: string) =>
    f.parent ? (
      <Select aria-label={label} value={v[f.key]} onChange={(e) => set({ ...v, [f.key]: e.target.value })}>
        <option value="">—</option>
        {list.data?.filter((r) => r.id !== editing).map((r) => (
          <option key={r.id} value={r.id}>{r[nameKey]}</option>
        ))}
      </Select>
    ) : (
      <Input aria-label={label} value={v[f.key]} onChange={(e) => set({ ...v, [f.key]: e.target.value })} />
    );

  // Only the most recent action's error is shown.
  const error = create.error ?? update.error ?? remove.error;
  const clear = () => { create.reset(); update.reset(); remove.reset(); };
  return (
    <Card>
      {error && <div className="mb-3"><Alert>{msg(error)}</Alert></div>}
      <table className="w-full text-left text-sm">
        <thead className="text-slate-500">
          <tr>
            {fields.map((f) => <th key={f.key} className="py-2 pr-2">{f.label}</th>)}
            {manage && <th />}
          </tr>
        </thead>
        <tbody>
          {list.data?.map((r) => (
            <tr key={r.id} className="border-t border-slate-100 align-top">
              {editing === r.id ? (
                <>
                  {fields.map((f) => <td key={f.key} className="py-1 pr-2">{cell(f, edit, setEdit, `${f.label} ${r[nameKey]}`)}</td>)}
                  <td className="space-x-2 whitespace-nowrap py-1">
                    <Button onClick={() => { clear(); update.mutate(r.id); }}>{t("common.save")}</Button>
                    <Button variant="secondary" onClick={() => setEditing(null)}>{t("common.cancel")}</Button>
                  </td>
                </>
              ) : (
                <>
                  {fields.map((f) => (
                    <td key={f.key} className="py-2 pr-2">
                      {f.parent ? (list.data?.find((x) => x.id === r[f.key])?.[nameKey] ?? "—") : (r[f.key] ?? "—")}
                    </td>
                  ))}
                  {manage && (
                    <td className="space-x-2 whitespace-nowrap py-1">
                      <Button variant="secondary" onClick={() => { setEditing(r.id); setEdit(Object.fromEntries(fields.map((f) => [f.key, r[f.key] ?? ""]))); }}>
                        {t("employees.edit")}
                      </Button>
                      <Button variant="danger" onClick={() => { if (window.confirm(t("org.confirmDelete", { name: r[nameKey] ?? "" }))) { clear(); remove.mutate(r.id); } }}>
                        {t("common.remove")}
                      </Button>
                    </td>
                  )}
                </>
              )}
            </tr>
          ))}
        </tbody>
        {manage && (
          <tfoot>
            <tr className="border-t border-slate-200">
              {fields.map((f) => <td key={f.key} className="py-2 pr-2">{cell(f, draft, setDraft, `${f.label} (new)`)}</td>)}
              <td className="py-2">
                <Button
                  disabled={create.isPending || fields.some((f) => f.required && !draft[f.key].trim())}
                  onClick={() => { clear(); create.mutate(); }}
                >
                  {t("org.add")}
                </Button>
              </td>
            </tr>
          </tfoot>
        )}
      </table>
      {list.data?.length === 0 && <p className="py-3 text-sm text-slate-500">{t("org.empty")}</p>}
      {!manage && <p className="pt-3 text-xs text-slate-500">{t("org.readOnly")}</p>}
    </Card>
  );
}
