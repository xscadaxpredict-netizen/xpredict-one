import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { isAccountsRoute } from "../../../../shared/appContext";
import { purchaseKeys } from "../api/keys";
import {
  attachPurchaseOrderFiles,
  cancelPurchaseOrder,
  createPurchaseOrder,
  createVendor,
  deletePurchaseOrder,
  fetchPurchaseOrder,
  fetchPurchaseOrders,
  fetchVendor,
  fetchVendors,
  sendPurchaseOrder,
  setVendorStatus,
  updatePurchaseOrder,
  updateVendor,
} from "../api/purchase";
import type {
  PurchaseOrderWritePayload,
  VendorStatus,
  VendorWritePayload,
} from "../api/types";

export function useVendors(status?: string) {
  return useOrgQuery({
    key: [...purchaseKeys.vendors(), status ?? "all"],
    queryFn: (orgSlug) => fetchVendors(orgSlug, status),
  });
}

export function useVendor(vendorId: string | undefined) {
  return useOrgQuery({
    key: purchaseKeys.vendor(vendorId ?? ""),
    queryFn: (orgSlug) => fetchVendor(orgSlug, vendorId ?? ""),
    enabled: Boolean(vendorId),
  });
}

export function useCreateVendor() {
  return useOrgMutation({
    mutationFn: (orgSlug, payload: VendorWritePayload) => createVendor(orgSlug, payload),
    invalidates: [purchaseKeys.vendors()],
  });
}

export function useUpdateVendor() {
  return useOrgMutation({
    mutationFn: (orgSlug, args: { id: string; payload: Partial<VendorWritePayload> }) =>
      updateVendor(orgSlug, args.id, args.payload),
    invalidates: [purchaseKeys.vendors(), purchaseKeys.orders()],
  });
}

export function useSetVendorStatus() {
  return useOrgMutation({
    mutationFn: (orgSlug, args: { id: string; status: VendorStatus }) =>
      setVendorStatus(orgSlug, args.id, args.status),
    invalidates: [purchaseKeys.vendors()],
  });
}

export function usePurchaseOrders() {
  return useOrgQuery({
    // Accounts reads its own copy (each order's bill rides along): its own cache.
    key: isAccountsRoute() ? purchaseKeys.accountsOrders() : purchaseKeys.orders(),
    queryFn: (orgSlug) => fetchPurchaseOrders(orgSlug),
  });
}

export function usePurchaseOrder(poId: string | undefined) {
  return useOrgQuery({
    key: isAccountsRoute()
      ? [...purchaseKeys.order(poId ?? ""), "accounts"]
      : purchaseKeys.order(poId ?? ""),
    queryFn: (orgSlug) => fetchPurchaseOrder(orgSlug, poId ?? ""),
    enabled: Boolean(poId),
  });
}

export function useCreatePurchaseOrder() {
  return useOrgMutation({
    mutationFn: (orgSlug, payload: PurchaseOrderWritePayload & { files?: File[] }) => {
      const { files, ...body } = payload;
      return createPurchaseOrder(orgSlug, body, files);
    },
    invalidates: [purchaseKeys.orders(), purchaseKeys.vendors()],
  });
}

export function useUpdatePurchaseOrder() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      args: {
        id: string;
        payload: Partial<PurchaseOrderWritePayload> & { remove_attachment_ids?: string[] };
        files?: File[];
      },
    ) => updatePurchaseOrder(orgSlug, args.id, args.payload, args.files),
    invalidates: [purchaseKeys.orders(), purchaseKeys.vendors()],
  });
}

export function useDeletePurchaseOrder() {
  return useOrgMutation({
    mutationFn: (orgSlug, poId: string) => deletePurchaseOrder(orgSlug, poId),
    invalidates: [purchaseKeys.orders(), purchaseKeys.vendors()],
  });
}

export function useAttachPurchaseOrderFiles() {
  return useOrgMutation({
    mutationFn: (orgSlug, args: { id: string; files: File[] }) =>
      attachPurchaseOrderFiles(orgSlug, args.id, args.files),
    invalidates: [purchaseKeys.orders()],
  });
}

export function useSendPurchaseOrder() {
  return useOrgMutation({
    mutationFn: (orgSlug, poId: string) => sendPurchaseOrder(orgSlug, poId),
    invalidates: [purchaseKeys.orders(), purchaseKeys.vendors()],
  });
}

export function useCancelPurchaseOrder() {
  return useOrgMutation({
    mutationFn: (orgSlug, args: { id: string; reason: string }) =>
      cancelPurchaseOrder(orgSlug, args.id, args.reason),
    invalidates: [purchaseKeys.orders(), purchaseKeys.vendors()],
  });
}
