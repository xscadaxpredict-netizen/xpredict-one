import { useOrgQuery } from "@xpredict/api-client";

import {
  fetchAccountsBankAccounts,
  fetchAccountsCommissions,
  fetchAccountsInvoices,
  fetchAccountsPayments,
  fetchAccountsSalesOrders,
} from "../api/accounts";
import { accountsKeys } from "../api/keys";

export function useAccountsSalesOrders() {
  return useOrgQuery({
    key: accountsKeys.salesOrders(),
    queryFn: (orgSlug) => fetchAccountsSalesOrders(orgSlug),
  });
}

export function useAccountsInvoices() {
  return useOrgQuery({
    key: accountsKeys.invoices(),
    queryFn: (orgSlug) => fetchAccountsInvoices(orgSlug),
  });
}

export function useAccountsPayments() {
  return useOrgQuery({
    key: accountsKeys.payments(),
    queryFn: (orgSlug) => fetchAccountsPayments(orgSlug),
  });
}

export function useAccountsCommissions() {
  return useOrgQuery({
    key: accountsKeys.commissions(),
    queryFn: (orgSlug) => fetchAccountsCommissions(orgSlug),
  });
}

export function useAccountsBankAccounts() {
  return useOrgQuery({
    key: accountsKeys.bankAccounts(),
    queryFn: (orgSlug) => fetchAccountsBankAccounts(orgSlug),
  });
}
