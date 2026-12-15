import { ApiError } from "./api/client";

type T = (key: string) => string;

/** Maps an API error to a translated message; validation errors list the offending fields. */
export function errorMessage(err: unknown, t: T, has: (key: string) => boolean): string {
  if (err instanceof ApiError) {
    if (err.code === "validation_error" && Array.isArray(err.details) && err.details.length > 0) {
      return (err.details as { field?: string; message?: string }[])
        .map((d) => (d.field ? `${d.field}: ${d.message}` : d.message))
        .join("; ");
    }
    for (const key of [`errors.${err.code}`]) if (has(key)) return t(key);
  }
  return t("common.genericError");
}
