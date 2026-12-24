import { useEffect, useRef, useState } from "react";
import { dmsAccess } from "../../../../shared/appContext";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import { safeBack } from "../../sales/quoteFormPath";
import { useDealerProfile, useProductPresets } from "../../sales/hooks/useEnquiries";
import { PartyCards } from "../../sales/components/PartyCards";
import type { AddressDetails } from "../../sales/api/types";
import {
  useCreatePurchaseOrder,
  usePurchaseOrder,
  useUpdatePurchaseOrder,
  useVendors,
} from "../hooks/usePurchase";
import { VendorPicker } from "../components/VendorPicker";
import type { Vendor } from "../api/types";
import {
  PurchaseLineItemsCard,
  emptyPurchaseLine,
  lineFromItem,
  type PurchaseLineDraft,
} from "../components/PurchaseLineItemsCard";
import { CreditDaysField } from "../components/CreditDaysField";
import { OwnerField, useOwnerPick } from "../../../../shared/components/OwnerField";
import { AttachmentPicker, checkAttachments } from "../../../../shared/components/Attachments";
import styles from "../../sales/components/QuoteForm.module.css";

function today(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${String(d.getFullYear())}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/**
 * WHO THE ORDER GOES TO (the owner, 2026-12-15): the ORGANIZATION -- a dealer
 * ordering from it, filled in from DMS as before -- or a VENDOR (a standalone
 * purchase): picked from Vendors, whose details fill the "To" card and stay
 * editable, or typed as a new one.
 */
type Supplier = "ORGANIZATION" | "VENDOR";

/** A vendor's details in the "To" card's shape. */
function vendorParty(vendor: Vendor): AddressDetails {
  return {
    company_name: vendor.company_name || vendor.name,
    contact_person: [vendor.first_name, vendor.last_name].filter(Boolean).join(" "),
    phone: vendor.mobile || vendor.work_phone || vendor.billing_phone || "",
    email: vendor.email || "",
    address: vendor.billing_address || "",
    state: vendor.source_of_supply || vendor.billing_state || "",
    gst: vendor.gstin || "",
    pan: vendor.pan || "",
  };
}

const EMPTY_PARTY: AddressDetails = {
  company_name: "",
  contact_person: "",
  phone: "",
  email: "",
  address: "",
  state: "",
  gst: "",
  pan: "",
};

export function PurchaseOrderFormScreen({
  ordersPath: customOrdersPath,
}: {
  ordersPath?: string;
} = {}) {
  const { membership } = useShellContext();
  const { poId } = useParams<{ poId: string }>();
  const editing = Boolean(poId);
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const ordersPath = customOrdersPath ?? `/${membership.org_slug}/dms/purchase/orders`;
  const rawBack = search.get("back");
  const back = customOrdersPath
    ? rawBack && rawBack.startsWith(`/${membership.org_slug}/`) && !rawBack.startsWith("//")
      ? rawBack
      : ordersPath
    : rawBack
      ? safeBack(rawBack, membership.org_slug)
      : ordersPath;

  const { data: existing } = usePurchaseOrder(poId);
  // ITS OWNER (2b-2b): the maker unless named; somebody who can see its territory.
  const owner = useOwnerPick("purchase", existing?.owner, existing?.territory_id);
  // R3: only items that fit the purchase order's territory.
  const { data: products } = useProductPresets(existing?.territory_id);
  const { data: dealer } = useDealerProfile();
  const createPO = useCreatePurchaseOrder();
  const updatePO = useUpdatePurchaseOrder();

  const [poDate, setPoDate] = useState(today);
  const [referenceNo, setReferenceNo] = useState("");
  // The credit agreed on this order (2026-12-19): the vendor's, editable.
  const [creditDays, setCreditDays] = useState<number | null>(null);
  const [deliveryName, setDeliveryName] = useState("");
  const [deliveryAddress, setDeliveryAddress] = useState("");
  const [deliveryPhone, setDeliveryPhone] = useState("");

  const [fromDetails, setFromDetails] = useState<AddressDetails>(EMPTY_PARTY);
  const [orgDetails, setOrgDetails] = useState<AddressDetails>(EMPTY_PARTY);
  const [supplier, setSupplier] = useState<Supplier>("ORGANIZATION");
  const [vendorId, setVendorId] = useState<string | null>(null);
  const { data: vendors } = useVendors("ACTIVE");

  /** The organization's own details, as a new PO starts with. */
  const organizationParty = (): AddressDetails => ({
    ...EMPTY_PARTY,
    company_name: membership.org_name || dealer?.company_name || membership.unit_name || "",
  });

  const chooseSupplier = (next: Supplier) => {
    setSupplier(next);
    setVendorId(null);
    setOrgDetails(next === "ORGANIZATION" ? organizationParty() : EMPTY_PARTY);
  };

  const pickVendor = (vendor: Vendor) => {
    setVendorId(vendor.id);
    setOrgDetails(vendorParty(vendor));
    setCreditDays(vendor.credit_days);
  };

  const [terms, setTerms] = useState("");
  const [notes, setNotes] = useState("");
  // The PO hard copy, a signed scan (the owner, 2026-12-18): new files, and kept ones to drop.
  const [files, setFiles] = useState<File[]>([]);
  const [removeIds, setRemoveIds] = useState<string[]>([]);
  const [lines, setLines] = useState<PurchaseLineDraft[]>(() => [emptyPurchaseLine()]);
  const [error, setError] = useState("");

  // Prefill From (Dealer) & To (Organization) on new PO.
  useEffect(() => {
    if (editing) return;
    const dealerName =
      dealer?.company_name || membership.unit_name || membership.org_name || "";
    const dealerAddr = dealer?.address || "";
    const dealerPhone = dealer?.phone || "";
    if (dealer || dealerName) {
      setFromDetails((prev) =>
        prev.company_name
          ? prev
          : {
              company_name: dealerName,
              contact_person: dealer?.contact_person || "",
              phone: dealerPhone,
              email: dealer?.email || "",
              address: dealerAddr,
              state: dealer?.state || "",
              gst: dealer?.gstin || "",
              pan: dealer?.pan || "",
            },
      );
      setDeliveryName((prev) => prev || dealerName);
      setDeliveryAddress((prev) => prev || dealerAddr);
      setDeliveryPhone((prev) => prev || dealerPhone);
    }
    setOrgDetails((prev) =>
      prev.company_name
        ? prev
        : {
            ...EMPTY_PARTY,
            company_name: membership.org_name || dealerName,
          },
    );
  }, [editing, dealer, membership.unit_name, membership.org_name]);

  // `?vendor=` (a vendor's Create Purchase Order) and `?item=` (Items to Reorder) start
  // a new order with them (2026-12-24); both stay editable.
  const startVendor = editing ? undefined : vendors?.find((v) => v.id === search.get("vendor"));
  const startItem = editing ? undefined : products?.find((p) => p.id === search.get("item"));
  const started = useRef({ vendor: false, item: false }); // once: a reload never undoes an edit
  useEffect(() => {
    if (!startVendor || started.current.vendor) return;
    started.current.vendor = true;
    setSupplier("VENDOR");
    setVendorId(startVendor.id);
    setOrgDetails(vendorParty(startVendor));
    setCreditDays(startVendor.credit_days);
  }, [startVendor]);
  useEffect(() => {
    if (!startItem || started.current.item) return;
    started.current.item = true;
    setLines((current) =>
      current.map((line, index) =>
        index === 0 && !line.item_name ? { ...line, ...lineFromItem(startItem) } : line,
      ),
    );
  }, [startItem]);

  useEffect(() => {
    if (!existing) return;
    setPoDate(existing.po_date);
    setReferenceNo(existing.reference_no);
    setCreditDays(existing.credit_days);
    setDeliveryName(existing.delivery_name);
    setDeliveryAddress(existing.delivery_address);
    setDeliveryPhone(existing.delivery_phone);
    setFromDetails({
      company_name: existing.from_company_name,
      address: existing.from_address,
      phone: existing.from_phone,
      email: existing.from_email,
      state: existing.from_state,
      gst: existing.from_gst,
      pan: existing.from_pan,
    });
    setSupplier(existing.vendor_id ? "VENDOR" : "ORGANIZATION");
    setVendorId(existing.vendor_id || null);
    setOrgDetails({
      company_name: existing.vendor_name,
      contact_person: existing.contact_person,
      phone: existing.phone,
      email: existing.email,
      address: existing.vendor_billing_address,
      state: existing.source_of_supply,
      gst: existing.vendor_gst,
      pan: existing.vendor_pan,
    });
    setTerms(existing.terms_and_conditions);
    setNotes(existing.notes);
    setLines(
      existing.items.map((item) => ({
        id: item.id,
        product_id: item.product_id,
        item_name: item.item_name,
        description: item.description,
        hsn_code: item.hsn_code,
        unit: item.unit || "nos",
        quantity: item.quantity,
        rate: Number(item.rate),
        gst_rate: Number(item.gst_rate),
      })),
    );
  }, [existing]);

  const save = (sendNow: boolean) => {
    setError("");
    if (!orgDetails.company_name.trim()) {
      setError("Organization name is required.");
      return;
    }

    const cleanItems = lines
      .filter((l) => l.item_name.trim() || l.description.trim())
      .map((l) => ({
        product_id: l.product_id || null,
        item_name: (l.item_name || l.description).trim(),
        description: l.description.trim(),
        hsn_code: l.hsn_code.trim(),
        unit: l.unit.trim() || "nos",
        quantity: Math.max(1, Math.floor(l.quantity || 1)),
        rate: String(l.rate || 0),
        gst_rate: String(l.gst_rate ?? 18),
      }));

    if (supplier === "VENDOR" && !orgDetails.company_name.trim()) {
      setError("Pick the vendor this order goes to, or type a new vendor's name.");
      return;
    }
    if (cleanItems.length === 0) {
      setError("Add at least one item to the purchase order.");
      return;
    }
    const badFile = checkAttachments(files);
    if (badFile) {
      setError(badFile);
      return;
    }

    const payload = {
      vendor_id: supplier === "VENDOR" ? vendorId : null,
      vendor_name: orgDetails.company_name.trim(),
      contact_person: (orgDetails.contact_person ?? "").trim(),
      phone: (orgDetails.phone ?? "").trim(),
      email: (orgDetails.email ?? "").trim(),
      vendor_gst: (orgDetails.gst ?? "").trim(),
      vendor_pan: (orgDetails.pan ?? "").trim(),
      vendor_billing_address: orgDetails.address.trim(),
      source_of_supply: (orgDetails.state ?? "").trim(),
      po_date: poDate,
      reference_no: referenceNo.trim(),
      payment_terms: "",
      credit_days: creditDays,
      delivery_type: "ORGANIZATION" as const,
      from_company_name: fromDetails.company_name.trim(),
      from_address: fromDetails.address.trim(),
      from_phone: (fromDetails.phone ?? "").trim(),
      from_email: (fromDetails.email ?? "").trim(),
      from_state: (fromDetails.state ?? "").trim(),
      from_gst: (fromDetails.gst ?? "").trim(),
      from_pan: (fromDetails.pan ?? "").trim(),
      delivery_name: deliveryName.trim(),
      delivery_address: deliveryAddress.trim(),
      delivery_phone: deliveryPhone.trim(),
      terms_and_conditions: terms.trim(),
      notes: notes.trim(),
      send_now: sendNow,
      items: cleanItems,
      ...owner.body,
    };

    if (editing && poId) {
      updatePO.mutate(
        { id: poId, payload: { ...payload, remove_attachment_ids: removeIds }, files },
        {
          onSuccess: (saved) => void navigate(`${ordersPath}/${saved.id}`),
          onError: (err) => setError(apiErrorMessage(err, "Could not update purchase order.")),
        },
      );
    } else {
      createPO.mutate({ ...payload, files }, {
        onSuccess: (saved) => void navigate(`${ordersPath}/${saved.id}`),
        onError: (err) => setError(apiErrorMessage(err, "Could not create purchase order.")),
      });
    }
  };

  const busy = createPO.isPending || updatePO.isPending;
  // Saving AND sending needs its own permission (`permissions/0044`).
  // DMS's grant under DMS; open in Accounts (no permissions outside DMS yet,
  // the owner 2026-12-16). `useAccess()` read the Accounts grant here, which
  // holds no dms.* code, so Save & Mark Sent was always off in Accounts.
  const canSend = dmsAccess(membership).can("dms.purchase_order.send");

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <button
            type="button"
            className={page.back}
            onClick={() => void navigate(back)}
            aria-label="Back"
          >
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>
              {editing ? `Edit ${existing?.po_no ?? "Purchase Order"}` : "New Purchase Order"}
            </h1>
            <p className={page.subtitle}>
              Order from the organization or a vendor: reference, details and items.
            </p>
          </div>
        </div>
      </header>

      <form
        id="po-form"
        className={page.body}
        onSubmit={(e) => {
          e.preventDefault();
          save(false);
        }}
        noValidate
      >
        {error && (
          <div className={page.banner} role="alert">
            {error}
          </div>
        )}

        <section className={page.card} aria-labelledby="po-order-title">
          <h2 id="po-order-title" className={page.cardTitle}>
            Order
          </h2>
          <div className={page.pair}>
            <div className={page.field}>
              <label className={page.label} htmlFor="po-supplier">
                Order From
              </label>
              <select
                id="po-supplier"
                className={page.select}
                value={supplier}
                onChange={(e) => chooseSupplier(e.target.value as Supplier)}
              >
                <option value="ORGANIZATION">Organization ({membership.org_name})</option>
                <option value="VENDOR">A vendor</option>
              </select>
            </div>

            {supplier === "VENDOR" ? (
              <div className={page.field}>
                <label className={page.label} htmlFor="po-vendor">
                  Vendor
                </label>
                <VendorPicker
                  vendors={vendors}
                  value={orgDetails.company_name}
                  selectedId={vendorId}
                  inputId="po-vendor"
                  onType={(name) => {
                    setVendorId(null);
                    setOrgDetails((prev) => ({ ...prev, company_name: name }));
                  }}
                  onPick={pickVendor}
                />
              </div>
            ) : (
              <div className={page.field} aria-hidden="true" />
            )}

            <div className={page.field}>
              <label className={page.label} htmlFor="po-ref">
                Reference
              </label>
              <input
                id="po-ref"
                className={page.input}
                value={referenceNo}
                onChange={(e) => setReferenceNo(e.target.value)}
                placeholder="Quote # or Sales Order #"
              />
            </div>

            <div className={page.field}>
              <label className={page.label} htmlFor="po-date">
                PO Date
              </label>
              <input
                id="po-date"
                type="date"
                className={page.input}
                value={poDate}
                onChange={(e) => setPoDate(e.target.value || today())}
              />
            </div>

            <div className={page.field}>
              <label className={page.label} htmlFor="po-credit-days">
                Credit period (days)
              </label>
              <CreditDaysField id="po-credit-days" value={creditDays} onChange={setCreditDays} />
            </div>
            <OwnerField
              module="purchase"
              id="po-owner"
              value={owner.value}
              onChange={owner.setValue}
              current={existing?.owner}
              territoryId={existing?.territory_id}
            />
          </div>
        </section>

        <PartyCards
          from={fromDetails}
          to={orgDetails}
          onFrom={(patch) => setFromDetails((prev) => ({ ...prev, ...patch }))}
          onTo={(patch) => setOrgDetails((prev) => ({ ...prev, ...patch }))}
          toNameTitle=""
          toTitle={supplier === "VENDOR" ? "To (Vendor)" : "To (Organization)"}
          toSubtitle={
            supplier === "VENDOR"
              ? vendorId
                ? "From the vendor picked · editable"
                : "A new vendor · type the details"
              : "Organization details · editable"
          }
          toNameLabel={supplier === "VENDOR" ? "Vendor Name" : "Organization Name"}
          toNameEditable={true}
          toStateLabel="Source of Supply (State)"
          toExtra={
            <>
              <div className={page.field}>
                <label className={page.label} htmlFor="po-delivery-name">
                  Deliver To
                </label>
                <input
                  id="po-delivery-name"
                  className={page.input}
                  value={deliveryName}
                  onChange={(e) => setDeliveryName(e.target.value)}
                />
              </div>
              <div className={page.field}>
                <label className={page.label} htmlFor="po-delivery-phone">
                  Delivery Phone
                </label>
                <input
                  id="po-delivery-phone"
                  className={page.input}
                  value={deliveryPhone}
                  onChange={(e) => setDeliveryPhone(e.target.value)}
                />
              </div>
              <div className={page.fieldWide}>
                <label className={page.label} htmlFor="po-delivery-addr">
                  Delivery Address
                </label>
                <textarea
                  id="po-delivery-addr"
                  className={page.textarea}
                  rows={2}
                  value={deliveryAddress}
                  onChange={(e) => setDeliveryAddress(e.target.value)}
                />
              </div>
            </>
          }
        />

        <PurchaseLineItemsCard lines={lines} onChange={setLines} products={products} />

        <section className={page.card} aria-labelledby="po-notes-title">
          <h2 id="po-notes-title" className={page.cardTitle}>
            Terms &amp; Notes
          </h2>
          <div className={page.pair}>
            <div className={page.fieldWide}>
              <label className={page.label} htmlFor="po-notes">
                Notes
              </label>
              <textarea
                id="po-notes"
                className={page.textarea}
                rows={3}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />
            </div>
            <div className={page.fieldWide}>
              <label className={page.label} htmlFor="po-terms-text">
                Terms &amp; Conditions
              </label>
              <textarea
                id="po-terms-text"
                className={page.textarea}
                rows={3}
                value={terms}
                onChange={(e) => setTerms(e.target.value)}
              />
            </div>
          </div>
        </section>

        <section className={page.card} aria-labelledby="po-files-title">
          <h2 id="po-files-title" className={page.cardTitle}>
            Attachments
          </h2>
          <AttachmentPicker
            id="po-files"
            label="Upload the PO hard copy or any supporting document"
            files={files}
            onChange={setFiles}
            kept={(existing?.attachments ?? []).filter((a) => !removeIds.includes(a.id))}
            onRemoveKept={(id) => setRemoveIds((ids) => [...ids, id])}
            fieldClassName={page.fieldWide}
            labelClassName={page.label}
          />
        </section>
      </form>

      <footer className={page.footer}>
        <div className={styles.footerActions}>
          <button
            type="button"
            className={page.btnSecondary}
            onClick={() => void navigate(back)}
          >
            Cancel
          </button>
          <button type="submit" form="po-form" className={page.btnSecondary} disabled={busy}>
            {busy ? "Saving..." : editing ? "Save Draft" : "Save as Draft"}
          </button>
          {!editing && (
            <button
              type="button"
              className={page.btnPrimary}
              disabled={busy || !canSend}
              onClick={() => save(true)}
            >
              Save &amp; Mark Sent
            </button>
          )}
        </div>
      </footer>
    </div>
  );
}
