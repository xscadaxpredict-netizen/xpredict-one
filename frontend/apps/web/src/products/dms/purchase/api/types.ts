import type { RecordOwner } from "../../sales/api/types";
import type { AttachedFile } from "../../../../shared/components/Attachments";
export type VendorStatus = "ACTIVE" | "INACTIVE";
export type PaymentPriority = "HIGH" | "NORMAL" | "LOW";
export type PurchaseOrderStatus = "DRAFT" | "SENT" | "CANCELLED";
export type DeliveryType = "ORGANIZATION" | "CUSTOMER";

export interface VendorContact {
  id?: string;
  salutation: string;
  first_name: string;
  last_name: string;
  name?: string;
  email: string;
  work_phone: string;
  mobile: string;
  phone?: string;
  designation: string;
  department: string;
  is_primary?: boolean | null;
}

export interface VendorPurchaseOrderSummary {
  id: string;
  po_no: string;
  po_date: string;
  expected_delivery_date: string | null;
  status: PurchaseOrderStatus;
  total_amount: string;
}

export interface Vendor {
  id: string;
  /** The app it was made in (2026-12-24). */
  source_app?: string;
  name: string;
  company_name: string;
  salutation: string;
  first_name: string;
  last_name: string;
  email: string;
  work_phone: string;
  mobile: string;
  website: string;
  gst_treatment: string;
  gstin: string;
  pan: string;
  source_of_supply: string;
  payment_terms: string;
  /** Credit period in days (2026-12-19); null = not set. */
  credit_days: number | null;
  payment_priority: PaymentPriority;
  /** Its stars (Procurement's ratings) -- sent in Accounts and Procurement only. */
  rating?: number;
  rating_count?: number;
  billing_attention: string;
  billing_street1: string;
  billing_street2: string;
  billing_city: string;
  billing_state: string;
  billing_zip_code: string;
  billing_country: string;
  billing_phone: string;
  billing_address: string;
  shipping_attention: string;
  shipping_street1: string;
  shipping_street2: string;
  shipping_city: string;
  shipping_state: string;
  shipping_zip_code: string;
  shipping_country: string;
  shipping_phone: string;
  shipping_address: string;
  bank_name: string;
  bank_account_name: string;
  bank_account_no: string;
  bank_ifsc: string;
  notes: string;
  status: VendorStatus;
  contacts: VendorContact[];
  purchase_orders?: VendorPurchaseOrderSummary[];
  created_at: string;
  updated_at: string;
}

export interface VendorWritePayload {
  name: string;
  company_name?: string;
  salutation?: string;
  first_name?: string;
  last_name?: string;
  email?: string;
  work_phone?: string;
  mobile?: string;
  website?: string;
  gst_treatment?: string;
  gstin?: string;
  pan?: string;
  source_of_supply?: string;
  payment_terms?: string;
  credit_days?: number | null;
  payment_priority?: PaymentPriority;
  billing_attention?: string;
  billing_street1?: string;
  billing_street2?: string;
  billing_city?: string;
  billing_state?: string;
  billing_zip_code?: string;
  billing_country?: string;
  billing_phone?: string;
  shipping_attention?: string;
  shipping_street1?: string;
  shipping_street2?: string;
  shipping_city?: string;
  shipping_state?: string;
  shipping_zip_code?: string;
  shipping_country?: string;
  shipping_phone?: string;
  bank_name?: string;
  bank_account_name?: string;
  bank_account_no?: string;
  bank_ifsc?: string;
  notes?: string;
  status?: VendorStatus;
  contacts?: VendorContact[];
}

export interface PurchaseOrderItem {
  id: string;
  product_id: string | null;
  item_name: string;
  description: string;
  hsn_code: string;
  unit: string;
  quantity: number;
  rate: string;
  discount_pct: string;
  gst_rate: string;
  taxable_amount: string;
  gst_amount: string;
  total_amount: string;
  sort_order: number;
}

export interface PurchaseOrderHistoryItem {
  id: string;
  /** The app it was done in. */
  source_app?: string;
  action: string;
  from_status: string;
  to_status: string;
  actor_user_id: string | null;
  actor_name: string;
  reason: string;
  created_at: string;
}

export type ReceiveStatus = "" | "NOT_RECEIVED" | "PARTIALLY_RECEIVED" | "RECEIVED";

export interface PurchaseOrder {
  id: string;
  /** The app it was made in (2026-12-24). */
  source_app?: string;
  /** What has arrived (Inventory, 2026-12-23): "" when there is nothing to receive. */
  receive_status?: ReceiveStatus;
  /** Per goods line: `item_id` is the order line's id. */
  received?: { item_id: string; accepted: number; rejected: number }[];
  /** Its owner (2b-2b, 2026-12-11): the maker unless the form named somebody. */
  owner?: RecordOwner | null;
  /** Where it is filed: the Owner picker offers those who can see it. */
  territory_id?: string;
  po_no: string;
  vendor_id: string;
  sales_order_id: string | null;
  sales_order_no: string;
  delivery_customer_id: string | null;
  status: PurchaseOrderStatus;
  po_date: string;
  expected_delivery_date: string | null;
  reference_no: string;
  payment_terms: string;
  credit_days: number | null;
  shipment_preference: string;
  delivery_type: DeliveryType;
  from_company_name: string;
  from_address: string;
  from_phone: string;
  from_email: string;
  from_state: string;
  from_gst: string;
  from_pan: string;
  vendor_name: string;
  contact_person: string;
  phone: string;
  email: string;
  vendor_gst: string;
  vendor_pan: string;
  source_of_supply: string;
  vendor_billing_address: string;
  delivery_name: string;
  delivery_address: string;
  delivery_phone: string;
  tax_mode: "INTRA" | "INTER";
  subtotal: string;
  cgst_total: string;
  sgst_total: string;
  igst_total: string;
  round_off: string;
  total_amount: string;
  terms_and_conditions: string;
  notes: string;
  cancel_reason: string;
  sent_at: string | null;
  cancelled_at: string | null;
  items: PurchaseOrderItem[];
  history: PurchaseOrderHistoryItem[];
  /** Files kept on it -- the PO hard copy, a signed scan (2026-12-18). */
  attachments?: AttachedFile[];
  created_at: string;
  updated_at: string;
  /** Accounts only (2026-12-15): its live bill -- one per order -- or null. */
  bill?: { id: string; bill_no: string; status: string } | null;
}

export interface PurchaseOrderItemWrite {
  product_id?: string | null;
  item_name: string;
  description?: string;
  hsn_code?: string;
  unit?: string;
  quantity: number;
  rate: string;
  discount_pct?: string;
  gst_rate?: string;
}

export interface PurchaseOrderWritePayload {
  vendor_id?: string | null;
  vendor_name?: string;
  contact_person?: string;
  phone?: string;
  email?: string;
  vendor_gst?: string;
  vendor_pan?: string;
  vendor_billing_address?: string;
  sales_order_id?: string | null;
  delivery_customer_id?: string | null;
  po_date?: string | null;
  expected_delivery_date?: string | null;
  reference_no?: string;
  payment_terms?: string;
  credit_days?: number | null;
  shipment_preference?: string;
  delivery_type?: DeliveryType;
  from_company_name?: string;
  from_address?: string;
  from_phone?: string;
  from_email?: string;
  from_state?: string;
  from_gst?: string;
  from_pan?: string;
  source_of_supply?: string;
  delivery_name?: string;
  delivery_address?: string;
  delivery_phone?: string;
  terms_and_conditions?: string;
  notes?: string;
  send_now?: boolean;
  items: PurchaseOrderItemWrite[];
}
