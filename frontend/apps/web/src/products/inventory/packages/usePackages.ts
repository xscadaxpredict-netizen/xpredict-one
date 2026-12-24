import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { salesKeys } from "../../dms/sales/api/keys";
import {
  createPackage,
  fetchPackableOrders,
  fetchPackage,
  fetchPackages,
  voidPackage,
} from "./packages";
import type { CreatePackagePayload } from "../../dms/sales/api/types";

const AFTER_A_WRITE = [salesKeys.packages(), salesKeys.salesOrders()] as const;

export function usePackages() {
  return useOrgQuery({
    key: salesKeys.packages(),
    queryFn: (orgSlug) => fetchPackages(orgSlug),
  });
}

export function usePackage(packageId: string | undefined) {
  return useOrgQuery({
    key: salesKeys.package(packageId ?? ""),
    queryFn: (orgSlug) => fetchPackage(orgSlug, packageId ?? ""),
    enabled: Boolean(packageId),
  });
}

export function usePackableOrders(customerId?: string, enabled = true) {
  return useOrgQuery({
    key: salesKeys.packableOrders(customerId),
    queryFn: (orgSlug) => fetchPackableOrders(orgSlug, customerId),
    enabled,
  });
}

export function useCreatePackage() {
  return useOrgMutation({
    mutationFn: (orgSlug, payload: CreatePackagePayload) => createPackage(orgSlug, payload),
    invalidates: AFTER_A_WRITE,
  });
}

export function useVoidPackage() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { packageId: string; reason: string }) =>
      voidPackage(orgSlug, variables.packageId, variables.reason),
    invalidates: AFTER_A_WRITE,
  });
}
