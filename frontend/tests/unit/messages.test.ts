import { describe, expect, it } from "vitest";
import en from "../../messages/en.json";
import esMX from "../../messages/es-MX.json";

const keys = (o: Record<string, unknown>, prefix = ""): string[] =>
  Object.entries(o).flatMap(([k, v]) =>
    v && typeof v === "object" ? keys(v as Record<string, unknown>, `${prefix}${k}.`) : [`${prefix}${k}`],
  );

describe("i18n catalogs", () => {
  it("en and es-MX define exactly the same keys", () => {
    expect(keys(esMX).sort()).toEqual(keys(en).sort());
  });
  it("placeholders match between languages", () => {
    const flat = (o: Record<string, unknown>) => Object.fromEntries(keys(o).map((k) => [k, k.split(".").reduce<unknown>((a, p) => (a as Record<string, unknown>)[p], o) as string]));
    const a = flat(en), b = flat(esMX);
    for (const k of Object.keys(a)) {
      const ph = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort().join();
      expect(ph(b[k]), k).toBe(ph(a[k]));
    }
  });
});
