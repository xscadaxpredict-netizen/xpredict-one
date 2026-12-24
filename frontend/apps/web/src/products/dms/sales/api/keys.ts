/**
 * Cache key factory for the Sales module.
 *
 * Module-relative — the organisation is prepended by useOrgQuery / useOrgMutation,
 * so it must NOT appear here.
 */

import type { EnquiryStatus } from "./types";
import type { ListTechnoCommercialFilters } from "./technoCommercial";

export interface EnquiryFilters {
  search?: string;
  status?: EnquiryStatus;
}

export const salesKeys = {
  all: () => ["dms", "sales"] as const,
  // The confirmed sites a techno-commercial document is filed against (2026-12-16).
  confirmedSites: () => [...salesKeys.all(), "confirmed-sites"] as const,

  enquiries: () => [...salesKeys.all(), "enquiries"] as const,
  enquiryList: (filters?: EnquiryFilters) =>
    [...salesKeys.enquiries(), "list", filters] as const,
  // Every quote the person may see (2026-12-09). Under "enquiries", so every
  // quote action that refreshes the enquiries refreshes these too.
  quotations: () => [...salesKeys.enquiries(), "quotations"] as const,

  banks: () => [...salesKeys.all(), "banks"] as const,
  amcTypes: () => [...salesKeys.all(), "amc-types"] as const,
  customers: (search?: string) => [...salesKeys.all(), "customers", search] as const,
  // Sales -> Customers. Under "customers", so a save refreshes the picker too.
  customerDirectory: () => [...salesKeys.all(), "customers", "directory"] as const,
  dealerProfile: () => [...salesKeys.all(), "dealer-profile"] as const,
  products: () => [...salesKeys.all(), "products"] as const,
  commissions: () => [...salesKeys.all(), "commissions"] as const,
  salesOrders: () => [...salesKeys.all(), "sales-orders"] as const,
  salesOrder: (orderId: string) => [...salesKeys.salesOrders(), orderId] as const,
  siteChoices: (orderId: string) => [...salesKeys.salesOrders(), orderId, "sites"] as const,
  invoices: () => [...salesKeys.all(), "invoices"] as const,
  invoice: (invoiceId: string) => [...salesKeys.invoices(), invoiceId] as const,
  openInvoices: (params?: { companyId?: string; contactId?: string; invoiceId?: string }) =>
    [...salesKeys.invoices(), "open", params] as const,
  payments: () => [...salesKeys.all(), "payments"] as const,
  payment: (paymentId: string) => [...salesKeys.payments(), paymentId] as const,
  packages: () => [...salesKeys.all(), "packages"] as const,
  package: (packageId: string) => [...salesKeys.packages(), packageId] as const,
  packableOrders: (customerId?: string) =>
    [...salesKeys.salesOrders(), "packable", customerId ?? "all"] as const,
  technoCommercial: () => [...salesKeys.all(), "techno-commercial"] as const,
  technoCommercialList: (filters?: ListTechnoCommercialFilters) =>
    [...salesKeys.technoCommercial(), "list", filters] as const,
};
