"use client";

import { useLocale, useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { Select } from "./ui";

export function LocaleSwitcher() {
  const locale = useLocale();
  const t = useTranslations("common");
  const router = useRouter();
  return (
    <Select
      aria-label={t("language")}
      className="w-auto py-1"
      value={locale}
      onChange={(e) => {
        document.cookie = `hrpay_locale=${e.target.value}; path=/; max-age=31536000; samesite=lax`;
        router.refresh();
      }}
    >
      <option value="en">English</option>
      <option value="es-MX">Español (MX)</option>
    </Select>
  );
}
