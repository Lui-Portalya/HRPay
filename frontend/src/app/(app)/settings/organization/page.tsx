"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { CatalogManager } from "@/components/catalog-manager";
import { cn } from "@/lib/utils";

export default function OrganizationPage() {
  const t = useTranslations("org");
  const [tab, setTab] = useState("departments");
  const tabs = [
    { id: "departments", label: t("departments") },
    { id: "locations", label: t("locations") },
    { id: "cost-centers", label: t("costCenters") },
    { id: "job-titles", label: t("jobTitles") },
  ];
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">{t("title")}</h1>
      <div role="tablist" className="flex gap-1 border-b border-slate-200">
        {tabs.map((x) => (
          <button
            key={x.id}
            role="tab"
            aria-selected={tab === x.id}
            onClick={() => setTab(x.id)}
            className={cn("rounded-t-md px-4 py-2 text-sm font-medium", tab === x.id ? "bg-white text-indigo-700 border border-b-0 border-slate-200" : "text-slate-600 hover:bg-slate-100")}
          >
            {x.label}
          </button>
        ))}
      </div>
      {tab === "departments" && (
        <CatalogManager key={tab} path="/api/departments" fields={[
          { key: "name", label: t("name"), required: true }, { key: "code", label: t("code") }, { key: "parent_id", label: t("parent"), parent: true }]} />
      )}
      {tab === "locations" && (
        <CatalogManager key={tab} path="/api/locations" fields={[
          { key: "name", label: t("name"), required: true }, { key: "street", label: t("street") }, { key: "city", label: t("city") },
          { key: "state", label: t("state") }, { key: "postal_code", label: t("postal_code") }]} />
      )}
      {tab === "cost-centers" && (
        <CatalogManager key={tab} path="/api/cost-centers" nameKey="code" fields={[
          { key: "code", label: t("code"), required: true }, { key: "name", label: t("name"), required: true }]} />
      )}
      {tab === "job-titles" && (
        <CatalogManager key={tab} path="/api/job-titles" fields={[
          { key: "name", label: t("name"), required: true }, { key: "level", label: t("level") }]} />
      )}
    </div>
  );
}
