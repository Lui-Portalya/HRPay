import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { api, ApiError, unwrap } from "@/lib/api/client";
import { server } from "./server";

describe("api client", () => {
  it("throws ApiError carrying the API error code", async () => {
    server.use(
      http.post("http://localhost:3000/api/auth/login", () =>
        HttpResponse.json({ error: { code: "invalid_credentials", message: "Incorrect email or password" } }, { status: 401 }),
      ),
    );
    const err = await unwrap(api.POST("/api/auth/login", { body: { email: "a@b.com", password: "x" } })).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 401, code: "invalid_credentials" });
  });

  it("sends the CSRF header on unsafe methods only", async () => {
    document.cookie = "hrpay_csrf=tok123; path=/";
    const seen: Record<string, string | null> = {};
    server.use(
      http.get("http://localhost:3000/api/company", ({ request }) => {
        seen.get = request.headers.get("x-csrf-token");
        return HttpResponse.json({ id: "c1", name: "A", slug: "a", locale: "en", timezone: "UTC", currency: "MXN" });
      }),
      http.patch("http://localhost:3000/api/company", ({ request }) => {
        seen.patch = request.headers.get("x-csrf-token");
        return HttpResponse.json({ id: "c1", name: "B", slug: "a", locale: "en", timezone: "UTC", currency: "MXN" });
      }),
    );
    await unwrap(api.GET("/api/company"));
    await unwrap(api.PATCH("/api/company", { body: { name: "B" } }));
    expect(seen.get).toBeNull();
    expect(seen.patch).toBe("tok123");
  });

  it("refreshes once on 401 and retries the original request", async () => {
    document.cookie = "hrpay_csrf=tok; path=/";
    let calls = 0;
    let refreshed = 0;
    server.use(
      http.get("http://localhost:3000/api/company", () => {
        calls += 1;
        return calls === 1
          ? HttpResponse.json({ error: { code: "unauthenticated", message: "x" } }, { status: 401 })
          : HttpResponse.json({ id: "c1", name: "A", slug: "a", locale: "en", timezone: "UTC", currency: "MXN" });
      }),
      http.post("http://localhost:3000/api/auth/refresh", () => {
        refreshed += 1;
        return HttpResponse.json({});
      }),
    );
    const company = await unwrap(api.GET("/api/company"));
    expect(company.name).toBe("A");
    expect(calls).toBe(2);
    expect(refreshed).toBe(1);
  });

  it("does not try to refresh when login itself returns 401", async () => {
    let refreshed = 0;
    server.use(
      http.post("http://localhost:3000/api/auth/login", () =>
        HttpResponse.json({ error: { code: "invalid_credentials", message: "x" } }, { status: 401 }),
      ),
      http.post("http://localhost:3000/api/auth/refresh", () => {
        refreshed += 1;
        return HttpResponse.json({});
      }),
    );
    await unwrap(api.POST("/api/auth/login", { body: { email: "a@b.com", password: "x" } })).catch(() => null);
    expect(refreshed).toBe(0);
  });
});
