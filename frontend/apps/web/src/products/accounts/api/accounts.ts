import { request } from "../../dms/shared/api/request";
import type {
  AgentCommissionRecord,
  BankAccount,
  Invoice,
  PaymentReceived,
  SalesOrder,
} from "./types";

export function fetchAccountsSalesOrders(orgSlug: string): Promise<SalesOrder[]> {
  return request<SalesOrder[]>(`/api/v1/orgs/${orgSlug}/accounts/sales-orders/`);
}

export function fetchAccountsInvoices(orgSlug: string): Promise<Invoice[]> {
  return request<Invoice[]>(`/api/v1/orgs/${orgSlug}/accounts/invoices/`);
}

export function fetchAccountsPayments(orgSlug: string): Promise<PaymentReceived[]> {
  return request<PaymentReceived[]>(`/api/v1/orgs/${orgSlug}/accounts/payments/`);
}

export function fetchAccountsCommissions(orgSlug: string): Promise<AgentCommissionRecord[]> {
  return request<AgentCommissionRecord[]>(`/api/v1/orgs/${orgSlug}/accounts/commissions/`);
}

export function fetchAccountsBankAccounts(orgSlug: string): Promise<BankAccount[]> {
  return request<BankAccount[]>(`/api/v1/orgs/${orgSlug}/accounts/bank-accounts/`);
}
