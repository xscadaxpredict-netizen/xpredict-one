/**
 * SERVICES -> ASSETS (the owner, 2026-12-01): one installed machine each. Its
 * item says which product it is (the car's model); the asset is the car, with
 * its own number plate (serial number), owner and address.
 *
 *   GET    site-services/assets/                       the list (sms.asset.view)
 *   POST   site-services/assets/                       New Asset (sms.asset.create)
 *   GET    site-services/assets/<id>/                  one asset
 *   PATCH  site-services/assets/<id>/                  Edit (sms.asset.update), only what is sent
 *   DELETE site-services/assets/<id>/                  Delete (sms.asset.delete)
 *   GET    site-services/assets/choices/<kind>/        the form's pickers: item | customer | contact
 *
 * The server's rules: the item is an active GOODS item; the serial number is
 * optional and unique in the organisation; a customer (Zoho Inventory's kind,
 * 2026-12-01), and maybe one of its contact persons -- a person picked alone
 * brings their customer; with no address sent, the customer's shipping one.
 */

import { request } from "../../../../../shared/api/request";
import { servicesApiPrefix } from "../../../../../shared/appContext";
import type { Address } from "../../../../dms/sales/api/types";

export type AssetStatus = "ACTIVE" | "INACTIVE";

export interface Named {
  id: string;
  name: string;
}

/**
 * IS IT UNDER AMC (2026-12-04): the live plan covering it today, else the next
 * one to start; `plan` only when the person may open that plan. The contract
 * only (the split, 2026-12-07): how often it is serviced and its next visit
 * come back with Scheduled Maintenance.
 */
export interface AssetAmc {
  plan: { id: string; amc_no: string } | null;
  state: "ACTIVE" | "UPCOMING";
  /** The organisation's own AMC type (2026-12-07). */
  plan_type: { id: string; name: string; covers_parts: boolean };
  start_date: string;
  end_date: string;
}

export interface Asset {
  owner?: { id: string; name: string } | null;
  id: string;
  name: string;
  item: Named & { item_code: string };
  serial_number: string | null;
  customer: Named;
  contact: Named | null;
  /** The customer's display name: what lists show. */
  party_name: string;
  address: Address;
  installed_on: string | null;
  warranty_expires_on: string | null;
  /** Worked out by the server on India's date; null when no expiry is recorded. */
  in_warranty: boolean | null;
  /** Null: not under AMC (no plan, or only expired / cancelled ones). */
  amc: AssetAmc | null;
  /** Seen only because of a visit (the owner, 2026-12-26): to read, never to change. */
  only_by_visit: boolean;
  status: AssetStatus;
  notes: string;
  territory_id: string;
  created_at: string;
  updated_at: string;
}

/** What New Asset / Edit sends. Dates are `YYYY-MM-DD` or null. */
export interface AssetInput extends Address {
  owner_user_id?: string | null;
  name: string;
  item_id: string | null;
  serial_number: string;
  customer_id: string | null;
  contact_id: string | null;
  installed_on: string | null;
  /** Not on the form (2026-12-04): left out, an edit keeps the asset's own. */
  warranty_expires_on?: string | null;
  status: AssetStatus;
  notes: string;
}

export interface ItemChoice extends Named {
  item_code: string;
  unit: string;
}

export interface CustomerChoice extends Named {
  shipping_address: Address;
}

/** A contact person, with the customer they bring. */
export interface ContactChoice extends Named {
  customer: Named;
}

const base = (orgSlug: string) => `${servicesApiPrefix(orgSlug)}/assets`;

export function fetchAssets(orgSlug: string): Promise<Asset[]> {
  return request<Asset[]>(`${base(orgSlug)}/`);
}

export function createAsset(orgSlug: string, input: AssetInput): Promise<Asset> {
  return request<Asset>(`${base(orgSlug)}/`, { method: "POST", body: JSON.stringify(input) });
}

export function updateAsset(
  orgSlug: string,
  assetId: string,
  input: Partial<AssetInput>,
): Promise<Asset> {
  return request<Asset>(`${base(orgSlug)}/${assetId}/`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export function deleteAsset(orgSlug: string, assetId: string): Promise<void> {
  return request<void>(`${base(orgSlug)}/${assetId}/`, { method: "DELETE" });
}

/** The server sends at most 50, matching `search`: the picker asks again as you type. */
export function fetchItemChoices(
  orgSlug: string,
  search: string,
  territory?: string | null,
): Promise<ItemChoice[]> {
  // R3: only items that fit the asset's territory.
  const query = new URLSearchParams({ search, ...(territory ? { territory } : {}) });
  return request<ItemChoice[]>(`${base(orgSlug)}/choices/item/?${query.toString()}`);
}

export function fetchCustomerChoices(orgSlug: string, search: string): Promise<CustomerChoice[]> {
  const query = new URLSearchParams({ search });
  return request<CustomerChoice[]>(`${base(orgSlug)}/choices/customer/?${query.toString()}`);
}

export function fetchContactChoices(orgSlug: string, search: string): Promise<ContactChoice[]> {
  const query = new URLSearchParams({ search });
  return request<ContactChoice[]>(`${base(orgSlug)}/choices/contact/?${query.toString()}`);
}
