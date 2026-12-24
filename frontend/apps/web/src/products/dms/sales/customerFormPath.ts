/**
 * The address of the customer form page (the owner, 2026-12-01: New Customer
 * and Edit are their OWN PAGE, laid out like Zoho Inventory's), built in one
 * place so the list, the enquiry form and `CustomerFormScreen` agree.
 *
 *   new:  /<org>/dms/sales/customers/new?back=…[&name=…][&pick=1]
 *   edit: /<org>/dms/sales/customers/<customerId>/edit?back=…
 *
 * `back` is where Cancel and the back arrow return to (checked by
 * `customerBack()`). `name` starts the display name (typed in the enquiry's
 * picker). `pick=1` sends the saved customer back to `back` as `?customer=<id>`,
 * so the enquiry form that asked for it picks it.
 */

import { isAccountsRoute, isSmsRoute } from "../../../shared/appContext";

export function customersPath(orgSlug: string): string {
  if (isSmsRoute()) return `/${orgSlug}/sms/customers`;
  if (isAccountsRoute()) return `/${orgSlug}/accounts/sales/customers`;
  return `/${orgSlug}/dms/sales/customers`;
}

export function customerFormPath({
  orgSlug,
  customerId,
  back,
  name,
  pick,
}: {
  orgSlug: string;
  customerId?: string;
  back: string;
  name?: string;
  pick?: boolean;
}): string {
  const base = customersPath(orgSlug);
  const params = new URLSearchParams({ back });
  if (name) params.set("name", name);
  if (pick) params.set("pick", "1");
  return `${customerId ? `${base}/${customerId}/edit` : `${base}/new`}?${params.toString()}`;
}

/** `back` if it is a page of this organisation's DMS, else the Customers list. */
export function customerBack(value: string | null, orgSlug: string): string {
  const fallback = customersPath(orgSlug);
  const prefix = isSmsRoute()
    ? `/${orgSlug}/sms/`
    : isAccountsRoute()
      ? `/${orgSlug}/accounts/`
      : `/${orgSlug}/dms/`;
  if (!value || !value.startsWith(prefix) || value.startsWith("//")) return fallback;
  return value;
}

/** `back` with `customer=<id>` added: where a picked new customer returns to. */
export function withPickedCustomer(back: string, customerId: string): string {
  const [path, query = ""] = back.split("?");
  const params = new URLSearchParams(query);
  params.set("customer", customerId);
  return `${path ?? ""}?${params.toString()}`;
}
