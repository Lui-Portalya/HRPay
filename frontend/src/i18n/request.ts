import { cookies, headers } from "next/headers";
import { getRequestConfig } from "next-intl/server";

export const LOCALES = ["en", "es-MX"] as const;
export type Locale = (typeof LOCALES)[number];
export const LOCALE_COOKIE = "hrpay_locale";

export default getRequestConfig(async () => {
  const store = await cookies();
  let locale = store.get(LOCALE_COOKIE)?.value as Locale | undefined;
  if (!locale || !LOCALES.includes(locale)) {
    const accept = (await headers()).get("accept-language") ?? "";
    locale = accept.toLowerCase().startsWith("es") ? "es-MX" : "en";
  }
  return { locale, messages: (await import(`../../messages/${locale}.json`)).default };
});
