import { useEffect, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page } from "@xpredict/ui";

import { useAccess } from "../../../../shell/access";
import { useShellContext } from "../../../../shell/context";
import { apiErrorMessage } from "../../shared/api/errorMessage";
import { safeBack } from "../../sales/quoteFormPath";
import { useDealerProfile, useProductPresets } from "../../sales/hooks/useEnquiries";
import { PartyCards } from "../../sales/components/PartyCards";
import type { AddressDetails } from "../../sales/api/types";
import {
  useCreatePurchaseOrder,
  usePurchaseOrder,
  useUpdatePurchaseOrder,
} from "../hooks/usePurchase";
import {
  PurchaseLineItemsCard,
  emptyPurchaseLine,
  type PurchaseLineDraft,
} from "../components/PurchaseLineItemsCard";
import { PAYMENT_TERMS_OPTIONS } from "../components/purchaseWords";
import { OwnerField, useOwnerPick } from "../../shared/components/OwnerField";
import styles from "../../sales/components/QuoteForm.module.css";

function today(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${String(d.getFullYear())}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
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
  const [paymentTerms, setPaymentTerms] = useState("");
  const [deliveryName, setDeliveryName] = useState("");
  const [deliveryAddress, setDeliveryAddress] = useState("");
  const [deliveryPhone, setDeliveryPhone] = useState("");

  const [fromDetails, setFromDetails] = useState<AddressDetails>(EMPTY_PARTY);
  const [orgDetails, setOrgDetails] = useState<AddressDetails>(EMPTY_PARTY);

  const [terms, setTerms] = useState("");
  const [notes, setNotes] = useState("");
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

  useEffect(() => {
    if (!existing) return;
    setPoDate(existing.po_date);
    setReferenceNo(existing.reference_no);
    setPaymentTerms(existing.payment_terms);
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

    if (cleanItems.length === 0) {
      setError("Add at least one item to the purchase order.");
      return;
    }

    const payload = {
      vendor_id: null,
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
      payment_terms: paymentTerms,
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
        { id: poId, payload },
        {
          onSuccess: (saved) => void navigate(`${ordersPath}/${saved.id}`),
          onError: (err) => setError(apiErrorMessage(err, "Could not update purchase order.")),
        },
      );
    } else {
      createPO.mutate(payload, {
        onSuccess: (saved) => void navigate(`${ordersPath}/${saved.id}`),
        onError: (err) => setError(apiErrorMessage(err, "Could not create purchase order.")),
      });
    }
  };

  const busy = createPO.isPending || updatePO.isPending;
  // Saving AND sending needs its own permission (`permissions/0044`).
  const canSend = useAccess().can("dms.purchase_order.send");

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
              Enter reference, organization details, and items to generate a PO.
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
              <label className={page.label} htmlFor="po-terms">
                Payment Terms
              </label>
              <select
                id="po-terms"
                className={page.select}
                value={paymentTerms}
                onChange={(e) => setPaymentTerms(e.target.value)}
              >
                {PAYMENT_TERMS_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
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
          toTitle="To (Organization)"
          toSubtitle="Organization details · editable"
          toNameLabel="Organization Name"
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
