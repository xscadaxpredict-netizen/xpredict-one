/**
 * Server state for invoices (2026-11-30). Create and Void refresh the sales
 * orders, enquiries and commissions too: they move an order and its agent's
 * commission, and a missing GSTIN saved on create changes the company.
 */

import { useEffect, useState } from "react";
import { keepPreviousData } from "@tanstack/react-query";
import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { salesKeys } from "../../dms/sales/api/keys";
import { createInvoice, fetchInvoice, fetchInvoices, previewInvoice, voidInvoice } from "../api/invoices";
import type { InvoiceChoices } from "../../dms/sales/api/types";

const AFTER_A_WRITE = [
  salesKeys.invoices(),
  salesKeys.salesOrders(),
  salesKeys.enquiries(),
  salesKeys.commissions(),
  ["dms", "sales", "customers"],
] as const;

export function useInvoices() {
  return useOrgQuery({
    key: salesKeys.invoices(),
    queryFn: (orgSlug) => fetchInvoices(orgSlug),
  });
}

export function useInvoice(invoiceId: string | undefined) {
  return useOrgQuery({
    key: salesKeys.invoice(invoiceId ?? ""),
    queryFn: (orgSlug) => fetchInvoice(orgSlug, invoiceId ?? ""),
    enabled: Boolean(invoiceId),
  });
}

/** `value`, but only once it has stopped changing for `ms` -- typing a line is many edits. */
function useSettled<T>(value: T, ms: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(timer);
  }, [value, ms]);
  return settled;
}

/**
 * THE REVIEW PAGE'S PREVIEW: asked again whenever the choices settle. It
 * keeps showing the last preview while the next one loads, so the paper does
 * not flicker on every keystroke. `enabled` is false until there is something
 * to preview (an order, or somebody to bill).
 */
export function useInvoicePreview(choices: InvoiceChoices, enabled: boolean) {
  const settled = useSettled(choices, 400);
  return useOrgQuery({
    key: [...salesKeys.invoices(), "preview", JSON.stringify(settled)],
    queryFn: (orgSlug) => previewInvoice(orgSlug, settled),
    enabled,
    placeholderData: keepPreviousData,
    retry: false,
  });
}

export function useCreateInvoice() {
  return useOrgMutation({
    mutationFn: (orgSlug, choices: InvoiceChoices) => createInvoice(orgSlug, choices),
    invalidates: AFTER_A_WRITE,
  });
}

export function useVoidInvoice() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { invoiceId: string; reason: string }) =>
      voidInvoice(orgSlug, variables.invoiceId, variables.reason),
    invalidates: AFTER_A_WRITE,
  });
}
