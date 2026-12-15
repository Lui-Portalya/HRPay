"use client";

import { useQuery } from "@tanstack/react-query";
import { rawJson } from "./api/client";
import { useMe } from "./me";

export type Dept = { id: string; name: string; code: string | null; parent_id: string | null };
export type Loc = { id: string; name: string; street: string | null; city: string | null; state: string | null; postal_code: string | null; country: string };
export type CostCenter = { id: string; code: string; name: string };
export type Title = { id: string; name: string; level: string | null };

function useCatalog<T>(path: string) {
  const { data: me } = useMe();
  return useQuery({ queryKey: ["catalog", me?.company.id, path], queryFn: () => rawJson<T[]>(path), enabled: !!me, staleTime: 30_000 });
}
export const useDepartments = () => useCatalog<Dept>("/api/departments");
export const useLocations = () => useCatalog<Loc>("/api/locations");
export const useCostCenters = () => useCatalog<CostCenter>("/api/cost-centers");
export const useJobTitles = () => useCatalog<Title>("/api/job-titles");
