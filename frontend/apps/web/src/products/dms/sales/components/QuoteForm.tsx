/**
 * THE QUOTE FORM -- creating or editing a quotation, on its OWN PAGE (the
 * owner, 2026-11-26: a big form is a page, as New Role and New Territory;
 * `formPageStyles`). Was "QuoteBuilderDialog", a full-screen dialog with a grey
 * body. The page is `QuoteFormScreen` (`sales/quotations/new`,
 * `sales/quotations/<id>/edit`); this is the form inside it -- every field,
 * rule and save unchanged. `onClose` goes back where the person came from.
 */

import { useEffect, useRef, useState } from "react";
import { UNITS } from "../../items/itemWords";
import type {
  Customer,
  QuotationItem,
  QuoteType,
  AmcType,
  QuoteValidityDays,
} from "../api/types";
import {
  useBanks,
  useDealerProfile,
  useProductPresets,
  useCustomers,
  useEnquiries,
  useQuotesWithoutEnquiry,
  useSaveQuotation,
} from "../hooks/useEnquiries";
import { CustomerPicker } from "./CustomerPicker";
import { CustomerFormDialog } from "./CustomerFormDialog";
import { SearchPicker } from "./SearchPicker";
import { ItemFormDialog } from "../../items/ItemFormDialog";
import type { ProductPreset } from "../api/types";
import { useDialog } from "../../shared/hooks/useDialog";
import { useAccess } from "../../../../shell/access";
import { useShellContext } from "../../../../shell/context";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page } from "@xpredict/ui";
import styles from "./QuoteForm.module.css";
import { fieldLabel, serverFieldErrors, validateQuote, type FieldErrors } from "./quoteValidation";
import { apiErrorMessage } from "../../shared/api/errorMessage";
import { VALIDITY_OPTIONS, formatAddress } from "./salesWords";

interface QuoteFormProps {
  /** Cancel, the back arrow, and a successful save: back where the person came from. */
  onClose: () => void;
  /**
   * The enquiry the quote is made from (Create quote on the enquiry). Missing: a
   * DIRECT quote for a customer picked on the form (the owner, 2026-12-02).
   */
  enquiryId?: string;
  existingQuoteId?: string; // If provided, we are editing.
  /**
   * The quote types this screen may create; the first is preselected. EVERY
   * QUOTE IS FOR AN ENQUIRY (the owner, 2026-11-28), Standard or AMC alike, and
   * its reference is that enquiry's number. Editing keeps the saved type.
   */
  allowedTypes?: readonly QuoteType[];
}

const ALL_QUOTE_TYPES: readonly QuoteType[] = ["STANDARD", "AMC"];

// The picker's words (the owner, 2026-11-27: "Standard Quote", not "Quotation").
const QUOTE_TYPE_LABELS: Record<QuoteType, string> = {
  STANDARD: "Standard Quote",
  AMC: "AMC Quote",
};

const EMPTY_ITEM: QuotationItem = {
  id: "",
  product_id: null,
  item_name: "",
  description: "",
  hsn: "",
  unit: "nos",
  base_price: 0,
  margin: 0,
  gst_rate: 18,
  quantity: 1,
};

export function QuoteForm({
  onClose,
  enquiryId,
  existingQuoteId,
  allowedTypes = ALL_QUOTE_TYPES,
}: QuoteFormProps) {
  // Always open: it is a page now. Kept as a name so the effects below read as before.
  const open = true;
  const { data: enquiries } = useEnquiries();
  const { data: banks, isLoading: banksLoading } = useBanks();
  const { data: products } = useProductPresets();
  const { data: dealerProfile, isLoading: profileLoading } = useDealerProfile();
  const saveQuote = useSaveQuotation();
  const { DialogComponent } = useDialog();
  const { membership } = useShellContext();

  // NO ENQUIRY PICKER (the owner, 2026-12-02): a quote OF an enquiry is made
  // from the enquiry (Create quote there), which hands its id to this page; New
  // Quote on Quotations is a DIRECT quote, for a customer picked below.
  const selectedEnquiryId = enquiryId || "";
  const currentEnquiry = enquiries?.find((e) => e.id === selectedEnquiryId);
  // A QUOTE WITH NO ENQUIRY (2026-12-02) is found in its own list.
  const { data: looseQuotes } = useQuotesWithoutEnquiry();
  const existingQuote =
    currentEnquiry?.quotes.find((q) => q.id === existingQuoteId) ??
    (selectedEnquiryId ? undefined : looseQuotes?.find((q) => q.id === existingQuoteId));
  /** No enquiry: the customer, its contact person and the reference are picked here. */
  const withoutEnquiry = !selectedEnquiryId;

  // ---- The customer of a quote with no enquiry ----
  const { data: customers, isFetching: customersRefreshing } = useCustomers();
  const canAddCustomer = useAccess().can("dms.customer.create");
  const canAddItem = useAccess().can("dms.item.create");
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [customerTyped, setCustomerTyped] = useState("");
  const [contactId, setContactId] = useState("");
  const [contactTyped, setContactTyped] = useState("");
  const [referenceNo, setReferenceNo] = useState("");
  // "+ Add new customer" opens New Customer as a DIALOG with the typed name;
  // the customer it makes is picked once the list has it.
  const [newCustomerName, setNewCustomerName] = useState<string | null>(null);
  const [madeCustomerId, setMadeCustomerId] = useState<string | null>(null);
  // SENDING is its own permission (`permissions/0029`): a new quote or a draft
  // saved as sent needs it; a quote already sent stays sent and needs only update.
  const canSend = useAccess().can("dms.quotation.send");
  const canFinalize = canSend || (Boolean(existingQuote) && existingQuote?.status !== "DRAFT");

  // ---- Form State ----
  // A string, not the array: callers may pass a fresh array literal each render,
  // and the form-reset effect below must not re-run (and wipe input) because of it.
  const defaultType: QuoteType = allowedTypes[0] ?? "STANDARD";
  const [quoteType, setQuoteType] = useState<QuoteType>(defaultType);
  /** Standard or AMC: the AMC fields below are on only for an AMC (2026-11-28). */
  const changeQuoteType = (next: QuoteType) => setQuoteType(next);

  // Agent / channel-partner commission is for standard quotes only --- never an
  // AMC. The backend enforces the same rule on save.
  const commissionApplies = quoteType === "STANDARD";
  // An old quote being edited keeps its type even if this screen would not offer it.
  const typeOptions: readonly QuoteType[] =
    existingQuote && !allowedTypes.includes(existingQuote.type)
      ? [existingQuote.type, ...allowedTypes]
      : allowedTypes;
  const [amcType, setAmcType] = useState<AmcType>("COMPREHENSIVE");
  const [serviceInterval, setServiceInterval] = useState("3 Months");
  
  const [title, setTitle] = useState("");
  const [quoteNo, setQuoteNo] = useState("");
  
  // From Details
  const [fromName, setFromName] = useState("");
  const [fromAddress, setFromAddress] = useState("");
  const [fromPhone, setFromPhone] = useState("");
  const [fromEmail, setFromEmail] = useState("");
  const [fromGst, setFromGst] = useState("");
  const [fromPan, setFromPan] = useState("");
  const [fromState, setFromState] = useState("");
  
  // To Details
  const [toName, setToName] = useState("");
  const [toAddress, setToAddress] = useState("");
  const [toContactPerson, setToContactPerson] = useState("");
  const [toPhone, setToPhone] = useState("");
  const [toEmail, setToEmail] = useState("");
  const [toGst, setToGst] = useState("");
  const [toPan, setToPan] = useState("");
  const [toState, setToState] = useState("");
  
  const [items, setItems] = useState<QuotationItem[]>([]);
  const [bankId, setBankId] = useState("");
  const [terms, setTerms] = useState("");
  // VALIDITY (2026-11-30): counted from the day the quote is sent.
  const [validityDays, setValidityDays] = useState<QuoteValidityDays>(30);

  // Agent Commission State
  const [hasAgentCommission, setHasAgentCommission] = useState(false);
  const [agentName, setAgentName] = useState("");
  const [commissionType, setCommissionType] = useState<"PERCENTAGE" | "FIXED">("PERCENTAGE");
  const [commissionRate, setCommissionRate] = useState<number>(0);

  // The VALUE is never read -- `submitStatusRef` below is what the submit
  // handler reads, because a state update is not visible to the handler that
  // triggered it. Only the setter is kept, so the state still drives renders.
  const [, setSubmitStatus] = useState<"DRAFT" | "SENT">("SENT");
  const submitStatusRef = useRef<"DRAFT" | "SENT">("SENT");

  // ---- Initialise the form ONCE per opening -------------------------------
  // It used to re-run whenever the bank list, the profile or the enquiries
  // reloaded, overwriting what had been typed; and a second effect refilled
  // the company name the moment it was cleared. Now: wait until the data is
  // there, fill the form once, and leave it to the person after that.
  const initialisedRef = useRef(false);

  /**
   * Details for a NEW quote on this enquiry. Whatever was entered on its most
   * recent quote is reused -- the machine quote's details carry into the AMC
   * quote and the next revision -- so nobody types them twice. The customer
   * name always comes from the enquiry itself.
   */
  /**
   * Picking the customer of a quote with no enquiry fills its "To" block from
   * the customer (and the contact person, when one is picked): the same
   * details an enquiry's quote takes from its enquiry. All but the name stay
   * editable; the quote keeps its own copy.
   */
  const fillFromCustomer = (picked: Customer, contact?: Customer["contacts"][number]) => {
    const person = contact ?? picked.contacts[0];
    setTitle("Quotation for " + picked.name);
    setToName(picked.name);
    setToAddress(formatAddress(picked.billing_address));
    setToContactPerson(person?.name || "");
    setToPhone(person?.phone || picked.work_phone || picked.mobile || "");
    setToEmail(person?.email || picked.email || "");
    setToGst(picked.gstin || "");
    setToPan(picked.pan || "");
    setToState(picked.place_of_supply || picked.billing_address.state || "");
  };

  const pickCustomer = (picked: Customer) => {
    if (picked.id !== customer?.id) {
      setContactId("");
      setContactTyped("");
      fillFromCustomer(picked);
    }
    setCustomer(picked);
    setCustomerTyped(picked.name);
  };

  /** Typing searches; an exact name picks that customer, anything else un-picks. */
  const typeCustomer = (value: string) => {
    setCustomerTyped(value);
    const match = customers?.find((c) => c.name.trim().toLowerCase() === value.trim().toLowerCase());
    if (match) pickCustomer(match);
    else {
      setCustomer(null);
      setContactId("");
      setContactTyped("");
    }
  };

  const pickContact = (person: Customer["contacts"][number]) => {
    setContactId(person.id);
    setContactTyped(person.name);
    if (customer) fillFromCustomer(customer, person);
  };

  const typeContact = (value: string) => {
    setContactTyped(value);
    const named = (customer?.contacts ?? []).filter(
      (c) => c.name.trim().toLowerCase() === value.trim().toLowerCase(),
    );
    setContactId(named.length === 1 ? named[0]!.id : "");
  };

  // A customer just made in the New Customer dialog: pick it once the
  // refreshed list has it (the list first shown may be the cached one).
  useEffect(() => {
    if (!madeCustomerId || !customers) return;
    const made = customers.find((c) => c.id === madeCustomerId);
    if (!made && customersRefreshing) return;
    if (made) pickCustomer(made);
    setMadeCustomerId(null);
    // Once per made customer: `pickCustomer` changes on every render.
  }, [madeCustomerId, customers, customersRefreshing]);

  // Editing a quote with no enquiry: its customer and contact person, once loaded.
  const pickedSavedRef = useRef(false);
  useEffect(() => {
    if (pickedSavedRef.current || !existingQuote || existingQuote.enquiry_id || !customers) return;
    const saved = customers.find((c) => c.id === existingQuote.customer_id);
    if (saved) {
      setCustomer(saved);
      setCustomerTyped(saved.name);
      const person = saved.contacts.find((c) => c.id === existingQuote.contact_id);
      setContactId(person?.id ?? "");
      setContactTyped(person?.name ?? "");
    } else {
      setCustomerTyped(existingQuote.customer_name);
    }
    setReferenceNo(existingQuote.reference_no ?? "");
    pickedSavedRef.current = true;
  }, [existingQuote, customers]);

  const fillNewQuoteDetails = (enquiry: typeof currentEnquiry) => {
    const latest = [...(enquiry?.quotes ?? [])].sort((a, b) => (a.date < b.date ? 1 : -1))[0];
    const from = latest?.from_details;
    const to = latest?.to_details;

    setTitle("Quotation for " + (enquiry?.customer_name || ""));
    setFromName(from?.company_name || dealerProfile?.company_name || membership?.unit_name || membership?.org_name || "");
    setFromAddress(from?.address || dealerProfile?.address || "");
    setFromPhone(from?.phone || dealerProfile?.phone || "");
    setFromEmail(from?.email || dealerProfile?.email || "");
    setFromGst(from?.gst || dealerProfile?.gstin || "");
    setFromPan(from?.pan || dealerProfile?.pan || "");
    setFromState(from?.state || dealerProfile?.state || "");

    setToName(enquiry?.customer_name || "");
    setToAddress(to?.address || formatAddress(enquiry?.customer?.billing_address));
    setToContactPerson(to?.contact_person || enquiry?.contact?.name || "");
    setToPhone(to?.phone || enquiry?.contact?.phone || "");
    // THE CUSTOMER'S TAX DETAILS (2026-12-01): its email, GSTIN, PAN and place of
    // supply start the quote's "To" block; the quote keeps its own copy.
    const customer = enquiry?.customer;
    setToEmail(to?.email || enquiry?.contact?.email || customer?.email || "");
    setToGst(to?.gst || customer?.gstin || "");
    setToPan(to?.pan || customer?.pan || "");
    setToState(to?.state || customer?.place_of_supply || customer?.billing_address.state || "");

    setHasAgentCommission(Boolean(enquiry?.agent_name));
    setAgentName(enquiry?.agent_name || "");
  };

  useEffect(() => {
    if (!open) {
      initialisedRef.current = false;
      return;
    }
    if (initialisedRef.current) return;

    if (existingQuoteId) {
      if (!existingQuote) return; // still loading
        setQuoteType(existingQuote.type);
      if (existingQuote.amc_type) setAmcType(existingQuote.amc_type);
      if (existingQuote.service_interval) setServiceInterval(existingQuote.service_interval);
      
      setTitle(existingQuote.title);
      setQuoteNo(existingQuote.quote_no);
      setFromName(existingQuote.from_details?.company_name || "");
      setFromAddress(existingQuote.from_details?.address || "");
      setFromPhone(existingQuote.from_details?.phone || "");
      setFromEmail(existingQuote.from_details?.email || "");
      setFromGst(existingQuote.from_details?.gst || "");
      setFromPan(existingQuote.from_details?.pan || "");
      setFromState(existingQuote.from_details?.state || "");

      setToName(existingQuote.to_details?.company_name || "");
      setToAddress(existingQuote.to_details?.address || "");
      setToContactPerson(existingQuote.to_details?.contact_person || "");
      setToPhone(existingQuote.to_details?.phone || "");
      setToEmail(existingQuote.to_details?.email || "");
      setToGst(existingQuote.to_details?.gst || "");
      setToPan(existingQuote.to_details?.pan || "");
      setToState(existingQuote.to_details?.state || "");

      setItems(existingQuote.items.map(i => ({ ...i })));
      setBankId(existingQuote.selected_bank_id);
      setTerms(existingQuote.terms);
      setValidityDays(existingQuote.validity_days ?? 30);
      setHasAgentCommission(Boolean(existingQuote.agent_name || (existingQuote.commission_amount && existingQuote.commission_amount > 0)));
      setAgentName(existingQuote.agent_name || "");
      setCommissionType(existingQuote.commission_type || "PERCENTAGE");
      // One input serves both types: a percentage, or the rupee amount itself.
      setCommissionRate(
        existingQuote.commission_type === "FIXED"
          ? Number(existingQuote.commission_amount) || 0
          : Number(existingQuote.commission_rate) || 0,
      );
      initialisedRef.current = true;
      return;
    }

    // A new quote: wait for the profile, the banks and the enquiry.
    if (profileLoading || banksLoading) return;
    if (selectedEnquiryId && !currentEnquiry) return;

    setQuoteType(defaultType);
    setQuoteNo(""); // assigned by the server when the quote is saved
    fillNewQuoteDetails(currentEnquiry);
    setItems([{ ...EMPTY_ITEM, id: window.crypto.randomUUID() }]);
    const defaultBank = banks?.find((b) => b.is_default) || banks?.[0];
    setBankId(defaultBank?.id || "");
    // Validity is its own field now and prints as "Valid Till" (2026-11-30).
    setTerms("1. 100% Advance Payment");
    setValidityDays(30);
    setCommissionType("PERCENTAGE");
    setCommissionRate(0);
    initialisedRef.current = true;
  }, [open, existingQuoteId, existingQuote, currentEnquiry, selectedEnquiryId, banks, banksLoading, dealerProfile, profileLoading, defaultType]);

  // ---- Calculations ----
  const taxableTotal = items.reduce((sum, item) => sum + item.quantity * item.base_price * (1 + item.margin / 100), 0);
  const taxTotal = items.reduce(
    (sum, item) => sum + item.quantity * item.base_price * (1 + item.margin / 100) * (item.gst_rate / 100),
    0,
  );
  const grandTotal = taxableTotal + taxTotal;
  const commissionAmount = commissionType === "PERCENTAGE"
    ? Math.round((taxableTotal * (commissionRate || 0)) / 100)
    : (commissionRate || 0);
  const activeCommission = commissionApplies && hasAgentCommission ? commissionAmount : 0;
  
  // What we get Before Tax (Base Revenue minus Agent Cut)
  const ourNetBeforeTax = Math.max(0, taxableTotal - activeCommission);
  
  // Total Cash Customer Pays minus Agent Payout (Cash in Bank before GST remittance)
  const ourCashInflowAfterCommission = Math.max(0, grandTotal - activeCommission);

  // ---- Handlers ----
  const handleAddItem = () => {
    setItems([...items, { ...EMPTY_ITEM, id: window.crypto.randomUUID() }]);
  };

  const handleRemoveItem = (id: string) => {
    setItems(items.filter((i) => i.id !== id));
  };

  const handleItemChange = (id: string, field: keyof QuotationItem, value: string | number | null) => {
    setItems(items.map((i) => (i.id === id ? { ...i, [field]: value } : i)));
  };

  /** Put an item on a line: its name, sales description, HSN, unit, price and tax. */
  const applyItem = (preset: ProductPreset, lineId: string) => {
    setItems((current) =>
      current.map((line) =>
        line.id !== lineId
          ? line
          : {
              ...line,
              product_id: preset.id,
              item_name: preset.name,
              // The item's SALES description (Items, 2026-11-27); optional now.
              description: preset.sales_description ?? "",
              hsn: preset.hsn,
              // The item's unit (Items, 2026-11-27); the server stores it on the line.
              unit: preset.unit ?? line.unit,
              // Base price comes from the catalogue and is locked; margin is the
              // quote-maker's, so a row keeps whatever margin was already typed.
              base_price: Number(preset.base_price),
              gst_rate: Number(preset.gst_rate),
            },
      ),
    );
    setItemTyped((current) => {
      const rest = { ...current };
      delete rest[lineId];
      return rest;
    });
  };

  // THE LINE'S ITEM IS SEARCHED AND PICKED (the owner, 2026-12-02), like the
  // customer; a name nobody has is offered as "+ Add new item", which opens
  // New Item as a DIALOG and puts the saved item on that line.
  const [itemTyped, setItemTyped] = useState<Record<string, string>>({});
  const [newItemFor, setNewItemFor] = useState<{ lineId: string; name: string } | null>(null);
  const itemNameOf = (line: QuotationItem) =>
    line.item_name || products?.find((p) => p.id === line.product_id)?.name || "";

  /** Typing searches; an exact name picks that item; anything else frees the line. */
  const typeItem = (line: QuotationItem, text: string) => {
    setItemTyped((current) => ({ ...current, [line.id]: text }));
    const match = products?.find((p) => p.name.trim().toLowerCase() === text.trim().toLowerCase());
    if (match) applyItem(match, line.id);
    else if (line.product_id) {
      setItems((current) =>
        current.map((l) => (l.id === line.id ? { ...l, product_id: null, item_name: "" } : l)),
      );
    }
  };

  // ---- Validation: what is missing or wrong, shown on the field itself -----
  const [attempted, setAttempted] = useState(false);
  const [serverErrors, setServerErrors] = useState<FieldErrors>({});
  const errorSummaryRef = useRef<HTMLDivElement>(null);
  const draft = () => ({
    enquiryId: selectedEnquiryId || "",
    customerId: withoutEnquiry ? customer?.id ?? "" : "",
    title, quoteNo, isAmc: quoteType === "AMC", serviceInterval: serviceInterval || "",
    fromName, fromAddress, fromPhone, fromEmail,
    toName, toAddress, toPhone, toEmail,
    bankId: bankId || "", bankCount: banks?.length ?? 0,
    commission: commissionApplies && hasAgentCommission && agentName.trim() !== ""
      ? { type: commissionType, value: commissionRate || 0 }
      : null,
    items: items.map((it) => ({ product_id: it.product_id, description: it.description, quantity: it.quantity, base_price: it.base_price })),
  });
  // Re-checked on every render once a save was tried, so a fixed field clears at once.
  const fieldErrors: FieldErrors = attempted ? { ...serverErrors, ...validateQuote(draft()) } : serverErrors;
  const inv = (key: string) => ({ "aria-invalid": fieldErrors[key] ? true : undefined, "data-field": key });
  const msg = (key: string) =>
    fieldErrors[key] ? <span className={styles.fieldError}>{fieldErrors[key]}</span> : null;

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    setAttempted(true);
    setServerErrors({});
    const problems = validateQuote(draft());
    if (Object.keys(problems).length > 0) {
      errorSummaryRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      return;
    }
    
    const sendCommission = commissionApplies && hasAgentCommission && agentName.trim() !== "";

    saveQuote.mutate(
      {
        enquiryId: selectedEnquiryId || null,
        existingQuoteId,
        body: {
          // A quote with no enquiry names its customer, contact and reference.
          ...(withoutEnquiry
            ? { customer_id: customer?.id ?? null, contact_id: contactId || null, reference_no: referenceNo }
            : {}),
          title,
          quote_no: quoteNo,
          validity_days: validityDays,
          type: quoteType,
          amc_type: quoteType === "AMC" ? amcType : undefined,
          service_interval: quoteType === "AMC" ? serviceInterval : "",
          // "Save as Draft" or "Save and Send"; a sent quote stays sent (the server's rule).
          status: submitStatusRef.current,
          from_details: { 
            company_name: fromName, 
            address: fromAddress,
            phone: fromPhone,
            email: fromEmail,
            gst: fromGst,
            pan: fromPan,
            state: fromState,
          },
          to_details: { 
            company_name: toName, 
            address: toAddress,
            contact_person: toContactPerson,
            phone: toPhone,
            email: toEmail,
            gst: toGst,
            pan: toPan,
            state: toState,
          },
          items,
          selected_bank_id: bankId,
          terms,
          agent_name: sendCommission ? agentName.trim() : undefined,
          commission_type: sendCommission ? commissionType : undefined,
          // The rate is a PERCENTAGE (at most 999.99 on the server). A fixed
          // commission is sent as the amount only -- sending the rupees as the
          // rate is what refused every fixed commission over ₹999.
          commission_rate: sendCommission ? (commissionType === "PERCENTAGE" ? commissionRate || 0 : 0) : undefined,
          commission_amount: sendCommission ? commissionAmount : undefined,
        },
      },
      {
        onSuccess: () => {
          setAttempted(false);
          setServerErrors({});
          onClose();
        },
        onError: (err: unknown) => {
          setServerErrors(serverFieldErrors(err) ?? { form: apiErrorMessage(err, "The quote could not be saved.") });
          errorSummaryRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
        },
      },
    );
  };

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <button type="button" className={page.back} onClick={onClose} aria-label="Back">
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>{existingQuote ? "Edit Quote" : "New Quote"}</h1>
            <p className={page.subtitle}>
              {currentEnquiry?.customer_name || customer?.name || "Choose what the quote is for"}
            </p>
          </div>
        </div>
      </header>

      <form id="quote-form" onSubmit={handleSave} className={`${page.body} ${styles.form}`} noValidate>
          <div ref={errorSummaryRef}>
            {Object.keys(fieldErrors).length > 0 && (
              <div className={styles.errorSummary} role="alert">
                <strong>Please fix {Object.keys(fieldErrors).length === 1 ? "this" : `these ${Object.keys(fieldErrors).length}`} before saving:</strong>
                <ul>
                  {Object.entries(fieldErrors).map(([key, text]) => (
                    <li key={key}>{key === "form" ? text : `${fieldLabel(key)}: ${text}`}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
          {/* Top Section */}
          <section className={page.card} aria-labelledby="quote-details-title">
          <h2 id="quote-details-title" className={page.cardTitle}>Quote details</h2>
          <div className={styles.grid2}>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="quote-type">Quote Type</label>
              <select
                id="quote-type"
                className={styles.select}
                value={quoteType}
                onChange={(e) => changeQuoteType(e.target.value as QuoteType)}
                disabled={!!existingQuote || typeOptions.length === 1}
              >
                {typeOptions.map((t) => (
                  <option key={t} value={t}>{QUOTE_TYPE_LABELS[t]}</option>
                ))}
              </select>
            </div>
            {/* REFERENCE: always the enquiry's number (the owner, 2026-11-28), read only. */}
            {currentEnquiry && (
              <div className={styles.field}>
                <label className={styles.label} htmlFor="quote-reference">
                  Reference
                </label>
                <input
                  id="quote-reference"
                  className={styles.input}
                  value={existingQuote?.reference_no || currentEnquiry.enquiry_no || "—"}
                  readOnly
                  disabled
                />
              </div>
            )}
            {/* THE QUOTE NUMBER is the server's, given in sequence when the quote
                is saved (QT/<code>/<FY>/<NNNN>); never typed. Shown read only
                once it exists -- editing -- and left out while creating, when
                there is none yet (the owner, 2026-11-26: the view shows it). */}
            {quoteNo && (
              <div className={styles.field}>
                <label className={styles.label}>Quote Number</label>
                <input className={styles.input} value={quoteNo} readOnly disabled />
              </div>
            )}
            
            {/* VALIDITY (the owner, 2026-11-30): Net 15 / 30 / 45 / 90, counted
                from the day the quote is SENT -- never from the draft's start. */}
            <div className={styles.field}>
              <label className={styles.label} htmlFor="quote-validity">
                Validity
              </label>
              <select
                id="quote-validity"
                className={styles.select}
                value={validityDays}
                onChange={(e) => setValidityDays(Number(e.target.value) as QuoteValidityDays)}
                aria-describedby="quote-validity-hint"
              >
                {VALIDITY_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
              <span id="quote-validity-hint" className={page.hint}>
                Valid for {validityDays} days from the day it is sent.
              </span>
            </div>

            {/* A QUOTE WITH NO ENQUIRY (2026-12-02): its customer (required, with
                "+ Add new customer" in a dialog), one of their contact persons,
                and a reference typed freely. Picking them fills "To". */}
            {withoutEnquiry && (
              <>
                <div className={styles.field} style={{ gridColumn: "1 / -1" }}>
                  <label className={styles.label} htmlFor="quote-customer">
                    Customer <span style={{ color: "red" }}>*</span>
                  </label>
                  <div data-field="customer">
                    <CustomerPicker
                      inputId="quote-customer"
                      customers={customers}
                      value={customerTyped}
                      selectedId={customer?.id ?? null}
                      onType={typeCustomer}
                      onPick={pickCustomer}
                      onAddNew={canAddCustomer ? (name) => setNewCustomerName(name) : undefined}
                    />
                  </div>
                  {msg("customer")}
                </div>
                <div className={styles.field}>
                  <label className={styles.label} htmlFor="quote-contact">
                    Contact person
                  </label>
                  <SearchPicker
                    items={customer?.contacts ?? []}
                    value={contactTyped}
                    selectedId={contactId || null}
                    onType={typeContact}
                    onPick={pickContact}
                    meta={(c) => [c.phone, c.email].filter(Boolean).join(" · ")}
                    searchText={(c) => [c.phone, c.email].filter(Boolean).join(" ")}
                    noun={{ one: "contact person", many: "contact persons" }}
                    inputId="quote-contact"
                    emptyHint={
                      !customer
                        ? "Pick the customer first."
                        : customer.contacts.length === 0
                          ? "No contact persons yet: add them on the customer."
                          : "None picked: the customer's primary contact is used."
                    }
                    disabled={!customer}
                  />
                </div>
                <div className={styles.field}>
                  <label className={styles.label} htmlFor="quote-free-reference">
                    Reference
                  </label>
                  <input
                    id="quote-free-reference"
                    className={styles.input}
                    maxLength={50}
                    value={referenceNo}
                    onChange={(e) => setReferenceNo(e.target.value)}
                    placeholder="e.g. the customer's PO or your own reference"
                  />
                </div>
              </>
            )}

            {/* AMC FIELDS: shown only for an AMC quote (the owner, 2026-12-02; were
                greyed for a Standard one). */}
            {quoteType === "AMC" && (
              <>
                <div className={styles.field}>
                  <label className={styles.label} htmlFor="quote-amc-type">AMC Type</label>
                  <select
                    id="quote-amc-type"
                    className={styles.select}
                    value={amcType}
                    onChange={(e) => setAmcType(e.target.value as AmcType)}
                  >
                    <option value="COMPREHENSIVE">Comprehensive</option>
                    <option value="NON_COMPREHENSIVE">Non-Comprehensive</option>
                  </select>
                </div>
                <div className={styles.field}>
                  <label className={styles.label} htmlFor="quote-service-interval">
                    Service Interval <span style={{ color: "red" }}>*</span>
                  </label>
                  <input
                    id="quote-service-interval"
                    required
                    className={styles.input}
                    {...inv("service_interval")}
                    value={serviceInterval}
                    onChange={(e) => setServiceInterval(e.target.value)}
                    placeholder="e.g. 3 Months"
                  />
                  {msg("service_interval")}
                </div>
              </>
            )}

            <div className={styles.field} style={{ gridColumn: "1 / -1" }}>
              <label className={styles.label}>
                              Quote Title <span style={{ color: "red" }}>*</span>
                          </label>
              <input
                required
                className={styles.input}
                {...inv("title")}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
              {msg("title")}
            </div>
          </div>
          </section>

          <div className={page.cards}>
            {/* From Details */}
            <div className={page.card}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <h3 className={page.cardTitle}>From (Our Details)</h3>
                <span style={{ fontSize: "0.72rem", color: "var(--color-text-3, #64748b)" }}>From Dealership Profile</span>
              </div>
              <div className={styles.field}>
                <label className={styles.label}>
                  Company Name <span style={{ color: "red" }}>*</span>
                </label>
                <input {...inv("from_details.company_name")} required className={styles.input} value={fromName} onChange={(e) => setFromName(e.target.value)} />
                {msg("from_details.company_name")}
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-3)" }}>
                <div className={styles.field}>
                  <label className={styles.label}>Phone Number</label>
                  <input {...inv("from_details.phone")} className={styles.input} value={fromPhone} onChange={(e) => setFromPhone(e.target.value)} placeholder="e.g. 9876543210" />
                  {msg("from_details.phone")}
                </div>
                <div className={styles.field}>
                  <label className={styles.label}>Email Address</label>
                  <input {...inv("from_details.email")} type="email" className={styles.input} value={fromEmail} onChange={(e) => setFromEmail(e.target.value)} placeholder="e.g. info@company.com" />
                  {msg("from_details.email")}
                </div>
              </div>
              <div className={styles.field}>
                <label className={styles.label}>State</label>
                <input className={styles.input} value={fromState} onChange={(e) => setFromState(e.target.value)} placeholder="e.g. Karnataka" />
              </div>
              <div className={styles.field}>
                <label className={styles.label}>
                  Address <span style={{ color: "red" }}>*</span>
                </label>
                <textarea {...inv("from_details.address")} required className={styles.textarea} value={fromAddress} onChange={(e) => setFromAddress(e.target.value)} style={{ minHeight: "50px" }} />
                {msg("from_details.address")}
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-3)" }}>
                <div className={styles.field}>
                  <label className={styles.label}>GSTIN</label>
                  <input className={styles.input} value={fromGst} onChange={(e) => setFromGst(e.target.value)} placeholder="29AAAAA0000A1Z5" />
                </div>
                <div className={styles.field}>
                  <label className={styles.label}>PAN</label>
                  <input className={styles.input} value={fromPan} onChange={(e) => setFromPan(e.target.value)} placeholder="AAAAA0000A" />
                </div>
              </div>
            </div>

            {/* To Details */}
            <div className={page.card}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <h3 className={page.cardTitle}>To (Customer)</h3>
                <span style={{ fontSize: "0.72rem", color: "var(--color-text-3, #64748b)" }}>Name from the customer · other details editable</span>
              </div>
              <div className={styles.field}>
                <label className={styles.label}>
                  Customer <span style={{ color: "red" }}>*</span>
                </label>
                <input
                  {...inv("to_details.company_name")}
                  required
                  readOnly
                  className={styles.input}
                  value={toName}
                  title={
                    withoutEnquiry
                      ? "The customer's name. Pick another customer above to change it."
                      : "Comes from the enquiry. Change the customer on the enquiry itself."
                  }
                  style={{ background: "var(--color-surface-alt, #f1f5f9)", cursor: "not-allowed" }}
                />
                {msg("to_details.company_name")}
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-3)" }}>
                <div className={styles.field}>
                  <label className={styles.label}>Contact Person</label>
                  <input className={styles.input} value={toContactPerson} onChange={(e) => setToContactPerson(e.target.value)} placeholder="e.g. Ramesh" />
                </div>
                <div className={styles.field}>
                  <label className={styles.label}>Phone Number</label>
                  <input {...inv("to_details.phone")} className={styles.input} value={toPhone} onChange={(e) => setToPhone(e.target.value)} placeholder="e.g. 9876543210" />
                  {msg("to_details.phone")}
                </div>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-3)" }}>
                <div className={styles.field}>
                  <label className={styles.label}>Email Address</label>
                  <input {...inv("to_details.email")} type="email" className={styles.input} value={toEmail} onChange={(e) => setToEmail(e.target.value)} placeholder="e.g. client@domain.com" />
                  {msg("to_details.email")}
                </div>
                <div className={styles.field}>
                  <label className={styles.label}>State / Place of Supply</label>
                  <input className={styles.input} value={toState} onChange={(e) => setToState(e.target.value)} placeholder="e.g. Karnataka" />
                </div>
              </div>
              <div className={styles.field}>
                <label className={styles.label}>
                  Billing Address <span style={{ color: "red" }}>*</span>
                </label>
                <textarea {...inv("to_details.address")} required className={styles.textarea} value={toAddress} onChange={(e) => setToAddress(e.target.value)} style={{ minHeight: "50px" }} />
                {msg("to_details.address")}
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-3)" }}>
                <div className={styles.field}>
                  <label className={styles.label}>
                    GSTIN
                  </label>
                  <input className={styles.input} value={toGst} onChange={(e) => setToGst(e.target.value.toUpperCase())} placeholder="e.g. 29ABCDE1234F1Z5" />
                </div>
                <div className={styles.field}>
                  <label className={styles.label}>
                    PAN
                  </label>
                  <input className={styles.input} value={toPan} onChange={(e) => setToPan(e.target.value.toUpperCase())} placeholder="e.g. ABCDE1234F" />
                </div>
              </div>
            </div>
          </div>

          {/* Line Items */}
          <div className={page.card}>
            <div className={page.cardHeader}>
              <h3 className={page.cardTitle}>Line Items</h3>
              <button type="button" className={page.btnSecondary} onClick={handleAddItem}>
                + Add Item
              </button>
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
                    <th style={{ width: "40px" }}></th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item, index) => (
                    <tr key={item.id}>
                      <td>
                        <div style={{ display: "flex", gap: "8px", flexDirection: "column" }}>
                          {/* DMS -> Items: every sellable item (the server sends only
                              active items with sales information on), searched by
                              name, code or HSN (2026-12-02). */}
                          <SearchPicker
                            items={products}
                            value={itemTyped[item.id] ?? itemNameOf(item)}
                            selectedId={item.product_id}
                            onType={(text) => typeItem(item, text)}
                            onPick={(picked) => applyItem(picked, item.id)}
                            onAddNew={
                              canAddItem ? (name) => setNewItemFor({ lineId: item.id, name }) : undefined
                            }
                            meta={(p) =>
                              [p.item_code, `₹${Number(p.base_price).toLocaleString("en-IN")}`]
                                .filter(Boolean)
                                .join(" · ")
                            }
                            searchText={(p) => [p.item_code, p.hsn].filter(Boolean).join(" ")}
                            noun={{ one: "item", many: "items" }}
                            inputId={`quote-item-${String(index)}`}
                            ariaLabel={`Item on line ${String(index + 1)}`}
                            emptyHint="Pick an item, or leave it and type a description."
                          />
                          <input
                            className={styles.input}
                            {...inv(`items.${index}.description`)}
                            aria-label={`Description on line ${String(index + 1)}`}
                            value={item.description}
                            onChange={(e) => handleItemChange(item.id, "description", e.target.value)}
                            placeholder={item.product_id ? "Description (optional)" : "Description"}
                          />
                          {msg(`items.${index}.description`)}
                        </div>
                      </td>
                      <td>
                        <input
                          required
                          type="number"
                          min="1"
                          className={styles.input}
                          {...inv(`items.${index}.quantity`)}
                          value={item.quantity === 0 ? "" : item.quantity}
                          placeholder="1"
                          onChange={(e) => handleItemChange(item.id, "quantity", e.target.value === "" ? 0 : parseInt(e.target.value) || 0)}
                        />
                        {msg(`items.${index}.quantity`)}
                      </td>
                      <td>
                        <select
                          className={styles.select}
                          aria-label={`Unit of line ${String(index + 1)}`}
                          value={item.unit || ""}
                          onChange={(e) => handleItemChange(item.id, "unit", e.target.value)}
                        >
                          {!item.unit && <option value="">—</option>}
                          {UNITS.map((unit) => (
                            <option key={unit} value={unit}>
                              {unit}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td>
                        <input
                          required
                          type="number"
                          min="0"
                          className={styles.input}
                          {...inv(`items.${index}.base_price`)}
                          value={item.base_price === 0 ? "" : item.base_price}
                          placeholder="0"
                          readOnly={Boolean(item.product_id)}
                          style={item.product_id ? { background: "var(--color-surface-2, #f1f5f9)", cursor: "not-allowed" } : undefined}
                          title={item.product_id ? "Base price comes from the product catalogue and cannot be changed here" : undefined}
                          onChange={(e) => handleItemChange(item.id, "base_price", e.target.value === "" ? 0 : parseFloat(e.target.value) || 0)}
                        />
                        {msg(`items.${index}.base_price`)}
                      </td>
                      <td>
                        <input
                          required
                          type="number"
                          min="0"
                          className={styles.input}
                          value={item.margin === 0 ? "" : item.margin}
                          placeholder="0"
                          onChange={(e) => handleItemChange(item.id, "margin", e.target.value === "" ? 0 : parseFloat(e.target.value) || 0)}
                        />
                      </td>
                      <td>
                        <input
                          required
                          type="number"
                          min="0"
                          max="100"
                          className={styles.input}
                          value={item.gst_rate === 0 ? "" : item.gst_rate}
                          placeholder="0"
                          onChange={(e) => handleItemChange(item.id, "gst_rate", e.target.value === "" ? 0 : parseFloat(e.target.value) || 0)}
                        />
                      </td>
                      <td style={{ textAlign: "right", fontWeight: 600 }}>
                        {((item.quantity * item.base_price * (1 + item.margin / 100)) * (1 + item.gst_rate / 100)).toLocaleString("en-IN", { maximumFractionDigits: 2 })}
                      </td>
                      <td>
                        <button
                          type="button"
                          className={styles.btnIconDanger}
                          onClick={() => handleRemoveItem(item.id)}
                          disabled={items.length === 1}
                        >
                          <TrashIcon />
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
                <span>₹ {taxableTotal.toLocaleString("en-IN", { minimumFractionDigits: 2 })}</span>
              </div>
              <div className={styles.totalRow}>
                <span>GST</span>
                <span>₹ {taxTotal.toLocaleString("en-IN", { minimumFractionDigits: 2 })}</span>
              </div>
              <div className={`${styles.totalRow} ${styles.grandTotal}`}>
                <span>Grand total</span>
                <span>₹ {grandTotal.toLocaleString("en-IN", { minimumFractionDigits: 2 })}</span>
              </div>

            </div>
          </div>

          <div className={page.cards}>
            {/* Bank Details */}
            <div className={page.card}>
              <h3 className={page.cardTitle}>Bank Details</h3>
              <div className={styles.field}>
                <label className={styles.label}>
                                  Select Bank Account <span style={{ color: "red" }}>*</span>
                              </label>
                <select
                  required
                  className={styles.select}
                  {...inv("selected_bank_id")}
                  value={bankId}
                  onChange={(e) => setBankId(e.target.value)}
                >
                  <option value="" disabled>Select a bank...</option>
                  {banks?.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.bank_name} - {b.account_no} {b.is_default ? "(Default)" : ""}
                    </option>
                  ))}
                </select>
                {msg("selected_bank_id")}
                {banks && banks.length === 0 && (
                  <p style={{ fontSize: "0.8rem", color: "var(--color-warning-text, #d97706)", marginTop: "4px" }}>
                    No bank account found. Please add a bank account under Configuration &gt; Bank Accounts.
                  </p>
                )}
              </div>
            </div>

            {/* Terms */}
            <div className={page.card}>
              <h3 className={page.cardTitle}>Terms & Conditions</h3>
              <textarea
                required
                className={styles.textarea}
                rows={4}
                value={terms}
                onChange={(e) => setTerms(e.target.value)}
              />
            </div>
          </div>

          {/* Agent Commission (Internal Only) --- machine quotes only */}
          {commissionApplies && (
          <div className={page.card}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <label style={{ display: "flex", alignItems: "center", gap: "10px", cursor: "pointer", userSelect: "none" }}>
                <input
                  type="checkbox"
                  style={{ width: "18px", height: "18px", accentColor: "var(--color-primary, #0f172a)", cursor: "pointer" }}
                  checked={hasAgentCommission}
                  onChange={(e) => setHasAgentCommission(e.target.checked)}
                />
                <span style={{ fontSize: "0.95rem", fontWeight: 600, color: "var(--color-text, #0f172a)" }}>
                  Involve Agent / Channel Partner Commission
                </span>
              </label>
              {hasAgentCommission && (
                <span style={{ fontSize: "0.75rem", padding: "2px 8px", borderRadius: "9999px", background: "#fef3c7", color: "#92400e", fontWeight: 600 }}>
                  Internal Only (Not on Quote PDF)
                </span>
              )}
            </div>

            {hasAgentCommission && (
              <div style={{ marginTop: "var(--space-3)", paddingTop: "var(--space-3)", borderTop: "1px dashed var(--color-border, #e2e8f0)" }}>
                <p style={{ fontSize: "0.82rem", color: "var(--color-text-muted, #64748b)", marginBottom: "var(--space-3)" }}>
                  Record agent / channel partner success commission. This remains confidential to your organization and is never shared with the customer.
                </p>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: "var(--space-3)", alignItems: "end" }}>
                  <div className={styles.field}>
                    <label className={styles.label}>Agent / Referrer Name</label>
                    <input
                      type="text"
                      className={styles.input}
                      placeholder="e.g. Rajesh Kumar"
                      value={agentName}
                      onChange={(e) => setAgentName(e.target.value)}
                    />
                  </div>
                  <div className={styles.field}>
                    <label className={styles.label}>Commission Type</label>
                    <select
                      className={styles.select}
                      value={commissionType}
                      onChange={(e) => setCommissionType(e.target.value as "PERCENTAGE" | "FIXED")}
                    >
                      <option value="PERCENTAGE">Percentage (%) of Base</option>
                      <option value="FIXED">Fixed Amount (₹)</option>
                    </select>
                  </div>
                  <div className={styles.field}>
                    <label className={styles.label}>
                      {commissionType === "PERCENTAGE" ? "Commission Rate (%)" : "Commission Amount (₹)"}
                    </label>
                    <input
                      type="number"
                      min="0"
                      step={commissionType === "PERCENTAGE" ? "0.1" : "500"}
                      className={styles.input}
                      value={commissionRate || ""}
                      placeholder="0"
                      onChange={(e) => setCommissionRate(parseFloat(e.target.value) || 0)}
                      {...inv("commission_rate")}
                    />
                    {msg("commission_rate")}
                  </div>
                  <div className={styles.field}>
                    <label className={styles.label}>Agent Cut (Commission)</label>
                    <div style={{ padding: "8px 12px", background: "#fffbeb", border: "1px solid #fde68a", borderRadius: "6px", fontWeight: 700, color: "#b45309", height: "38px", display: "flex", alignItems: "center" }}>
                      − ₹ {commissionAmount.toLocaleString("en-IN", { minimumFractionDigits: 2 })}
                    </div>
                  </div>
                </div>

                {/* After the agent's cut: what we keep, before and after GST */}
                <div style={{ marginTop: "var(--space-3)", display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: "14px" }}>
                  <div style={{ padding: "14px 16px", background: "#ecfdf5", border: "1px solid #a7f3d0", borderRadius: "8px", display: "flex", flexDirection: "column", gap: "2px" }}>
                    <span style={{ fontSize: "0.75rem", textTransform: "uppercase", color: "#047857", fontWeight: 700 }}>After Agent Cut — Before Tax</span>
                    <strong style={{ fontSize: "1.2rem", color: "#047857" }}>₹ {ourNetBeforeTax.toLocaleString("en-IN", { minimumFractionDigits: 2 })}</strong>
                    <span style={{ fontSize: "0.75rem", color: "#065f46" }}>
                      ₹ {taxableTotal.toLocaleString("en-IN", { minimumFractionDigits: 2 })} − ₹ {activeCommission.toLocaleString("en-IN", { minimumFractionDigits: 2 })}
                    </span>
                  </div>

                  <div style={{ padding: "14px 16px", background: "#eff6ff", border: "1px solid #bfdbfe", borderRadius: "8px", display: "flex", flexDirection: "column", gap: "2px" }}>
                    <span style={{ fontSize: "0.75rem", textTransform: "uppercase", color: "#1e40af", fontWeight: 700 }}>After Agent Cut — After Tax (incl. GST)</span>
                    <strong style={{ fontSize: "1.2rem", color: "#1e40af" }}>₹ {ourCashInflowAfterCommission.toLocaleString("en-IN", { minimumFractionDigits: 2 })}</strong>
                    <span style={{ fontSize: "0.75rem", color: "var(--color-text-3, #64748b)" }}>
                      ₹ {grandTotal.toLocaleString("en-IN", { minimumFractionDigits: 2 })} − ₹ {activeCommission.toLocaleString("en-IN", { minimumFractionDigits: 2 })}
                    </span>
                  </div>
                </div>
              </div>
            )}
          </div>
          )}
      </form>

      <footer className={page.footer}>
          <div className={styles.footerActions}>
            {(!existingQuote || existingQuote.status === "DRAFT") && (
              <button 
                type="submit"
                form="quote-form"
                className={page.btnSecondary}
                onClick={() => { submitStatusRef.current = "DRAFT"; setSubmitStatus("DRAFT"); }}
                disabled={saveQuote.isPending}
              >
                Save as Draft
              </button>
            )}
            <button 
              type="submit"
              form="quote-form"
              className={page.btnPrimary}
              onClick={() => { submitStatusRef.current = "SENT"; setSubmitStatus("SENT"); }}
              disabled={saveQuote.isPending || !canFinalize}
              title={canFinalize ? undefined : "You can save drafts but not send quotes."}
            >
              {saveQuote.isPending
                ? "Saving..."
                : existingQuote && existingQuote.status !== "DRAFT"
                  ? "Save"
                  : "Save and Send"}
            </button>
          </div>
          <button type="button" className={page.btnSecondary} onClick={onClose} disabled={saveQuote.isPending}>
            Cancel
          </button>
      </footer>
      <DialogComponent />
      <ItemFormDialog
        initialName={newItemFor?.name ?? null}
        onClose={() => setNewItemFor(null)}
        onSaved={(saved) => {
          if (newItemFor) applyItem(saved, newItemFor.lineId);
          setNewItemFor(null);
        }}
      />
      <CustomerFormDialog
        initialName={newCustomerName}
        onClose={() => setNewCustomerName(null)}
        onSaved={(saved) => {
          setNewCustomerName(null);
          setMadeCustomerId(saved.id);
        }}
      />
    </div>
  );
}


function TrashIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <path d="M3 6h18" />
      <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
    </svg>
  );
}
