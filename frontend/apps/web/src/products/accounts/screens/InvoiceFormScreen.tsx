/**
 * NEW INVOICE -- ONE FORM, THE QUOTATION'S FORMAT (the owner, 2026-11-30:
 * "quote -> sales order -> invoice: the same structure and names throughout").
 * Invoice details, From (Our Details) | To (Company), Items with
 * Base / Margin % / Tax %, Bank Details | Terms & Conditions -- as on New Quote.
 *
 *   sales/invoices/new?order=<orderId>   FROM A SALES ORDER: everything filled
 *       in from the order and locked -- wrong details mean void the order and
 *       redo it. Only the invoice's own choices stay open (date, place of
 *       supply, bank, terms text) and anything missing (our GSTIN).
 *   sales/invoices/new                   STANDALONE: the same form, enterable.
 *       The customer is picked THE ENQUIRY PAGE'S WAY (the owner, 2026-12-01):
 *       Company and Contact are search-and-pick fields (`CustomerPicker`,
 *       `SearchPicker`); a name nobody has is offered as "+ Add new company /
 *       contact", which opens that dialog with the name filled in. The picked
 *       customer's details show READ ONLY, as on the enquiry page. A sales
 *       order is invoiced from the Sales Orders page only.
 *
 * No payment terms and no due date (the owner, 2026-12-01).
 *
 * NOTHING IS SAVED until "View & Confirm" shows the invoice as it will print
 * (the server's preview) and you confirm. Then it is saved numbered
 * (IN/DLM/2627/0001) and final; there is no draft.
 */

import { dmsAccess } from "../../../shared/appContext";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { UNITS } from "../../dms/items/itemWords";
import { NewItemDialog } from "../../dms/items/NewItemDialog";
import type {
  Customer,
  InvoiceChoices,
  InvoiceLineInput,
  InvoicePreview,
} from "../../dms/sales/api/types";
import { useCreateInvoice, useInvoicePreview } from "../hooks/useInvoices";
import { useBanks, useCustomers, useProductPresets } from "../../dms/sales/hooks/useEnquiries";
import { useContactPicker } from "../../dms/sales/hooks/useContacts";
import type { ContactChoice } from "../../dms/sales/api/contacts";
import { CustomerPicker } from "../../dms/sales/components/CustomerPicker";
import { SearchPicker } from "../../../shared/components/SearchPicker";
import { StockShortNote } from "../components/StockShortNote";
import { CustomerFormDialog } from "../../dms/sales/components/CustomerFormDialog";
import { apiErrorMessage } from "../../../shared/api/errorMessage";
import { GST_STATES, cleanGstin, looksLikeGstin } from "../../dms/shared/gstStates";
import { safeBack } from "../../dms/sales/quoteFormPath";
import { InvoicePaper } from "../components/InvoiceDocument";
import { ItemSearch } from "../../dms/sales/components/SearchSelect";
import { rupees } from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/components/QuoteForm.module.css";
import paper from "../../dms/sales/components/SalesOrderDocument.module.css";

interface Line extends InvoiceLineInput {
  key: string;
}

function newLine(): Line {
  return {
    key: `line-${String(Date.now())}-${String(Math.random()).slice(2, 6)}`,
    product_id: null,
    description: "",
    hsn: "",
    unit: "nos",
    quantity: 1,
    base_price: 0,
    margin: 0,
    gst_rate: 18,
  };
}

function today(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

const LOCKED = { background: "var(--color-surface-alt, #f1f5f9)", cursor: "not-allowed" } as const;

export function InvoiceFormScreen({
  invoicesPath: customInvoicesPath,
}: {
  invoicesPath?: string;
} = {}) {
  const { membership } = useShellContext();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const invoicesPath = customInvoicesPath ?? `/${membership.org_slug}/accounts/sales/invoices`;
  const rawBack = search.get("back");
  const back = customInvoicesPath
    ? rawBack && rawBack.startsWith(`/${membership.org_slug}/`) && !rawBack.startsWith("//")
      ? rawBack
      : invoicesPath
    : rawBack
      ? safeBack(rawBack, membership.org_slug)
      : invoicesPath;
  const orderId = search.get("order") ?? undefined;
  const fromOrder = Boolean(orderId);

  // To (Company) and Items -- chosen only on a standalone invoice.
  const access = dmsAccess(membership);
  const canAddCompany = access.can("dms.customer.create");
  const canAddItem = access.can("dms.item.create");
  // "+ Add new item" on a line: New Item opens for that line, with the name typed.
  const [addingItem, setAddingItem] = useState<{ lineKey: string; name: string } | null>(null);
  // The picked company, and what is typed in its search (the enquiry's way).
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [typed, setTyped] = useState("");
  const [contactId, setContactId] = useState("");
  const [contactTyped, setContactTyped] = useState("");
  // "+ Add new company / contact": that dialog opens with the name typed.
  const [addingCompany, setAddingCompany] = useState<{ name: string } | null>(null);
  // SHIP TO, FOR THIS INVOICE ONLY (the owner, 2026-12-01): the order's or the
  // company's shipping address to start with; "Same as billing address", or
  // typed. Null: not changed here.
  const [shipTo, setShipTo] = useState<string | null>(null);
  const [sameAsBilling, setSameAsBilling] = useState(false);
  const [buyerGstin, setBuyerGstin] = useState("");
  const [lines, setLines] = useState<Line[]>([newLine()]);
  // The invoice's own choices, open either way.
  const [invoiceDate, setInvoiceDate] = useState(today());
  const [tin, setTin] = useState("");
  const [poNumber, setPoNumber] = useState("");
  // PLACE OF SUPPLY IS THE COMPANY'S STATE (the owner, 2026-12-01): the server
  // works it out and it shows read only; picked here only when none is known
  // (a company saved with no state, or a contact alone).
  const [placeOfSupply, setPlaceOfSupply] = useState("");
  const [bankId, setBankId] = useState<string | null | undefined>(undefined);
  const [terms, setTerms] = useState<string | undefined>(undefined);
  // Missing on the territory: asked here, saved there.
  const [sellerGstin, setSellerGstin] = useState("");
  const [reviewing, setReviewing] = useState(false);
  const [error, setError] = useState("");

  const { data: customers } = useCustomers();
  const { data: allContacts } = useContactPicker();
  const { data: products } = useProductPresets();
  const create = useCreateInvoice();

  const companyId = customer?.id ?? "";
  const companyGstin = customer?.gstin ?? "";

  // The billing address last shown ("Same as billing address" copies it).
  const [shownBilling, setShownBilling] = useState("");

  const choices = useMemo<InvoiceChoices>(() => {
    const seller = cleanGstin(sellerGstin);
    const buyer = cleanGstin(buyerGstin);
    return {
      ...(fromOrder
        ? { order_id: orderId }
        : {
            company_id: companyId || null,
            contact_id: contactId || null,
            // A line half typed is left out of the working-out; View & Confirm
            // refuses until every line is complete.
            lines: lines
              .filter((line) => (line.product_id || line.description.trim()) && line.quantity >= 1)
              .map((line) => ({
              product_id: line.product_id,
              description: line.description,
              hsn: line.hsn,
              unit: line.unit,
              quantity: line.quantity,
              base_price: line.base_price,
              margin: line.margin,
              gst_rate: line.gst_rate,
            })),
          }),
      invoice_date: invoiceDate,
      ...(sameAsBilling
        ? { shipping_address: shownBilling }
        : shipTo !== null
          ? { shipping_address: shipTo }
          : {}),
      tin: tin.trim(),
      po_number: poNumber.trim(),
      ...(placeOfSupply ? { place_of_supply: placeOfSupply } : {}),
      ...(bankId !== undefined ? { bank_account_id: bankId } : {}),
      ...(terms !== undefined ? { terms } : {}),
      // Only once it has a GSTIN's shape: half-typed, every preview would fail.
      ...(looksLikeGstin(seller) ? { seller_gstin: seller } : {}),
      ...(!fromOrder && !companyGstin && looksLikeGstin(buyer) ? { buyer_gstin: buyer } : {}),
    };
  }, [
    fromOrder, orderId, companyId, contactId, sameAsBilling, shipTo, shownBilling, lines,
    invoiceDate, tin, poNumber,
    placeOfSupply, bankId, terms, sellerGstin, buyerGstin, companyGstin,
  ]);

  // Worked out from the start, so our details show before the customer is chosen.
  const ready = true;
  const preview = useInvoicePreview(choices, ready);
  const shown: InvoicePreview | undefined = preview.data;
  // R4: the accounts of the territory the invoice is filed at.
  const { data: banks } = useBanks(shown?.territory_id);
  const keptBank =
    shown?.bank && shown.bank_account_id && !banks?.some((b) => b.id === shown.bank_account_id)
      ? { id: shown.bank_account_id, ...shown.bank }
      : null;
  useEffect(() => {
    if (shown && shown.billing_address !== shownBilling) setShownBilling(shown.billing_address);
  }, [shown, shownBilling]);
  const missing = shown?.missing ?? [];
  const sellerMissing = missing.includes("seller_gstin") || sellerGstin !== "";

  // The customer's name and the items are the form's to check (View & Confirm
  // says what is wrong); the rest stop the button.
  const blockers = missing.filter(
    (gap) =>
      gap !== "buyer_name" &&
      gap !== "lines" &&
      !(gap === "seller_gstin" && looksLikeGstin(cleanGstin(sellerGstin))),
  );
  const canReview = shown !== undefined && !preview.isError && blockers.length === 0;

  const setLine = (key: string, patch: Partial<Line>) =>
    setLines((current) => current.map((line) => (line.key === key ? { ...line, ...patch } : line)));

  // THE CUSTOMER, THE ENQUIRY PAGE'S WAY (the owner, 2026-12-01): the same
  // company and contact search-and-pick, the same "+ Add new" dialogs.
  const hasCustomer = Boolean(companyId || contactId);

  /** Choose the contact (or none): its id and the name shown in its field. */
  const chooseContact = (id: string, name: string) => {
    setContactId(id);
    setContactTyped(name);
  };
  /** Pick a company; a contact not attached to it is cleared (or kept, when given). */
  const pick = (picked: Customer, keep?: { id: string; name: string }) => {
    if (keep) chooseContact(keep.id, keep.name);
    else if (picked.id !== customer?.id) chooseContact("", "");
    setCustomer(picked);
    setTyped(picked.name);
    setBuyerGstin("");
    setShipTo(null);
    setSameAsBilling(false);
    setPlaceOfSupply("");
  };
  /** Typing searches; an exact name picks that company, anything else un-picks. */
  const handleType = (value: string) => {
    setTyped(value);
    const match = customers?.find((c) => c.name.trim().toLowerCase() === value.trim().toLowerCase());
    if (match?.id !== customer?.id) chooseContact("", "");
    setCustomer(match ?? null);
    setPlaceOfSupply("");
  };
  // THE CONTACT'S CHOICES: the picked company's contacts, else everybody's.
  const contactChoices: ContactChoice[] = customer
    ? customer.contacts.map((c) => ({ ...c, customer: { id: customer.id, name: customer.name } }))
    : (allContacts ?? []);
  /** Typing searches; one contact of exactly that name picks it, anything else un-picks. */
  const handleContactType = (value: string) => {
    const named = contactChoices.filter((c) => c.name.trim().toLowerCase() === value.trim().toLowerCase());
    const only = named.length === 1 ? named[0] : undefined;
    setContactTyped(value);
    setContactId(only?.id ?? "");
  };
  /** A contact attached to a company brings that company; otherwise the company stays. */
  const pickContact = (picked: ContactChoice) => {
    const itsCompany = customers?.find((c) => c.id === picked.customer?.id);
    if (itsCompany && itsCompany.id !== customer?.id) pick(itsCompany, picked);
    else chooseContact(picked.id, picked.name);
  };
  const applyItem = (productId: string, key: string) => {
    const item = products?.find((p) => p.id === productId);
    if (item) fillLine(item, key);
  };
  /** A line takes an item's name, HSN, unit, price and tax -- picked, or just made. */
  const fillLine = (
    item: { id: string; name: string; hsn?: string | null; unit?: string | null; base_price: number | string; gst_rate: number | string },
    key: string,
  ) => {
    setLine(key, {
      product_id: item.id,
      description: item.name,
      hsn: item.hsn ?? "",
      unit: item.unit || "nos",
      base_price: Number(item.base_price) || 0,
      margin: 0,
      gst_rate: Number(item.gst_rate) || 0,
    });
  };

  const viewAndConfirm = (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    if (!fromOrder) {
      if (!hasCustomer) {
        setError("Choose the company or the contact this invoice is for.");
        return;
      }
      if (lines.some((l) => (!l.product_id && !l.description.trim()) || l.quantity < 1)) {
        setError("Every line needs an item or a description, and a quantity of at least 1.");
        return;
      }
      const buyer = cleanGstin(buyerGstin);
      if (buyer && !companyGstin && !looksLikeGstin(buyer)) {
        setError("The customer's GSTIN is not valid. Leave it blank for an unregistered customer.");
        return;
      }
    }
    if (sellerGstin && !looksLikeGstin(cleanGstin(sellerGstin))) {
      setError("Our GSTIN is not valid.");
      return;
    }
    setReviewing(true);
  };

  const confirm = () =>
    create.mutate(choices, {
      onSuccess: (invoice) => void navigate(`${invoicesPath}/${invoice.id}`),
      onError: (err) => {
        setReviewing(false);
        setError(apiErrorMessage(err, "The invoice was not created."));
      },
    });

  // The customer's details, once there is a customer (or an order) to show.
  const known = fromOrder || hasCustomer ? shown : undefined;

  const lockedText = (value: string | undefined, id: string) => (
    <input id={id} className={styles.input} value={value ?? ""} readOnly style={LOCKED} />
  );

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <button type="button" className={page.back} onClick={() => void navigate(back)} aria-label="Back">
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>New Invoice</h1>
            <p className={page.subtitle}>
              {fromOrder
                ? `From sales order ${shown?.order_no ?? "…"} · ${shown?.buyer_name ?? ""}`
                : (hasCustomer && shown?.buyer_name) || "Choose who the invoice is for"}
            </p>
          </div>
        </div>
      </header>

      <form id="invoice-form" onSubmit={viewAndConfirm} className={`${page.body} ${styles.form}`} noValidate>
        {(error || preview.isError || missing.includes("territory_code")) && (
          <div className={styles.errorSummary} role="alert">
            {error && <p>{error}</p>}
            {preview.isError && <p>{apiErrorMessage(preview.error, "The invoice could not be worked out.")}</p>}
            {missing.includes("territory_code") && (
              <p>
                {shown?.seller_name}&apos;s code must be exactly 3 letters or digits to invoice
                (IN/DLM/2627/0001). Change it in DMS settings → Territory Management.
              </p>
            )}
          </div>
        )}
        {fromOrder && (
          <p className={page.notice}>
            Filled in from the sales order. If anything here is wrong, void the sales order and
            redo it — only the invoice&apos;s own details below can change.
          </p>
        )}

        <section className={page.card} aria-labelledby="invoice-details-title">
          <h2 id="invoice-details-title" className={page.cardTitle}>
            Invoice details
          </h2>
          <div className={styles.grid2}>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="invoice-number">
                Invoice Number
              </label>
              <input id="invoice-number" className={styles.input} value="Given when created" readOnly disabled />
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="invoice-reference">
                Reference
              </label>
              <input
                id="invoice-reference"
                className={styles.input}
                value={fromOrder ? (shown?.order_no ?? "") : "Standalone"}
                readOnly
                disabled
              />
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="invoice-date">
                Invoice Date
              </label>
              <input
                id="invoice-date"
                type="date"
                className={styles.input}
                value={invoiceDate}
                onChange={(e) => setInvoiceDate(e.target.value || today())}
              />
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="invoice-po">
                PO Number
              </label>
              <input
                id="invoice-po"
                className={styles.input}
                maxLength={50}
                value={poNumber}
                placeholder="Optional"
                onChange={(e) => setPoNumber(e.target.value)}
              />
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="invoice-tin">
                TIN
              </label>
              <input
                id="invoice-tin"
                className={styles.input}
                maxLength={20}
                value={tin}
                placeholder="Optional"
                onChange={(e) => setTin(e.target.value.toUpperCase())}
              />
            </div>
          </div>
        </section>

        <div className={page.cards}>
          <div className={page.card}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <h3 className={page.cardTitle}>From (Our Details)</h3>
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="from-name">Company Name</label>
              {lockedText(shown?.seller_name, "from-name")}
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-3)" }}>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="from-phone">Phone Number</label>
                {lockedText(shown?.seller_phone, "from-phone")}
              </div>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="from-email">Email Address</label>
                {lockedText(shown?.seller_email, "from-email")}
              </div>
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="from-state">State</label>
              {lockedText(shown?.seller_state, "from-state")}
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="from-address">Address</label>
              <textarea
                id="from-address"
                className={styles.textarea}
                value={shown?.seller_address ?? ""}
                readOnly
                style={{ ...LOCKED, minHeight: "50px" }}
              />
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-3)" }}>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="from-gstin">
                  Our GSTIN {sellerMissing && <span style={{ color: "red" }}>*</span>}
                </label>
                {sellerMissing ? (
                  <input
                    id="from-gstin"
                    className={styles.input}
                    maxLength={15}
                    value={sellerGstin}
                    placeholder="Missing — saved on the territory"
                    onChange={(e) => setSellerGstin(e.target.value.toUpperCase())}
                  />
                ) : (
                  lockedText(shown?.seller_gstin, "from-gstin")
                )}
              </div>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="from-pan">Our PAN</label>
                {lockedText(shown?.seller_pan, "from-pan")}
              </div>
            </div>
          </div>

          <div className={page.card}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <h3 className={page.cardTitle}>To (Company)</h3>
              <span style={{ fontSize: "0.72rem", color: "var(--color-text-3, #64748b)" }}>
                {fromOrder ? "From the sales order" : "Search a company, or add a new one"}
              </span>
            </div>
            {fromOrder ? (
              <div className={styles.field}>
                <label className={styles.label} htmlFor="to-name">Company Name</label>
                {lockedText(shown?.buyer_name, "to-name")}
              </div>
            ) : (
              <>
                <div className={styles.field}>
                  <label className={styles.label} htmlFor="to-name">Company</label>
                  <CustomerPicker
                    inputId="to-name"
                    customers={customers}
                    value={typed}
                    selectedId={customer?.id ?? null}
                    onType={handleType}
                    onPick={(picked) => pick(picked)}
                    onAddNew={canAddCompany ? (name) => setAddingCompany({ name }) : undefined}
                  />
                </div>
                <div className={styles.field}>
                  <label className={styles.label} htmlFor="to-contact">Contact</label>
                  <SearchPicker
                    items={contactChoices}
                    value={contactTyped}
                    selectedId={contactId || null}
                    onType={handleContactType}
                    onPick={pickContact}
                    meta={(c) =>
                      [c.phone, c.email, customer ? "" : c.customer?.name].filter(Boolean).join(" · ")
                    }
                    searchText={(c) => [c.phone, c.email, c.customer?.name].filter(Boolean).join(" ")}
                    noun={{ one: "contact", many: "contacts" }}
                    inputId="to-contact"
                    emptyHint={
                      customer
                        ? customer.contacts.length === 0
                          ? "No contacts attached to this company yet."
                          : "None picked: the company's first contact is shown."
                        : undefined
                    }
                  />
                </div>
              </>
            )}

            {/* THE CUSTOMER'S DETAILS, IN FIELDS LIKE "FROM" BESIDE IT, READ ONLY
                (the owner, 2026-12-01): from the company and contact (or the
                order), never typed here. Asked only where they do not say: the
                state (it decides the tax) and a company's missing GSTIN. */}
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-3)" }}>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="to-person">Contact Person</label>
                {lockedText(known?.contact_person, "to-person")}
              </div>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="to-phone">Phone Number</label>
                {lockedText(known?.phone, "to-phone")}
              </div>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-3)" }}>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="to-email">Email Address</label>
                {lockedText(known?.email, "to-email")}
              </div>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="to-place">
                  State / Place of Supply <span style={{ color: "red" }}>*</span>
                </label>
                {known && (placeOfSupply !== "" || !known.place_of_supply) ? (
                  <select
                    id="to-place"
                    className={styles.select}
                    value={placeOfSupply}
                    onChange={(e) => setPlaceOfSupply(e.target.value)}
                  >
                    <option value="">No state saved: choose one…</option>
                    {GST_STATES.map((state) => (
                      <option key={state.code} value={state.name}>
                        {state.name}
                      </option>
                    ))}
                  </select>
                ) : (
                  lockedText(
                    known?.place_of_supply
                      ? `${known.place_of_supply} (${known.place_of_supply_code})`
                      : "",
                    "to-place",
                  )
                )}
              </div>
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="to-billing">Billing Address</label>
              <textarea
                id="to-billing"
                className={styles.textarea}
                value={known?.billing_address ?? ""}
                readOnly
                style={{ ...LOCKED, minHeight: "50px" }}
              />
            </div>
            <div className={styles.field}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <label className={styles.label} htmlFor="to-shipping">Shipping Address</label>
                <label style={{ display: "flex", gap: "6px", alignItems: "center", fontSize: "0.8rem" }}>
                  <input
                    type="checkbox"
                    checked={sameAsBilling}
                    disabled={!known}
                    onChange={(e) => setSameAsBilling(e.target.checked)}
                  />
                  Same as billing address
                </label>
              </div>
              <textarea
                id="to-shipping"
                className={styles.textarea}
                value={
                  !known ? "" : sameAsBilling ? known.billing_address : (shipTo ?? known.shipping_address)
                }
                readOnly={!known || sameAsBilling}
                placeholder={known ? "Where the goods go, for this invoice" : ""}
                onChange={(e) => setShipTo(e.target.value)}
                style={!known || sameAsBilling ? { ...LOCKED, minHeight: "50px" } : { minHeight: "50px" }}
              />
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-3)" }}>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="to-gstin">
                Customer GSTIN
              </label>
              {!fromOrder && customer && !companyGstin ? (
                <input
                  id="to-gstin"
                  className={styles.input}
                  maxLength={15}
                  value={buyerGstin}
                  placeholder="Not saved on the company: enter it, or leave blank"
                  onChange={(e) => setBuyerGstin(e.target.value.toUpperCase())}
                />
              ) : (
                lockedText(known?.buyer_gstin, "to-gstin")
              )}
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="to-pan">Customer PAN</label>
              {lockedText(known?.buyer_pan, "to-pan")}
            </div>
            </div>
          </div>
        </div>

        <div className={page.card}>
          <div className={page.cardHeader}>
            <h3 className={page.cardTitle}>Items</h3>
            {!fromOrder && (
              <button type="button" className={page.btnSecondary} onClick={() => setLines((c) => [...c, newLine()])}>
                + Add Item
              </button>
            )}
          </div>
          <div className={styles.tableWrapper}>
            <table className={styles.itemsTable}>
              <thead>
                <tr>
                  <th>Item / Description</th>
                  <th style={{ width: "80px" }}>Qty</th>
                  <th style={{ width: "90px" }}>Unit</th>
                  <th style={{ width: "120px" }}>Base (₹)</th>
                  <th style={{ width: "80px" }}>Margin %</th>
                  <th style={{ width: "80px" }}>Tax %</th>
                  <th style={{ width: "120px", textAlign: "right" }}>Total</th>
                  {!fromOrder && <th style={{ width: "40px" }}></th>}
                </tr>
              </thead>
              <tbody>
                {fromOrder
                  ? (shown?.items ?? []).map((item) => (
                      <tr key={item.id}>
                        <td>
                          {item.description}
                          {item.hsn && <div style={{ fontSize: "0.75rem", color: "#64748b" }}>HSN {item.hsn}</div>}
                        </td>
                        <td>{item.quantity}</td>
                        <td>{item.unit}</td>
                        <td>{rupees(item.base_price)}</td>
                        <td>{Number(item.margin)}</td>
                        <td>{Number(item.gst_rate)}</td>
                        <td style={{ textAlign: "right", fontWeight: 600 }}>{rupees(item.total_amount)}</td>
                      </tr>
                    ))
                  : lines.map((line, index) => (
                      <tr key={line.key}>
                        <td>
                          <div style={{ display: "flex", gap: "8px", flexDirection: "column" }}>
                            <ItemSearch
                              aria-label={`Item of line ${String(index + 1)}`}
                              items={products}
                              selectedId={line.product_id}
                              onPick={(id) => applyItem(id, line.key)}
                              onAddNew={
                                canAddItem
                                  ? (name) => setAddingItem({ lineKey: line.key, name })
                                  : undefined
                              }
                            />
                            <input
                              className={styles.input}
                              aria-label={`Description of line ${String(index + 1)}`}
                              value={line.description}
                              placeholder="Custom description..."
                              onChange={(e) => setLine(line.key, { description: e.target.value })}
                            />
                          </div>
                        </td>
                        <td>
                          <input
                            type="number"
                            min="1"
                            className={styles.input}
                            aria-label={`Quantity of line ${String(index + 1)}`}
                            value={line.quantity === 0 ? "" : line.quantity}
                            onChange={(e) => setLine(line.key, { quantity: parseInt(e.target.value) || 0 })}
                          />
                        </td>
                        <td>
                          <select
                            className={styles.select}
                            aria-label={`Unit of line ${String(index + 1)}`}
                            value={line.unit || ""}
                            onChange={(e) => setLine(line.key, { unit: e.target.value })}
                          >
                            {!line.unit && <option value="">—</option>}
                            {UNITS.map((unit) => (
                              <option key={unit} value={unit}>
                                {unit}
                              </option>
                            ))}
                          </select>
                        </td>
                        <td>
                          <input
                            type="number"
                            min="0"
                            className={styles.input}
                            aria-label={`Base price of line ${String(index + 1)}`}
                            value={line.base_price === 0 ? "" : line.base_price}
                            placeholder="0"
                            onChange={(e) => setLine(line.key, { base_price: parseFloat(e.target.value) || 0 })}
                          />
                        </td>
                        <td>
                          <input
                            type="number"
                            min="0"
                            className={styles.input}
                            aria-label={`Margin of line ${String(index + 1)}`}
                            value={line.margin === 0 ? "" : line.margin}
                            placeholder="0"
                            onChange={(e) => setLine(line.key, { margin: parseFloat(e.target.value) || 0 })}
                          />
                        </td>
                        <td>
                          <input
                            type="number"
                            min="0"
                            max="100"
                            className={styles.input}
                            aria-label={`Tax of line ${String(index + 1)}`}
                            value={line.gst_rate === 0 ? "" : line.gst_rate}
                            placeholder="0"
                            onChange={(e) => setLine(line.key, { gst_rate: parseFloat(e.target.value) || 0 })}
                          />
                        </td>
                        <td style={{ textAlign: "right", fontWeight: 600 }}>
                          {(line.quantity * line.base_price * (1 + line.margin / 100) * (1 + line.gst_rate / 100)).toLocaleString("en-IN", { maximumFractionDigits: 2 })}
                        </td>
                        <td>
                          <button
                            type="button"
                            className={styles.btnIconDanger}
                            aria-label={`Remove line ${String(index + 1)}`}
                            disabled={lines.length === 1}
                            onClick={() => setLines((c) => c.filter((l) => l.key !== line.key))}
                          >
                            ×
                          </button>
                        </td>
                      </tr>
                    ))}
              </tbody>
            </table>
          </div>

          <div className={styles.totals}>
            <div className={styles.totalRow}>
              <span>Subtotal (taxable)</span>
              <span>{rupees(shown?.subtotal)}</span>
            </div>
            {shown?.tax_mode === "INTER" ? (
              <div className={styles.totalRow}>
                <span>IGST</span>
                <span>{rupees(shown.igst)}</span>
              </div>
            ) : (
              <>
                <div className={styles.totalRow}>
                  <span>CGST</span>
                  <span>{rupees(shown?.cgst)}</span>
                </div>
                <div className={styles.totalRow}>
                  <span>SGST</span>
                  <span>{rupees(shown?.sgst)}</span>
                </div>
              </>
            )}
            {shown && Number(shown.round_off) !== 0 && (
              <div className={styles.totalRow}>
                <span>Round off</span>
                <span>{rupees(shown.round_off)}</span>
              </div>
            )}
            <div className={`${styles.totalRow} ${styles.grandTotal}`}>
              <span>Grand total</span>
              <span>{rupees(shown?.total)}</span>
            </div>
          </div>
        </div>

        <StockShortNote
          kind="invoice"
          lines={(shown?.items ?? []).map((item) => ({
            product_id: item.product_id,
            quantity: item.quantity,
            name: item.description.split("\n")[0] ?? "",
          }))}
        />

        <div className={page.cards}>
          <div className={page.card}>
            <h3 className={page.cardTitle}>Bank Details</h3>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="invoice-bank">Select Bank Account</label>
              <select
                id="invoice-bank"
                className={styles.select}
                value={(bankId !== undefined ? bankId : shown?.bank_account_id) ?? ""}
                onChange={(e) => setBankId(e.target.value || null)}
              >
                <option value="">None</option>
                {keptBank && (
                  <option value={keptBank.id}>
                    {keptBank.bank_name} - {keptBank.account_no}
                  </option>
                )}
                {(banks ?? [])
                  .filter((b) => b.is_active !== false)
                  .map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.bank_name} - {b.account_no} {b.is_default ? "(Default)" : ""}
                    </option>
                  ))}
              </select>
            </div>
          </div>
          <div className={page.card}>
            <h3 className={page.cardTitle}>Terms & Conditions</h3>
            <textarea
              aria-label="Terms & Conditions"
              className={styles.textarea}
              rows={4}
              value={terms ?? shown?.terms ?? ""}
              onChange={(e) => setTerms(e.target.value)}
            />
          </div>
        </div>
      </form>

      <footer className={page.footer}>
        <div className={styles.footerActions}>
          <button type="button" className={page.btnSecondary} onClick={() => void navigate(back)}>
            Cancel
          </button>
          <button type="submit" form="invoice-form" className={page.btnPrimary} disabled={!canReview}>
            View &amp; Confirm
          </button>
        </div>
      </footer>

      {addingItem && (
        <NewItemDialog
          initialName={addingItem.name}
          onClose={() => setAddingItem(null)}
          onSaved={(saved) => {
            // The new item is the line's, and is in Items for next time.
            fillLine(saved, addingItem.lineKey);
            setAddingItem(null);
          }}
        />
      )}
      {addingCompany && (
        <CustomerFormDialog
          initialName={addingCompany.name}
          onClose={() => setAddingCompany(null)}
          onSaved={(saved) => {
            setAddingCompany(null);
            // The new company is the invoice's.
            pick(saved);
          }}
        />
      )}
      {reviewing && shown && (
        <ConfirmInvoice
          invoice={shown}
          pending={create.isPending}
          onConfirm={confirm}
          onBack={() => setReviewing(false)}
        />
      )}
    </div>
  );
}

/**
 * VIEW & CONFIRM: the invoice exactly as it will be saved and printed. Confirm
 * saves it numbered; Back to edit returns to the form. Nothing is saved before.
 */
function ConfirmInvoice({
  invoice,
  pending,
  onConfirm,
  onBack,
}: {
  invoice: InvoicePreview;
  pending: boolean;
  onConfirm: () => void;
  onBack: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);
  return (
    <dialog ref={ref} className={paper.dialog} onClose={onBack} aria-label="Confirm invoice">
      <div className={paper.toolbar}>
        <button type="button" className={paper.primary} onClick={onConfirm} disabled={pending}>
          {pending ? "Creating…" : "Confirm & Create invoice"}
        </button>
        <button type="button" className={paper.button} onClick={onBack} disabled={pending}>
          Back to edit
        </button>
      </div>
      <InvoicePaper invoice={invoice} />
    </dialog>
  );
}
