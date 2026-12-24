/**
 * Sales module types.
 *
 * These mirror the backend's serializer output. Field names use snake_case to
 * match the JSON the API will send — converting at the boundary creates two
 * vocabularies for the same field, and the mapping drifts the moment somebody
 * adds one without updating the other.
 */

// ---- Enquiry ---------------------------------------------------------------

/**
 * WORKED OUT BY THE SERVER, never set by a screen (2026-11-28): Closed with a
 * confirmed sales order, Lost when every quote is rejected, Quoted with a draft
 * or sent quote, Open otherwise.
 */
export type EnquiryStatus = "OPEN" | "QUOTED" | "CLOSED" | "LOST";

/** The live (draft or confirmed) sales order of an enquiry or a quote. */
export interface SalesOrderSummary {
  id: string;
  order_no: string;
  status: SalesOrderStatus;
}

/** An address block, Zoho's (2026-11-30). Every part may be blank. */
export interface Address {
  street1: string;
  street2: string;
  city: string;
  state: string;
  zip_code: string;
  country: string;
}

/** A customer's address block (2026-12-01): Zoho Inventory's, attention and phone included. */
export interface CustomerAddress extends Address {
  attention: string;
  phone: string;
}

/**
 * A CONTACT PERSON of a customer (2026-12-01, Zoho Inventory's): the name in
 * parts and whole, the ways to reach them, and whether they are the primary.
 * `phone` is the number to call: mobile, else work phone.
 */
export interface Contact {
  id: string;
  salutation: string;
  first_name: string;
  last_name: string;
  name: string;
  email: string;
  work_phone: string;
  mobile: string;
  phone: string;
  designation: string;
  department: string;
  is_primary: boolean;
}

export type CustomerType = "BUSINESS" | "INDIVIDUAL";
export type GstTreatment =
  | ""
  | "REGISTERED_REGULAR"
  | "REGISTERED_COMPOSITION"
  | "UNREGISTERED"
  | "CONSUMER"
  | "OVERSEAS"
  | "SEZ";
/** A default, COPIED into sales orders and invoices when they are made (2026-12-01). */
export type PaymentTerms = "" | "DUE_ON_RECEIPT" | "NET_15" | "NET_30" | "NET_45" | "NET_60";

/**
 * A CUSTOMER, ZOHO INVENTORY'S KIND (the owner, 2026-12-01): a Business or an
 * Individual with its contact persons inside it (the primary first). `name`
 * is the DISPLAY NAME -- what lists, quotes and orders show.
 */
/** A record's owner as the API sends it (2026-12-09). */
export interface RecordOwner {
  id: string;
  name: string;
}

export interface Customer {
  /** The app it was made in (2026-12-24). */
  source_app?: string;
  /** The record's owner (2026-12-09): the creator unless changed on Edit; sees the record. */
  owner?: RecordOwner | null;
  /** Where it is filed (2026-12-09): the Owner picker offers who can see it. */
  territory_id?: string;
  id: string;
  customer_type: CustomerType;
  name: string;
  company_name: string;
  email: string;
  work_phone: string;
  mobile: string;
  gst_treatment: GstTreatment;
  gstin: string;
  place_of_supply: string;
  pan: string;
  payment_terms: PaymentTerms;
  website: string;
  billing_address: CustomerAddress;
  shipping_address: CustomerAddress;
  contacts: Contact[];
  created_at: string;
}

export interface Enquiry {
  owner?: RecordOwner | null;
  territory_id?: string;
  id: string;
  /** The enquiry's own number, e.g. ENQ/26-27/0042 --- unique per dealership. */
  enquiry_no: string;
  /** Its customer (2026-12-01: every enquiry has one). */
  customer_id: string;
  /** WHO IT IS FOR, by name: the customer's display name. */
  customer_name: string;
  /**
   * WHO, AND HOW TO REACH THEM (2026-11-27): the customer's details. The
   * enquiry keeps no contact person, phone, address or pincode of its own.
   */
  customer: Customer;
  /** The contact person named on the enquiry, else the customer's primary; null with none. */
  contact: Contact | null;
  /** The contact actually named (null: none chosen, the first is shown). */
  contact_id: string | null;
  remarks: string;
  source?: string;
  status: EnquiryStatus;
  confirmed_quote_id: string | null;
  /** The confirmed sales order's number; null until the enquiry is closed. */
  oc_number: string | null;
  sales_order: SalesOrderSummary | null;
  agent_id?: string | null;
  agent_name?: string;
  lead_fee?: number;
  lead_fee_status?: "NONE" | "DUE" | "PAID";
  followups: Followup[];
  quotes: Quotation[];
  site_details?: SiteDetails | null;
  service_reports?: ServiceReport[];
  water_reports?: WaterReport[];
  complaints?: Complaint[];
  created_at: string;
  updated_at: string;
}

export interface SiteDetails {
  service_type: string | null;
  technician: string | null;
  dc_number: string | null;
  service_interval: string | null;
  last_serviced_date: string | null;
  notes: string | null;
}

export interface ServiceReport {
  id: string;
  report_code: string;
  date: string;
  technician: string;
  zone: string;
  remarks: string;
  client_name: string;
  status: "COMPLETED" | "AWAITING_CLIENT_SIGN";
}

export interface WaterReport {
  id: string;
  date: string;
  ph: string;
  tds: string;
  hardness: string;
}

export interface Complaint {
  id: string;
  date: string;
  issue: string;
  status: "OPEN" | "IN_PROGRESS" | "RESOLVED";
  priority: "LOW" | "MEDIUM" | "HIGH";
}


export interface NewEnquiry {
  owner_user_id?: string | null;
  /** The picked customer (the New Enquiry page picks; it never types one). */
  customer_id?: string | null;
  customer_name?: string;
  /** One of the customer's contacts (optional). */
  contact_id?: string | null;
  remarks: string;
  followup_remarks: string;
  /** null: no next follow-up date. */
  followup_next_date: string | null;
  agent_id?: string | null;
  agent_name?: string;
  lead_fee?: number;
}

// ---- Followup --------------------------------------------------------------

export interface Followup {
  id: string;
  remarks: string;
  next_followup_date: string;
  entered_date: string;
}

export interface NewFollowup {
  remarks: string;
  next_followup_date: string;
}

// ---- Quotation -------------------------------------------------------------

/** STANDARD or AMC (2026-11-27; STANDARD was NORMAL, and spares quotes became STANDARD). */
export type QuoteType = "STANDARD" | "AMC";
/** Draft -> Sent -> Confirmed (by its sales order) / Rejected (2026-11-28). */
/** REVISED (2026-11-30): a newer version replaced it; kept as it was sent. */
export type QuotationStatus = "DRAFT" | "SENT" | "CONFIRMED" | "REJECTED" | "REVISED";
/** A PRODUCT's kind (unchanged): a machine, a spare part, or an AMC plan. */


/** A work order line is work done or a thing supplied (2026-12-03). */
export type LineType = "SERVICE" | "PART";

export interface QuotationItem {
  id: string;
  product_id: string | null;
  /** The picked item's name as the line was written (2026-12-02); the server's. */
  item_name?: string;
  /** Optional beside an item (2026-12-02); a custom line needs it. */
  description: string;
  hsn: string;
  /** The item's unit when the line was written (2026-11-27); blank on older lines. */
  unit?: string;
  base_price: number;
  margin: number;
  gst_rate: number;
  quantity: number;
  /**
   * WORK ORDER LINES ONLY (2026-12-03): Service or Part, as the picked item
   * is (a Service item is a Service, a Goods item a Part). Every work order
   * line is an item, so nothing else decides it.
   */
  line_type?: LineType;
}

export interface AddressDetails {
  company_name: string;
  contact_person?: string;
  phone?: string;
  email?: string;
  gst?: string;
  pan?: string;
  address: string;
  state?: string;
}

/**
 * A QUOTE'S ENQUIRY, IN SHORT (piece 2-0, 2026-12-09): what the quote screens
 * show of it. It travels with the quote, because the Quotations screen reads
 * quotes from their own list and a quote's owner may not see its enquiry. A
 * whole `Enquiry` fits it too, so the Enquiries screen passes its own.
 */
export type QuoteEnquiry = Pick<
  Enquiry,
  "id" | "enquiry_no" | "status" | "customer_name" | "agent_name" | "contact" | "territory_id"
>;

export interface Quotation {
  owner?: RecordOwner | null;
  territory_id?: string;
  id: string;
  /**
   * The enquiry it was made from -- or null: a quote made with NO enquiry
   * (the owner, 2026-12-02, Zoho's way).
   */
  enquiry_id?: string | null;
  /** That enquiry in short (null: none). Sent on the quote lists, 2026-12-09. */
  enquiry?: QuoteEnquiry | null;
  /** Who the quote is for: its enquiry's customer, or the one picked on it. */
  customer_id: string;
  customer_name: string;
  /** One of the customer's contact persons, if one was named. */
  contact_id?: string | null;
  /** Its enquiry's number; on a quote with no enquiry, whatever was typed. */
  reference_no?: string | null;
  /** Its live sales order, once converted. */
  sales_order: SalesOrderSummary | null;
  title: string;
  quote_no: string;
  amount: number;
  date: string;
  type: QuoteType;
  /** The AMC type's name as the quote was saved; "" on a standard quote. */
  amc_type?: string;
  /** Which of the organisation's types; null beside a name written before them. */
  amc_type_id?: string | null;
  service_interval?: string | null;
  status: QuotationStatus;
  /** When it was started (the list sorts by it). */
  created_at?: string;
  /** The version this one replaced (2026-11-30); null on an original. */
  revised_from_id?: string | null;
  /** 0 for the original, 1 for -R1, ... */
  revision_no?: number;
  /** Why it was revised; empty on an original. */
  revision_reason?: string;
  /**
   * VALIDITY (2026-11-30): Net 15 / 30 / 45 / 90, counted from the day it is
   * sent. `sent_on` and `valid_until` (its last valid day) are set on sending;
   * a draft has neither. `days_left` / `is_expired` are the SERVER's, on
   * India's today, for a Sent quote only (null / false otherwise).
   */
  validity_days?: QuoteValidityDays;
  sent_on?: string | null;
  valid_until?: string | null;
  days_left?: number | null;
  is_expired?: boolean;
  from_details: AddressDetails;
  to_details: AddressDetails;
  bank?: BankDetails | null;
  selected_bank_id: string;
  items: QuotationItem[];
  terms: string;
  agent_id?: string | null;
  agent_name?: string;
  commission_type?: "PERCENTAGE" | "FIXED";
  commission_rate?: number;
  commission_amount?: number;
  commission_status?: "NONE" | "PENDING" | "PAYABLE" | "PARTIALLY_PAID" | "PAID";
  paid_amount?: number;
  balance_amount?: number;
  payouts?: AgentPayoutItem[];
}

/** A quote's validity, in days (2026-11-30). */
export type QuoteValidityDays = 15 | 30 | 45 | 90;

export interface NewQuotation {
  owner_user_id?: string | null;
  title: string;
  /**
   * A QUOTE WITH NO ENQUIRY (2026-12-02): who it is for and the reference typed
   * on it. Ignored for a quote made from an enquiry, which takes the enquiry's.
   */
  customer_id?: string | null;
  contact_id?: string | null;
  reference_no?: string;
  quote_no: string;
  validity_days: QuoteValidityDays;
  type: QuoteType;
  /** One of the organisation's AMC types; its name is the server's to copy. */
  amc_type_id?: string | null;
  service_interval?: string | null;
  /** "Save as Draft" or "Save and Send"; the server decides the rest. */
  status: "DRAFT" | "SENT";
  from_details: AddressDetails;
  to_details: AddressDetails;
  selected_bank_id: string;
  items: Omit<QuotationItem, "id">[];
  terms: string;
  agent_id?: string | null;
  agent_name?: string;
  commission_type?: "PERCENTAGE" | "FIXED";
  commission_rate?: number;
  commission_amount?: number;
}

export interface AgentPayoutAttachment {
  id: string;
  file_url: string;
  file_name: string;
  file_size: number;
}

export interface AgentPayoutItem {
  id: string;
  amount: number;
  payment_ref: string;
  paid_at: string | null;
  notes?: string;
  attachments: AgentPayoutAttachment[];
}

export interface AgentCommissionRecord {
  type: "COMMISSION" | "LEAD_FEE";
  id: string;
  reference_id: string;
  enquiry_id: string;
  deal_title: string;
  quote_no: string;
  customer_name: string;
  agent_id: string | null;
  agent_name: string;
  amount: number;
  paid_amount?: number;
  balance_amount?: number;
  rate: number;
  commission_type: "PERCENTAGE" | "FIXED";
  status: string;
  payment_ref: string;
  paid_at: string | null;
  created_at: string | null;
  payouts?: AgentPayoutItem[];
}

// ---- Bank Account ----------------------------------------------------------

export interface BankAccount {
  id: string;
  source_app?: string;
  unit_id?: string | null;
  is_org_bank?: boolean;
  ownership?: "ORGANIZATION" | "DEALER";
  bank_name: string;
  account_no: string;
  ifsc_code: string;
  branch_name?: string;
  is_default?: boolean;
  is_active?: boolean;
  /** R4: whose it is, for the owner's list. */
  territory_name?: string;
}

/** `territory`: the owner's to choose on a new one; left out, the organisation's. */
export type NewBankAccount = Omit<BankAccount, "id" | "territory_name"> & { territory?: string };

/** An account as a document prints it (R4: its reader may not see the account itself). */
export type BankDetails = Pick<BankAccount, "bank_name" | "account_no" | "ifsc_code" | "branch_name">;

// ---- Items (the quote form's item picker reads these) -----------------------

/**
 * An item (DMS -> Items, 2026-11-27), as in Zoho: the item, then its SALES
 * information (selling price, tax, sales description) and PURCHASE information
 * (cost price, purchase description), each switched on or off. No category, no
 * specs. The quote picker gets only active items with sales information on.
 */
export interface ProductPreset {
  id: string;
  unit_id?: string | null;
  is_global?: boolean;
  ownership?: "OEM" | "DEALER";
  name: string;
  item_code?: string | null;
  item_type?: "GOODS" | "SERVICE";
  unit?: string;
  hsn: string;
  image?: string;
  is_active?: boolean;
  /** Sales information. */
  is_sellable?: boolean;
  /** The selling price. */
  base_price: number;
  /** The tax (GST rate). */
  gst_rate: number;
  sales_description: string;
  /** Purchase information. */
  is_purchasable?: boolean;
  cost_price?: number | null;
  purchase_description?: string;
}

export type NewProductPreset = Omit<ProductPreset, "id">;

/** What deleting a quotation would affect (GET .../quotations/<id>/dependencies/). */
export interface QuotationDependencies {
  quote_type: QuoteType;
  is_confirmed: boolean;
  techno_commercial_documents: number;
  commission_payouts: number;
  /** Set when the quote cannot be deleted at all; the reason is shown as-is. */
  blocked_reason: string | null;
  has_dependents: boolean;
}

// ---- Sales order (the CO, 2026-11-28) ---------------------------------------

/**
 * Draft -> Confirmed -> Invoiced -> Void (Invoiced 2026-11-30: set by issuing
 * the order's invoice, undone by voiding it). Paid comes with Payments Received.
 */
export type SalesOrderStatus = "DRAFT" | "CONFIRMED" | "INVOICED" | "PARTIALLY_PAID" | "PAID" | "VOID";

export interface SalesOrderItem extends QuotationItem {
  taxable_amount: number;
  gst_amount: number;
  total_amount: number;
}

export interface StatusChange {
  id: string;
  /** The app the change was made in. */
  source_app?: string;
  document: "ENQUIRY" | "QUOTATION" | "SALES_ORDER" | "INVOICE";
  from_status: string;
  to_status: string;
  reason: string;
  at: string;
  by_user_id: string | null;
}

export interface SalesOrder {
  /** The app it was made in (2026-12-24). */
  source_app?: string;
  owner?: RecordOwner | null;
  territory_id?: string;
  id: string;
  order_no: string;
  type: QuoteType;
  status: SalesOrderStatus;
  /** Null for an order made from a quote with no enquiry (2026-12-02). */
  enquiry_id: string | null;
  enquiry_no: string | null;
  /** Who the order is for. */
  customer_id: string;
  company_id?: string | null;
  /** The quote it was converted from; null on a DIRECT order (2026-12-02). */
  quotation_id: string | null;
  quote_no: string | null;
  quote_title: string | null;
  /** A direct order's own reference, typed freely; "" on an order from a quote. */
  reference_no: string;
  site_id: string | null;
  site_name: string | null;
  /** The seller as the quote printed it. */
  from_details: AddressDetails;
  /** Who sells, as the order keeps it (2026-12-02, laid out as a quote's "From"). */
  from_company_name: string;
  from_address: string;
  from_phone: string;
  from_email: string;
  from_state: string;
  from_gst: string;
  from_pan: string;
  order_date: string;
  expected_date: string | null;
  customer_name: string;
  contact_person: string;
  phone: string;
  email: string;
  gst: string;
  /** The customer's PAN and place of supply, as a quote's "To" (2026-12-02). */
  pan: string;
  place_of_supply: string;
  billing_address: string;
  shipping_address: string;
  shipping_pincode: string;
  /** As on a quote: the type's name when saved, and which type it is. */
  amc_type: string;
  amc_type_id: string | null;
  service_interval: string;
  amc_start: string | null;
  amc_end: string | null;
  terms: string;
  notes: string;
  items: SalesOrderItem[];
  amount: number;
  confirmed_at: string | null;
  voided_at: string | null;
  void_reason: string;
  /** Its draft or issued invoice (one per order), if any. */
  invoice: { id: string; invoice_no: string; status: InvoiceStatus } | null;
  packing_status?: PackingStatus;
  created_at: string;
  updated_at: string;
  /** On the detail read only. */
  history?: StatusChange[];
}

// ---- Invoice (a tax invoice, from an order or standalone, 2026-11-30) ------

/** No draft: an invoice is saved Sent, numbered, and only ever voided (never "Issued"). */
export type InvoiceStatus = "SENT" | "PARTIALLY_PAID" | "PAID" | "VOID";

/** Same state as the seller: CGST + SGST. Another state: IGST. */
export type TaxMode = "INTRA" | "INTER";

/** Money comes as strings with two decimals (DRF's Decimal): paise survive. */
export interface InvoiceItem {
  id: string;
  product_id: string | null;
  description: string;
  hsn: string;
  unit: string;
  quantity: number;
  /** The quote's and order's shape: base price and margin %; `rate` = base with margin. */
  base_price: string;
  margin: string;
  rate: string;
  gst_rate: string;
  taxable_amount: string;
  cgst_amount: string;
  sgst_amount: string;
  igst_amount: string;
  total_amount: string;
}

export interface Invoice {
  id: string;
  /** Where it is filed: its accounts are that territory's (R4). */
  territory_id?: string;
  /** IN/DLM/2627/0001. Blank on the review page's preview, before Create. */
  invoice_no: string;
  status: InvoiceStatus;
  /** Null for a standalone invoice. */
  sales_order_id: string | null;
  order_no: string | null;
  order_status: SalesOrderStatus | null;
  enquiry_id: string | null;
  enquiry_no: string | null;
  company_id: string | null;
  contact_id: string | null;
  invoice_date: string;
  tin: string;
  po_number: string;
  seller_name: string;
  seller_gstin: string;
  seller_pan: string;
  seller_address: string;
  seller_state: string;
  seller_state_code: string;
  seller_phone: string;
  seller_email: string;
  buyer_name: string;
  /** Blank = an unregistered buyer (B2C). */
  buyer_gstin: string;
  /** From the GSTIN (its 3rd to 12th characters); blank when unregistered. */
  buyer_pan: string;
  contact_person: string;
  phone: string;
  email: string;
  billing_address: string;
  shipping_address: string;
  place_of_supply: string;
  place_of_supply_code: string;
  tax_mode: TaxMode;
  subtotal: string;
  cgst: string;
  sgst: string;
  igst: string;
  round_off: string;
  total: string;
  amount_paid: string;
  balance_due: string;
  /** Of amount_paid, how much credit notes settled rather than money. */
  credits_applied?: string;
  /** A tag beside the payment status, from received sales returns (2026-12-15). */
  return_status?: InvoiceReturnStatus;
  bank_account_id: string | null;
  bank: { bank_name: string; account_no: string; ifsc_code: string; branch_name: string } | null;
  terms: string;
  notes: string;
  items: InvoiceItem[];
  issued_at: string | null;
  voided_at: string | null;
  void_reason: string;
  created_at: string;
  updated_at: string;
}

/** What Create still needs, as the preview reports it. */
export type InvoiceMissing =
  | "territory_code"
  | "seller_gstin"
  | "place_of_supply"
  | "buyer_name"
  | "lines";

/** The review page's preview: the whole invoice, NOT saved, and what is missing. */
export interface InvoicePreview extends Invoice {
  missing: InvoiceMissing[];
}

/** A standalone invoice's line, in the quote's shape: base, margin %, tax %. */
export interface InvoiceLineInput {
  product_id: string | null;
  description: string;
  hsn: string;
  unit: string;
  quantity: number;
  base_price: number;
  margin: number;
  gst_rate: number;
}

/** A standalone invoice's customer, as typed in "To (Company / Contact)". */
export interface InvoiceToDetails {
  buyer_name: string;
  contact_person: string;
  phone: string;
  email: string;
  billing_address: string;
  shipping_address: string;
}

/**
 * What the review page sends to preview and to create: an order, OR a company
 * and/or contact with lines; then the invoice's own details and any GSTIN
 * that was missing.
 */
export interface InvoiceChoices {
  order_id?: string;
  company_id?: string | null;
  contact_id?: string | null;
  lines?: InvoiceLineInput[];
  to_details?: InvoiceToDetails;
  /** Ship To for this invoice only; left out: the order's / company's. */
  shipping_address?: string;
  invoice_date?: string;
  tin?: string;
  po_number?: string;
  place_of_supply?: string;
  bank_account_id?: string | null;
  terms?: string | null;
  notes?: string;
  seller_gstin?: string;
  buyer_gstin?: string;
}

/** What Edit (a draft) may send; every field optional. */
export type SalesOrderUpdate = Partial<
  Pick<
    SalesOrder,
    | "order_date"
    | "expected_date"
    | "customer_name"
    | "contact_person"
    | "phone"
    | "email"
    | "gst"
    | "billing_address"
    | "shipping_address"
    | "shipping_pincode"
    | "amc_type_id"
    | "service_interval"
    | "amc_start"
    | "amc_end"
    | "terms"
    | "notes"
    | "reference_no"
    | "from_company_name"
    | "from_address"
    | "from_phone"
    | "from_email"
    | "from_state"
    | "from_gst"
    | "from_pan"
    | "pan"
    | "place_of_supply"
  >
> & { items?: Omit<QuotationItem, "id">[]; owner_user_id?: string | null };

/**
 * New Sales Order: a DIRECT order (2026-12-02), no quote and no enquiry, for
 * the customer named. What the form leaves empty comes from the customer.
 */
export type NewSalesOrder = SalesOrderUpdate & {
  customer_id: string;
  contact_id?: string | null;
  type: QuoteType;
  items: Omit<QuotationItem, "id">[];
};

/** A customer's site an AMC order may cover. */
export interface SiteChoice {
  id: string;
  oc_number: string;
  site_name: string;
  address: string;
}

export type PaymentStatus = "RECORDED" | "VOID";
export type InvoiceReturnStatus = "NONE" | "PARTIALLY_RETURNED" | "RETURNED";

export type PaymentMode = "CASH" | "CHEQUE" | "BANK_TRANSFER" | "UPI" | "CARD" | "OTHER";
export type DepositKind = "BANK" | "CASH" | "UNDEPOSITED_FUNDS";

export interface PaymentAllocation {
  id: string;
  invoice_id: string;
  invoice_no: string;
  invoice_date: string;
  invoice_total: string;
  invoice_status: InvoiceStatus;
  amount: string;
}

export interface PaymentAttachment {
  id: string;
  file_name: string;
  file_size: number;
  mime_type: string;
  url: string;
  created_at: string;
}

export interface PaymentReceived {
  id: string;
  payment_no: string;
  status: PaymentStatus;
  payment_date: string;
  company_id: string | null;
  contact_id: string | null;
  customer_name: string;
  amount: string;
  bank_charges: string;
  mode: PaymentMode;
  reference_no: string;
  deposit_kind: DepositKind;
  bank_account_id: string | null;
  bank: { bank_name: string; account_no: string; ifsc_code: string; branch_name: string } | null;
  notes: string;
  allocations: PaymentAllocation[];
  attachments: PaymentAttachment[];
  recorded_at: string | null;
  voided_at: string | null;
  void_reason: string;
  created_at: string;
  updated_at: string;
}

export interface RecordPaymentPayload {
  amount: string | number;
  payment_date?: string;
  mode: PaymentMode;
  reference_no?: string;
  deposit_kind: DepositKind;
  bank_account_id?: string | null;
  bank_charges?: string | number;
  company_id?: string | null;
  contact_id?: string | null;
  allocations: Array<{ invoice_id: string; amount: string | number }>;
  notes?: string;
  attachments?: File[];
}

export type PackageStatus = "PACKED" | "VOID";
export type PackingStatus = "NOT_APPLICABLE" | "NOT_PACKED" | "PARTIALLY_PACKED" | "PACKED";

export interface PackableOrderLine {
  order_item_id: string;
  description: string;
  hsn_code: string;
  unit: string;
  ordered_qty: number;
  packed_qty: number;
  remaining_qty: number;
}

export interface PackableOrder {
  id: string;
  order_no: string;
  order_date: string;
  status: SalesOrderStatus;
  customer_id: string | null;
  customer_name: string;
  contact_person: string;
  phone: string;
  shipping_address: string;
  billing_address: string;
  lines: PackableOrderLine[];
}

export interface PackageItem {
  id: string;
  order_item_id: string;
  description: string;
  hsn_code: string;
  unit: string;
  quantity: number;
}

export interface PackageRecord {
  id: string;
  package_no: string;
  status: PackageStatus;
  sales_order_id: string;
  order_no: string;
  order_date: string;
  customer_id: string;
  customer_name: string;
  contact_person: string;
  phone: string;
  from_company_name: string;
  from_address: string;
  from_phone: string;
  package_date: string;
  shipping_address: string;
  notes: string;
  items: PackageItem[];
  total_quantity: number;
  packed_at: string | null;
  voided_at: string | null;
  void_reason: string;
  created_at: string;
  updated_at: string;
}

export interface CreatePackagePayload {
  order_id: string;
  package_date?: string;
  shipping_address?: string;
  notes?: string;
  lines: Array<{ order_item_id: string; quantity: number }>;
}
