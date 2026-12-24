/**
 * Reading and signing a service report BY LINK (step 4, 2026-12-09).
 *
 * Raw `useQuery` / `useMutation`, not `useOrgQuery`, for the same reason as
 * `useInvitation`: the person holding the link is signed in as nobody and a
 * member of nothing, so there is no current organisation to scope a key by.
 * The key names the organisation AND the token itself, so two links -- of one
 * organisation or two -- can never share a cached report. Listed by name in
 * eslint.config.js's exemption.
 */

import { useMutation, useQuery } from "@tanstack/react-query";

import { fetchPublicReport, signPublicReport } from "../api/publicSign";

export function usePublicReport(orgSlug: string, token: string) {
  return useQuery({
    queryKey: ["public-sign", orgSlug, token],
    queryFn: () => fetchPublicReport(orgSlug, token),
    // A 404 is a dead link -- a normal answer, not a blip to retry.
    retry: false,
    refetchOnWindowFocus: false,
    staleTime: Infinity,
  });
}

export function usePublicSign(orgSlug: string, token: string) {
  return useMutation({
    mutationFn: (body: { customer_name: string; signature: string }) =>
      signPublicReport(orgSlug, token, body),
  });
}
