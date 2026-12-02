/**
 * THE "FROM" AND "TO" CARDS -- who sells and who buys, side by side, as a
 * quote lays them out; shared by the quote form and the sales order page (the
 * owner, 2026-12-02: "bring the format same as the quotation from and to").
 *
 *   From (Our Details)  company*, phone, email, state, address*, GSTIN, PAN
 *   To (Customer)       customer* (read only: picked, never typed), contact
 *                       person, phone, email, state / place of supply,
 *                       billing address*, GSTIN, PAN -- and whatever the page
 *                       adds under it (a sales order's shipping address).
 *
 * Field errors are keyed as the server's ("from_details.email",
 * "to_details.address") through `invalid` / `message`.
 */

import type { ReactNode } from "react";
import { formPageStyles as page } from "@xpredict/ui";

import type { AddressDetails } from "../api/types";
import styles from "./QuoteForm.module.css";

interface PartyCardsProps {
  from: AddressDetails;
  to: AddressDetails;
  onFrom: (patch: Partial<AddressDetails>) => void;
  onTo: (patch: Partial<AddressDetails>) => void;
  /** Why the customer's name cannot be typed here (its tooltip). */
  toNameTitle: string;
  /** More fields at the bottom of the "To" card. */
  toExtra?: ReactNode;
  invalid?: (key: string) => Record<string, unknown>;
  message?: (key: string) => ReactNode;
}

const NO_ERROR = () => ({});
const NO_MESSAGE = () => null;
const pair = { display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-3)" } as const;
const headRow = { display: "flex", justifyContent: "space-between", alignItems: "center" } as const;
const note = { fontSize: "0.72rem", color: "var(--color-text-3, #64748b)" } as const;
const star = <span style={{ color: "red" }}>*</span>;

export function PartyCards({
  from,
  to,
  onFrom,
  onTo,
  toNameTitle,
  toExtra,
  invalid = NO_ERROR,
  message = NO_MESSAGE,
}: PartyCardsProps) {
  const input = (
    side: "from" | "to",
    key: keyof AddressDetails,
    label: string,
    extra: { placeholder?: string; type?: string; upper?: boolean; required?: boolean } = {},
  ) => {
    const values = side === "from" ? from : to;
    const set = side === "from" ? onFrom : onTo;
    const field = `${side}_details.${key}`;
    const id = `party-${side}-${key}`;
    return (
      <div className={styles.field}>
        <label className={styles.label} htmlFor={id}>
          {label} {extra.required && star}
        </label>
        <input
          id={id}
          {...invalid(field)}
          type={extra.type ?? "text"}
          className={styles.input}
          value={values[key] ?? ""}
          placeholder={extra.placeholder}
          onChange={(e) => set({ [key]: extra.upper ? e.target.value.toUpperCase() : e.target.value })}
        />
        {message(field)}
      </div>
    );
  };

  const address = (side: "from" | "to", label: string) => {
    const values = side === "from" ? from : to;
    const set = side === "from" ? onFrom : onTo;
    const field = `${side}_details.address`;
    const id = `party-${side}-address`;
    return (
      <div className={styles.field}>
        <label className={styles.label} htmlFor={id}>
          {label} {star}
        </label>
        <textarea
          id={id}
          {...invalid(field)}
          required
          className={styles.textarea}
          value={values.address}
          onChange={(e) => set({ address: e.target.value })}
          style={{ minHeight: "50px" }}
        />
        {message(field)}
      </div>
    );
  };

  return (
    <div className={page.cards}>
      {/* From Details */}
      <div className={page.card}>
        <div style={headRow}>
          <h3 className={page.cardTitle}>From (Our Details)</h3>
          <span style={note}>From Dealership Profile</span>
        </div>
        {input("from", "company_name", "Company Name", { required: true })}
        <div style={pair}>
          {input("from", "phone", "Phone Number", { placeholder: "e.g. 9876543210" })}
          {input("from", "email", "Email Address", { type: "email", placeholder: "e.g. info@company.com" })}
        </div>
        {input("from", "state", "State", { placeholder: "e.g. Karnataka" })}
        {address("from", "Address")}
        <div style={pair}>
          {input("from", "gst", "GSTIN", { placeholder: "29AAAAA0000A1Z5" })}
          {input("from", "pan", "PAN", { placeholder: "AAAAA0000A" })}
        </div>
      </div>

      {/* To Details */}
      <div className={page.card}>
        <div style={headRow}>
          <h3 className={page.cardTitle}>To (Customer)</h3>
          <span style={note}>Name from the customer · other details editable</span>
        </div>
        <div className={styles.field}>
          <label className={styles.label} htmlFor="party-to-company_name">
            Customer {star}
          </label>
          <input
            id="party-to-company_name"
            {...invalid("to_details.company_name")}
            required
            readOnly
            className={styles.input}
            value={to.company_name}
            title={toNameTitle}
            style={{ background: "var(--color-surface-alt, #f1f5f9)", cursor: "not-allowed" }}
          />
          {message("to_details.company_name")}
        </div>
        <div style={pair}>
          {input("to", "contact_person", "Contact Person", { placeholder: "e.g. Ramesh" })}
          {input("to", "phone", "Phone Number", { placeholder: "e.g. 9876543210" })}
        </div>
        <div style={pair}>
          {input("to", "email", "Email Address", { type: "email", placeholder: "e.g. client@domain.com" })}
          {input("to", "state", "State / Place of Supply", { placeholder: "e.g. Karnataka" })}
        </div>
        {address("to", "Billing Address")}
        <div style={pair}>
          {input("to", "gst", "GSTIN", { upper: true, placeholder: "e.g. 29ABCDE1234F1Z5" })}
          {input("to", "pan", "PAN", { upper: true, placeholder: "e.g. ABCDE1234F" })}
        </div>
        {toExtra}
      </div>
    </div>
  );
}
