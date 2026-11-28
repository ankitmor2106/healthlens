"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/endpoints";

export function usePublicConfig() {
  return useQuery({ queryKey: ["public-config"], queryFn: api.publicConfig, staleTime: 10 * 60_000 });
}
