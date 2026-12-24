export type {
  AgentCommissionRecord,
  BankAccount,
  Invoice,
  PaymentMode,
  PaymentReceived,
  SalesOrder,
} from "../../dms/sales/api/types";

import type { PaymentMode } from "../../dms/sales/api/types";

export type SalesReturnStatus = "DRAFT" | "RECEIVED" | "CANCELLED";

export interface SalesReturnItem {
  id: string;
  product_id: string | null;
  invoice_item_id: string | null;
  description: string;
  hsn_code: string;
  unit: string;
  quantity: number;
  rate: string;
  gst_rate: string;
}

export interface SalesReturn {
  id: string;
  return_no: string;
  status: SalesReturnStatus;
  return_date: string;
  customer_id: string | null;
  contact_id: string | null;
  sales_order_id: string | null;
  order_no: string;
  invoice_id: string | null;
  invoice_no: string;
  customer_name: string;
  reason: string;
  notes: string;
  received_at: string | null;
  cancelled_at: string | null;
  credit_note_count: number;
  /** Its credit note that still counts -- raised when the goods are received. */
  credit_note: {
    id: string;
    credit_note_no: string;
    status: CreditNoteStatus;
    total: string;
    balance_remaining: string;
  } | null;
  items: SalesReturnItem[];
  created_at: string;
  updated_at: string;
}

export interface SalesReturnItemPayload {
  product_id?: string | null;
  invoice_item_id?: string | null;
  description: string;
  hsn_code?: string;
  unit?: string;
  quantity: number;
  rate: string | number;
  gst_rate: string | number;
}

export interface SalesReturnWritePayload {
  return_date?: string | null;
  customer_id?: string | null;
  contact_id?: string | null;
  sales_order_id?: string | null;
  invoice_id?: string | null;
  customer_name?: string;
  reason?: string;
  notes?: string;
  items: SalesReturnItemPayload[];
}

export type CreditNoteStatus = "OPEN" | "CLOSED" | "VOID";

export interface CreditNoteItem {
  id: string;
  product_id: string | null;
  description: string;
  hsn_code: string;
  unit: string;
  quantity: number;
  rate: string;
  gst_rate: string;
  taxable_amount: string;
  cgst_amount: string;
  sgst_amount: string;
  igst_amount: string;
  total_amount: string;
}

export interface CreditNoteApplication {
  id: string;
  kind: "INVOICE_CREDIT" | "REFUND";
  invoice_id: string | null;
  invoice_no: string;
  bank_account_id: string | null;
  bank_account_name: string;
  payment_mode: string;
  reference_no: string;
  applied_date: string;
  amount: string;
  notes: string;
  created_at: string;
}

export interface CreditNote {
  id: string;
  territory_id?: string;
  credit_note_no: string;
  status: CreditNoteStatus;
  credit_date: string;
  customer_id: string | null;
  contact_id: string | null;
  invoice_id: string | null;
  invoice_no: string;
  sales_return_id: string | null;
  return_no: string;
  reason: string;
  seller_name: string;
  seller_gstin: string;
  seller_state: string;
  seller_state_code: string;
  buyer_name: string;
  buyer_gstin: string;
  place_of_supply: string;
  place_of_supply_code: string;
  tax_mode: "INTRA" | "INTER";
  subtotal: string;
  cgst: string;
  sgst: string;
  igst: string;
  round_off: string;
  total: string;
  credits_used: string;
  balance_remaining: string;
  notes: string;
  voided_at: string | null;
  void_reason: string;
  items: CreditNoteItem[];
  applications: CreditNoteApplication[];
  created_at: string;
  updated_at: string;
}

export interface CreditNoteItemPayload {
  product_id?: string | null;
  description: string;
  hsn_code?: string;
  unit?: string;
  quantity: number;
  rate: string | number;
  gst_rate: string | number;
}

export interface CreditNoteWritePayload {
  credit_date?: string | null;
  customer_id?: string | null;
  contact_id?: string | null;
  invoice_id?: string | null;
  sales_return_id?: string | null;
  reason?: string;
  buyer_name?: string;
  buyer_gstin?: string;
  place_of_supply?: string;
  tax_mode?: "INTRA" | "INTER" | null;
  notes?: string;
  items: CreditNoteItemPayload[];
}

export interface ApplyCreditInvoicePayload {
  invoice_id: string;
  amount: string | number;
  applied_date?: string | null;
  notes?: string;
}

export interface RefundCreditNotePayload {
  amount: string | number;
  bank_account_id?: string | null;
  payment_mode?: string;
  reference_no?: string;
  applied_date?: string | null;
  notes?: string;
}

// ---- Bills (vendor bills, 2026-12-15) ----------------------------------------

export type BillStatus = "OPEN" | "PARTIALLY_PAID" | "PAID" | "VOID";

export interface BillItem {
  id?: string;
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
}

/** Who sells (the vendor) -- as the form shows it and the bill stores it. */
export interface BillVendorDetails {
  vendor_name: string;
  vendor_gstin: string;
  vendor_pan: string;
  contact_person: string;
  phone: string;
  email: string;
  vendor_address: string;
  source_of_supply: string;
}

/** Who buys (us: the territory the bill is filed at). */
export interface BillBuyerDetails {
  buyer_name: string;
  buyer_gstin: string;
  buyer_pan: string;
  buyer_address: string;
  buyer_state: string;
  buyer_phone: string;
  buyer_email: string;
}

export interface Bill extends BillVendorDetails, BillBuyerDetails {
  id: string;
  /** Ours, BL/<code>/<FY4>/<NNNN>; blank on a preview. */
  bill_no: string;
  /** The vendor's own number, typed. */
  vendor_bill_no: string;
  /** The vendor's bill itself, scanned or sent as a PDF (2026-12-18). */
  attachments?: ProofFile[];
  status: BillStatus;
  bill_date: string;
  /** When it must be paid (2026-12-19): bill date + credit days. */
  credit_days: number;
  due_date: string | null;
  /** Days until due, negative when overdue; null once nothing is owed (absent on a preview). */
  days_left?: number | null;
  overdue?: boolean;
  vendor_id: string | null;
  purchase_order_id: string | null;
  po_no: string;
  tax_mode: "INTRA" | "INTER";
  subtotal: string;
  cgst: string;
  sgst: string;
  igst: string;
  round_off: string;
  total: string;
  amount_paid: string;
  balance_due: string;
  notes: string;
  voided_at: string | null;
  void_reason: string;
  items: BillItem[];
  /** Payments made against it, void ones included (absent on a preview). */
  payments?: BillPayment[];
  territory_id: string;
  created_at: string;
  updated_at: string;
}

/** What New Bill starts from: us, and -- from an order or a picked vendor -- them. */
export interface BillChoices extends Partial<BillVendorDetails>, BillBuyerDetails {
  purchase_order_id: string | null;
  po_no: string;
  vendor_id: string | null;
  /** The order's, else the vendor's, credit days; null when neither has one (2026-12-19). */
  credit_days?: number | null;
  /** Where it came from: "order", "vendor", or "" when New Bill must ask. */
  credit_source?: "order" | "vendor" | "";
  /** From an order: what the store has received; NOT_RECEIVED -- this bill brings it in. */
  receive_status?: "" | "NOT_RECEIVED" | "PARTIALLY_RECEIVED" | "RECEIVED";
  items: Omit<BillItem, "taxable_amount" | "gst_amount" | "total_amount" | "id">[];
}

export interface BillLineWrite {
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

export interface BillWritePayload {
  purchase_order_id?: string | null;
  vendor_id?: string | null;
  vendor_bill_no: string;
  bill_date?: string;
  credit_days?: number | null;
  due_date?: string | null;
  items?: BillLineWrite[];
  notes?: string;
}

export interface BillPayment {
  payment_id: string;
  payment_no: string;
  payment_date: string;
  amount: string;
  status: PaymentMadeStatus;
}

// ---- Payment Planner (2026-12-19) -------------------------------------------

/** A bill with money still owed, as the Payment Planner lists it. */
export interface PlannerBill {
  bill_id: string;
  territory_id?: string;
  bill_no: string;
  vendor_bill_no: string;
  vendor_id: string | null;
  vendor_name: string;
  payment_priority: "HIGH" | "NORMAL" | "LOW";
  /** The vendor's stars (average of its ratings) and how many; 0 when none yet. */
  vendor_rating?: number;
  vendor_rating_count?: number;
  po_no: string;
  bill_date: string;
  credit_days: number;
  due_date: string;
  /** Negative when overdue. */
  days_left: number;
  total: string;
  amount_paid: string;
  balance_due: string;
  status: BillStatus;
}

/** Record payments: one set of details, the bills ticked and the amount against each. */
export interface PaymentsBatchPayload {
  payment_date: string;
  mode: string;
  reference_no?: string;
  paid_through: PaidThrough;
  bank_account_id?: string | null;
  notes?: string;
  allocations: { bill_id: string; amount: string }[];
}

// ---- Payments Made (2026-12-15) ---------------------------------------------

export type PaymentMadeStatus = "RECORDED" | "VOID";
/** Where the money went out from. */
export type PaidThrough = "BANK" | "CASH";

export interface PaymentMadeAllocation {
  id: string;
  bill_id: string;
  bill_no: string;
  vendor_bill_no: string;
  bill_date: string;
  bill_total: string;
  amount: string;
}

/** A proof file -- UTR receipt, cheque scan, bill photo (2026-12-15). */
export interface ProofFile {
  id: string;
  file_name: string;
  file_size: number;
  mime_type: string;
  url: string;
  created_at: string;
}

export interface PaymentMade {
  id: string;
  /** PM/<code>/<FY4>/<NNNN> */
  payment_no: string;
  status: PaymentMadeStatus;
  payment_date: string;
  vendor_id: string | null;
  vendor_name: string;
  amount: string;
  bank_charges: string;
  mode: PaymentMode;
  reference_no: string;
  paid_through: PaidThrough;
  bank_account_id: string | null;
  bank_account_label: string;
  notes: string;
  voided_at: string | null;
  void_reason: string;
  allocations: PaymentMadeAllocation[];
  attachments?: ProofFile[];
  territory_id: string;
  created_at: string;
  updated_at: string;
}

export interface PaymentMadeWritePayload {
  vendor_id?: string | null;
  payment_date?: string;
  amount: string;
  mode: PaymentMode;
  reference_no?: string;
  paid_through: PaidThrough;
  bank_account_id?: string | null;
  bank_charges?: string;
  allocations: { bill_id: string; amount: string }[];
  notes?: string;
  /** Proof files, sent with it as a form. */
  attachments?: File[];
}

// ---- Accounts Home and a company's statement (2026-12-16) ------------------

export interface DashboardFilters {
  date_from?: string;
  date_to?: string;
  /** A customer's id, or `name:<buyer name>` for a name-only buyer. */
  customer?: string;
  vendor?: string;
}

export interface DashboardCustomerRow {
  key: string;
  customer_id: string | null;
  name: string;
  invoice_count: number;
  invoiced: string;
  received: string;
  credit_notes: string;
  credit_applied: string;
  refunded: string;
  returns_count: number;
  returns_value: string;
  due: string;
  unused_credit: string;
  /** What they owe after everything in range; minus = we owe them. */
  balance: string;
}

export interface DashboardVendorRow {
  key: string;
  vendor_id: string | null;
  name: string;
  bill_count: number;
  billed: string;
  paid: string;
  due: string;
  /** Of what is due: past its due date / due within 7 days (2026-12-19). */
  overdue: string;
  due_week: string;
}

export interface AccountsDashboard {
  /** The inventory asset today, at cost price (2026-12-23). */
  stock_value?: string;
  date_from: string | null;
  date_to: string | null;
  receivables: {
    invoice_count: number;
    invoiced: string;
    received: string;
    due: string;
    credit_notes: string;
    credit_applied: string;
    refunded: string;
    unused_credit: string;
    returns_count: number;
    returns_value: string;
    returns_pending: number;
  };
  payables: {
    bill_count: number;
    billed: string;
    paid: string;
    due: string;
    overdue: string;
    due_week: string;
    /** Agent commissions + lead fees paid in the range. */
    commissions_paid: string;
    /** Payable right now: deal invoiced, not fully paid. */
    commissions_payable: string;
  };
  customers: DashboardCustomerRow[];
  vendors: DashboardVendorRow[];
}

export type StatementEntryKind =
  | "invoice"
  | "payment"
  | "return"
  | "credit_note"
  | "adjustment"
  | "refund";

export interface StatementEntry {
  kind: StatementEntryKind;
  date: string;
  reference: string;
  detail: string;
  debit: string;
  credit: string;
  /** For a line that moves nothing (an adjustment, goods returned): its amount. */
  amount: string | null;
  record_id: string | null;
  balance: string;
}

export interface CustomerStatement {
  customer: string;
  name: string;
  date_from: string | null;
  date_to: string | null;
  opening_balance: string;
  total_debit: string;
  total_credit: string;
  closing_balance: string;
  entries: StatementEntry[];
}
