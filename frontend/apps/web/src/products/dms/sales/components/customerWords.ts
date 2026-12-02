/**
 * The words and lists of the Customer (Zoho Inventory's kind, 2026-12-01), in
 * one place for the form, the panel and the lists. The codes are the server's.
 */

import type { CustomerType, GstTreatment, PaymentTerms } from "../api/types";

export const CUSTOMER_TYPE_LABEL: Record<CustomerType, string> = {
  BUSINESS: "Business",
  INDIVIDUAL: "Individual",
};

export const GST_TREATMENT_LABEL: Record<Exclude<GstTreatment, "">, string> = {
  REGISTERED_REGULAR: "Registered Business - Regular",
  REGISTERED_COMPOSITION: "Registered Business - Composition",
  UNREGISTERED: "Unregistered Business",
  CONSUMER: "Consumer",
  OVERSEAS: "Overseas",
  SEZ: "Special Economic Zone",
};

/** The treatments that carry a GSTIN (the server's `GSTIN_TREATMENTS`). */
export const GSTIN_TREATMENTS: GstTreatment[] = [
  "REGISTERED_REGULAR",
  "REGISTERED_COMPOSITION",
  "SEZ",
];

/** A default, copied into sales orders and invoices when they are made. */
export const PAYMENT_TERMS_LABEL: Record<Exclude<PaymentTerms, "">, string> = {
  DUE_ON_RECEIPT: "Due on receipt",
  NET_15: "Net 15",
  NET_30: "Net 30",
  NET_45: "Net 45",
  NET_60: "Net 60",
};

export const SALUTATIONS = ["Mr.", "Mrs.", "Ms.", "Miss", "Dr."] as const;

/** India's states and union territories: the place of supply decides IGST vs CGST + SGST. */
export const INDIAN_STATES = [
  "Andaman and Nicobar Islands",
  "Andhra Pradesh",
  "Arunachal Pradesh",
  "Assam",
  "Bihar",
  "Chandigarh",
  "Chhattisgarh",
  "Dadra and Nagar Haveli and Daman and Diu",
  "Delhi",
  "Goa",
  "Gujarat",
  "Haryana",
  "Himachal Pradesh",
  "Jammu and Kashmir",
  "Jharkhand",
  "Karnataka",
  "Kerala",
  "Ladakh",
  "Lakshadweep",
  "Madhya Pradesh",
  "Maharashtra",
  "Manipur",
  "Meghalaya",
  "Mizoram",
  "Nagaland",
  "Odisha",
  "Puducherry",
  "Punjab",
  "Rajasthan",
  "Sikkim",
  "Tamil Nadu",
  "Telangana",
  "Tripura",
  "Uttar Pradesh",
  "Uttarakhand",
  "West Bengal",
] as const;
