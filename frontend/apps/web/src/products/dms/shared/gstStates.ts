/**
 * INDIA'S STATES AND UNION TERRITORIES, with their GST state codes -- the first
 * two digits of every GSTIN registered there. Mirrors `GST_STATES` in
 * `backend/core/organizations/identifiers.py`.
 *
 * A tax invoice's place of supply is one of these: the seller's state equal to
 * it is CGST + SGST, anything else IGST. Addresses store the NAME, so the
 * company form offers this list instead of free text (the owner, 2026-11-30).
 */
export const GST_STATES: { code: string; name: string }[] = [
  { code: "01", name: "Jammu and Kashmir" },
  { code: "02", name: "Himachal Pradesh" },
  { code: "03", name: "Punjab" },
  { code: "04", name: "Chandigarh" },
  { code: "05", name: "Uttarakhand" },
  { code: "06", name: "Haryana" },
  { code: "07", name: "Delhi" },
  { code: "08", name: "Rajasthan" },
  { code: "09", name: "Uttar Pradesh" },
  { code: "10", name: "Bihar" },
  { code: "11", name: "Sikkim" },
  { code: "12", name: "Arunachal Pradesh" },
  { code: "13", name: "Nagaland" },
  { code: "14", name: "Manipur" },
  { code: "15", name: "Mizoram" },
  { code: "16", name: "Tripura" },
  { code: "17", name: "Meghalaya" },
  { code: "18", name: "Assam" },
  { code: "19", name: "West Bengal" },
  { code: "20", name: "Jharkhand" },
  { code: "21", name: "Odisha" },
  { code: "22", name: "Chhattisgarh" },
  { code: "23", name: "Madhya Pradesh" },
  { code: "24", name: "Gujarat" },
  { code: "26", name: "Dadra and Nagar Haveli and Daman and Diu" },
  { code: "27", name: "Maharashtra" },
  { code: "29", name: "Karnataka" },
  { code: "30", name: "Goa" },
  { code: "31", name: "Lakshadweep" },
  { code: "32", name: "Kerala" },
  { code: "33", name: "Tamil Nadu" },
  { code: "34", name: "Puducherry" },
  { code: "35", name: "Andaman and Nicobar Islands" },
  { code: "36", name: "Telangana" },
  { code: "37", name: "Andhra Pradesh" },
  { code: "38", name: "Ladakh" },
];

/**
 * A GSTIN's SHAPE: 2 digits (the state), the PAN (5 letters, 4 digits, 1
 * letter), the entity number, "Z", a check character -- 27AAPFU0939F1ZV.
 * Shape only: the check digit is the server's (`is_valid_gstin`), and its
 * refusal comes back on the field. Kept here because a product may not import
 * the Admin panel's `shell/admin/gstin` (the eslint boundary).
 */
export function looksLikeGstin(value: string): boolean {
  return /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]$/.test(value);
}

/** Capitals, no spaces: what a pasted GSTIN becomes before it is checked. */
export function cleanGstin(value: string): string {
  return value.replace(/\s+/g, "").toUpperCase();
}

/** 'Karnataka' -> '29'; '' when the name is not on the list (case ignored). */
export function gstStateCode(name: string): string {
  const wanted = name.trim().toLowerCase();
  return GST_STATES.find((state) => state.name.toLowerCase() === wanted)?.code ?? "";
}
