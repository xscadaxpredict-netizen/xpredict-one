import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { salesKeys } from "../../dms/sales/api/keys";
import {
  fetchOpenInvoices,
  fetchPayment,
  fetchPayments,
  recordPayment,
  voidPayment,
} from "../api/payments";
import type { RecordPaymentPayload } from "../../dms/sales/api/types";

const AFTER_A_WRITE = [
  salesKeys.payments(),
  salesKeys.invoices(),
  salesKeys.salesOrders(),
  salesKeys.enquiries(),
] as const;

export function usePayments() {
  return useOrgQuery({
    key: salesKeys.payments(),
    queryFn: (orgSlug) => fetchPayments(orgSlug),
  });
}

export function usePayment(paymentId: string | undefined) {
  return useOrgQuery({
    key: salesKeys.payment(paymentId ?? ""),
    queryFn: (orgSlug) => fetchPayment(orgSlug, paymentId ?? ""),
    enabled: Boolean(paymentId),
  });
}

export function useOpenInvoices(
  params?: { companyId?: string; contactId?: string; invoiceId?: string },
  enabled = true,
) {
  return useOrgQuery({
    key: salesKeys.openInvoices(params),
    queryFn: (orgSlug) => fetchOpenInvoices(orgSlug, params),
    enabled,
  });
}

export function useRecordPayment() {
  return useOrgMutation({
    mutationFn: (orgSlug, payload: RecordPaymentPayload) => recordPayment(orgSlug, payload),
    invalidates: AFTER_A_WRITE,
  });
}

export function useVoidPayment() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { paymentId: string; reason: string }) =>
      voidPayment(orgSlug, variables.paymentId, variables.reason),
    invalidates: AFTER_A_WRITE,
  });
}
