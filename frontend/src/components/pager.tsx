"use client";

import { useTranslations } from "next-intl";
import { Button } from "./ui";

export function Pager({ total, limit, offset, onChange }: { total: number; limit: number; offset: number; onChange: (o: number) => void }) {
  const t = useTranslations("common");
  const from = total === 0 ? 0 : offset + 1;
  const to = Math.min(offset + limit, total);
  return (
    <div className="flex items-center justify-between pt-3 text-sm text-slate-600">
      <span>{t("page", { from, to, total })}</span>
      <div className="flex gap-2">
        <Button variant="secondary" disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - limit))}>{t("previous")}</Button>
        <Button variant="secondary" disabled={offset + limit >= total} onClick={() => onChange(offset + limit)}>{t("next")}</Button>
      </div>
    </div>
  );
}
