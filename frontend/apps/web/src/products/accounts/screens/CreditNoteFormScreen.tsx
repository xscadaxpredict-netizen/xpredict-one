import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon, PlusIcon, Trash2Icon } from "lucide-react";
import { formPageStyles as page, listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { NewItemDialog } from "../../dms/items/NewItemDialog";
import { useItems } from "../../dms/items/hooks/useItems";
import { CustomerFormDialog } from "../../dms/sales/components/CustomerFormDialog";
import { CustomerPicker } from "../../dms/sales/components/CustomerPicker";
import { SearchPicker } from "../../../shared/components/SearchPicker";
import { ItemSearch } from "../../dms/sales/components/SearchSelect";
import { useCustomerDirectory } from "../../dms/sales/hooks/useCustomerDirectory";
import { apiErrorMessage } from "../../../shared/api/errorMessage";
import type { CreditNoteItemPayload } from "../api/types";
import {
  useAccountsInvoices,
  useCreateCreditNote,
  useSalesReturns,
} from "../hooks/useAccounts";

interface LineDraft {
  product_id: string;
  description: string;
  hsn_code: string;
  unit: string;
  quantity: number;
  rate: string;
  gst_rate: string;
}

const emptyLine = (): LineDraft => ({
  product_id: "",
  description: "",
  hsn_code: "",
  unit: "nos",
  quantity: 1,
  rate: "0",
  gst_rate: "18",
});

export function CreditNoteFormScreen() {
  const { membership } = useShellContext();
  const [search] = useSearchParams();
  const navigate = useNavigate();

  const basePath = `/${membership.org_slug}/accounts/sales/credit-notes`;
  const rawBack = search.get("back");
  const back =
    rawBack && rawBack.startsWith(`/${membership.org_slug}/accounts/`) ? rawBack : basePath;
  const initialReturnId = search.get("sales_return") ?? "";
  const initialInvoiceId = search.get("invoice") ?? "";

  const { data: returns } = useSalesReturns();
  const { data: invoices } = useAccountsInvoices();
  const { data: customers } = useCustomerDirectory();
  const { data: catalogItems } = useItems();

  const createNote = useCreateCreditNote();

  const [salesReturnId, setSalesReturnId] = useState(initialReturnId);
  const [returnTyped, setReturnTyped] = useState("");
  const [invoiceId, setInvoiceId] = useState(initialInvoiceId);
  const [invoiceTyped, setInvoiceTyped] = useState("");
  const [customerId, setCustomerId] = useState("");
  const [buyerName, setBuyerName] = useState("");
  const [buyerGstin, setBuyerGstin] = useState("");
  const [placeOfSupply, setPlaceOfSupply] = useState("");
  const [creditDate, setCreditDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [reason, setReason] = useState("");
  const [notes, setNotes] = useState("");
  const [lines, setLines] = useState<LineDraft[]>([emptyLine()]);
  const [error, setError] = useState("");
  const [prefilled, setPrefilled] = useState(false);

  const [addingCustomer, setAddingCustomer] = useState<string | null>(null);
  const [addingItem, setAddingItem] = useState<{ idx: number; name: string } | null>(null);

  const returnOptions = useMemo(
    () =>
      (returns ?? []).map((sr) => ({
        id: sr.id,
        name: sr.return_no,
        customer: sr.customer_name,
        date: sr.return_date,
      })),
    [returns],
  );
  const invoiceOptions = useMemo(
    () =>
      (invoices ?? [])
        .filter((inv) => inv.status !== "VOID")
        .map((inv) => ({
          id: inv.id,
          name: inv.invoice_no,
          buyer: inv.buyer_name,
          date: inv.invoice_date,
        })),
    [invoices],
  );

  const applyReturnSelection = (pickedId: string) => {
    setSalesReturnId(pickedId);
    const sr = returns?.find((r) => r.id === pickedId);
    if (!sr) return;
    setReturnTyped(sr.return_no);
    if (sr.invoice_id) {
      setInvoiceId(sr.invoice_id);
      setInvoiceTyped(sr.invoice_no);
    }
    setCustomerId(sr.customer_id ?? "");
    setBuyerName(sr.customer_name);
    if (sr.reason && !reason) setReason(sr.reason);
    if (sr.items.length > 0) {
      setLines(
        sr.items.map((item) => ({
          product_id: item.product_id ?? "",
          description: item.description,
          hsn_code: item.hsn_code,
          unit: item.unit,
          quantity: item.quantity,
          rate: item.rate,
          gst_rate: item.gst_rate,
        })),
      );
    }
  };

  const applyInvoiceSelection = (pickedId: string) => {
    setInvoiceId(pickedId);
    const inv = invoices?.find((i) => i.id === pickedId);
    if (!inv) return;
    setInvoiceTyped(inv.invoice_no);
    setCustomerId(inv.company_id ?? "");
    setBuyerName(inv.buyer_name);
    setBuyerGstin(inv.buyer_gstin ?? "");
    setPlaceOfSupply(inv.place_of_supply ?? "");
    if (inv.items.length > 0) {
      setLines(
        inv.items.map((item) => ({
          product_id: item.product_id ?? "",
          description: item.description,
          hsn_code: item.hsn ?? "",
          unit: item.unit,
          quantity: item.quantity,
          rate: item.rate,
          gst_rate: item.gst_rate,
        })),
      );
    }
  };

  useEffect(() => {
    if (prefilled) return;
    if (initialReturnId && returns) {
      applyReturnSelection(initialReturnId);
      setPrefilled(true);
    } else if (initialInvoiceId && invoices) {
      applyInvoiceSelection(initialInvoiceId);
      setPrefilled(true);
    }
  }, [prefilled, initialReturnId, initialInvoiceId, returns, invoices]);

  const handleCustomerType = (value: string) => {
    setBuyerName(value);
    const match = customers?.find((c) => c.name.trim().toLowerCase() === value.trim().toLowerCase());
    if (match) {
      setCustomerId(match.id);
      setBuyerGstin(match.gstin ?? "");
      setPlaceOfSupply(match.place_of_supply ?? "");
    } else {
      setCustomerId("");
    }
  };

  const handleCatalogPick = (idx: number, productId: string) => {
    const item = catalogItems?.find((p) => p.id === productId);
    setLines((prev) =>
      prev.map((line, i) =>
        i !== idx
          ? line
          : item
            ? {
                ...line,
                product_id: item.id,
                description: item.name,
                hsn_code: item.hsn ?? "",
                unit: item.unit ?? "nos",
                rate: String(item.base_price ?? 0),
                gst_rate: String(item.gst_rate ?? 18),
              }
            : { ...line, product_id: "" },
      ),
    );
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    setError("");
    const items: CreditNoteItemPayload[] = lines
      .filter((l) => l.description.trim())
      .map((l) => ({
        product_id: l.product_id || null,
        description: l.description.trim(),
        hsn_code: l.hsn_code.trim(),
        unit: l.unit.trim(),
        quantity: Number(l.quantity) || 1,
        rate: l.rate || "0",
        gst_rate: l.gst_rate || "18",
      }));

    if (!buyerName.trim()) {
      setError("Select a customer or enter a buyer name.");
      return;
    }
    if (items.length === 0) {
      setError("Add at least one item to the credit note.");
      return;
    }

    createNote.mutate(
      {
        credit_date: creditDate,
        customer_id: customerId || null,
        invoice_id: invoiceId || null,
        sales_return_id: salesReturnId || null,
        reason: reason.trim(),
        buyer_name: buyerName.trim(),
        buyer_gstin: buyerGstin.trim(),
        place_of_supply: placeOfSupply.trim(),
        notes: notes.trim(),
        items,
      },
      {
        onSuccess: (saved) => void navigate(`${basePath}/${saved.id}`),
        onError: (err) => setError(apiErrorMessage(err, "Could not create credit note.")),
      },
    );
  };

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <Link to={back} className={page.back} aria-label="Back to credit notes">
            <ArrowLeftIcon size={18} />
          </Link>
          <div>
            <h1 className={page.title}>New Credit Note</h1>
            <p className={page.subtitle}>
              Issue from a sales return or invoice, or search and pick a customer for a standalone credit note.
            </p>
          </div>
        </div>
      </header>

      <form id="credit-note-form" onSubmit={onSubmit} className={page.body} noValidate>
        {error && (
          <p className={page.banner} role="alert">
            {error}
          </p>
        )}

        <section className={page.card}>
          <h2 className={page.cardTitle}>Credit Note Details</h2>
          <div className={page.pair}>
            <div className={page.field}>
              <label className={page.label} htmlFor="cn-return">
                Sales Return (optional)
              </label>
              <SearchPicker
                inputId="cn-return"
                items={returnOptions}
                value={returnTyped}
                selectedId={salesReturnId || null}
                noun={{ one: "sales return", many: "sales returns" }}
                emptyHint="Optional"
                onType={(text) => {
                  setReturnTyped(text);
                  if (!text.trim()) setSalesReturnId("");
                }}
                onPick={(opt) => applyReturnSelection(opt.id)}
                meta={(opt) => `${opt.customer} · ${opt.date}`}
                searchText={(opt) => `${opt.name} ${opt.customer}`}
              />
            </div>

            <div className={page.field}>
              <label className={page.label} htmlFor="cn-invoice">
                Invoice (optional)
              </label>
              <SearchPicker
                inputId="cn-invoice"
                items={invoiceOptions}
                value={invoiceTyped}
                selectedId={invoiceId || null}
                noun={{ one: "invoice", many: "invoices" }}
                emptyHint="Optional — leave blank for standalone credit note"
                onType={(text) => {
                  setInvoiceTyped(text);
                  if (!text.trim()) setInvoiceId("");
                }}
                onPick={(opt) => applyInvoiceSelection(opt.id)}
                meta={(opt) => `${opt.buyer} · ${opt.date}`}
                searchText={(opt) => `${opt.name} ${opt.buyer}`}
              />
            </div>

            <div className={page.field}>
              <label className={page.label} htmlFor="cn-customer">
                Customer<span className={page.required}>*</span>
              </label>
              <CustomerPicker
                inputId="cn-customer"
                customers={customers}
                value={buyerName}
                selectedId={customerId || null}
                onType={handleCustomerType}
                onPick={(picked) => {
                  setCustomerId(picked.id);
                  setBuyerName(picked.name);
                  setBuyerGstin(picked.gstin ?? "");
                  setPlaceOfSupply(picked.place_of_supply ?? "");
                }}
                onAddNew={(name) => setAddingCustomer(name)}
              />
            </div>

            <div className={page.field}>
              <label className={page.label} htmlFor="cn-buyer-gstin">
                Buyer GSTIN
              </label>
              <input
                id="cn-buyer-gstin"
                className={page.input}
                type="text"
                value={buyerGstin}
                onChange={(e) => setBuyerGstin(e.target.value.toUpperCase())}
              />
            </div>

            <div className={page.field}>
              <label className={page.label} htmlFor="cn-pos">
                Place of Supply
              </label>
              <input
                id="cn-pos"
                className={page.input}
                type="text"
                value={placeOfSupply}
                onChange={(e) => setPlaceOfSupply(e.target.value)}
                placeholder="e.g. Karnataka"
              />
            </div>

            <div className={page.field}>
              <label className={page.label} htmlFor="cn-date">
                Credit Date
              </label>
              <input
                id="cn-date"
                className={page.input}
                type="date"
                value={creditDate}
                onChange={(e) => setCreditDate(e.target.value)}
              />
            </div>

            <div className={page.field}>
              <label className={page.label} htmlFor="cn-reason">
                Reason
              </label>
              <input
                id="cn-reason"
                className={page.input}
                type="text"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Sales return, price adjustment, billing error…"
              />
            </div>

            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="cn-notes">
                Notes
              </label>
              <textarea
                id="cn-notes"
                className={page.textarea}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                rows={2}
              />
            </div>
          </div>
        </section>

        <section className={page.card}>
          <div className={page.cardHeader}>
            <h2 className={page.cardTitle}>Items & Tax</h2>
            <button
              type="button"
              className={page.btnSecondary}
              onClick={() => setLines((prev) => [...prev, emptyLine()])}
            >
              <PlusIcon size={15} />
              Add Line
            </button>
          </div>

          <div className={listStyles.tableWrap}>
            <table className={listStyles.table}>
              <thead>
                <tr>
                  <th style={{ minWidth: 220 }}>Item</th>
                  <th style={{ minWidth: 200 }}>Description *</th>
                  <th style={{ width: 90 }}>Qty *</th>
                  <th style={{ width: 120 }}>Rate *</th>
                  <th style={{ width: 90 }}>GST %</th>
                  <th className={listStyles.actions} />
                </tr>
              </thead>
              <tbody>
                {lines.map((line, idx) => (
                  <tr key={idx}>
                    <td>
                      <ItemSearch
                        items={catalogItems}
                        selectedId={line.product_id || null}
                        onPick={(id) => handleCatalogPick(idx, id)}
                        onAddNew={(name) => setAddingItem({ idx, name })}
                        aria-label={`Item row ${String(idx + 1)}`}
                      />
                    </td>
                    <td>
                      <input
                        className={page.input}
                        type="text"
                        required
                        value={line.description}
                        onChange={(e) =>
                          setLines((prev) =>
                            prev.map((l, i) => (i === idx ? { ...l, description: e.target.value } : l)),
                          )
                        }
                      />
                    </td>
                    <td>
                      <input
                        className={page.input}
                        type="number"
                        min={1}
                        value={line.quantity}
                        onChange={(e) =>
                          setLines((prev) =>
                            prev.map((l, i) =>
                              i === idx ? { ...l, quantity: Number(e.target.value) || 1 } : l,
                            ),
                          )
                        }
                      />
                    </td>
                    <td>
                      <input
                        className={page.input}
                        type="number"
                        step="0.01"
                        min={0}
                        required
                        value={line.rate}
                        onChange={(e) =>
                          setLines((prev) =>
                            prev.map((l, i) => (i === idx ? { ...l, rate: e.target.value } : l)),
                          )
                        }
                      />
                    </td>
                    <td>
                      <input
                        className={page.input}
                        type="number"
                        step="0.01"
                        min={0}
                        value={line.gst_rate}
                        onChange={(e) =>
                          setLines((prev) =>
                            prev.map((l, i) => (i === idx ? { ...l, gst_rate: e.target.value } : l)),
                          )
                        }
                      />
                    </td>
                    <td className={listStyles.actions}>
                      {lines.length > 1 && (
                        <button
                          type="button"
                          className={page.btnSecondary}
                          onClick={() => setLines((prev) => prev.filter((_, i) => i !== idx))}
                          aria-label="Remove line"
                        >
                          <Trash2Icon size={15} />
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </form>

      <footer className={page.footer}>
        <button
          type="submit"
          form="credit-note-form"
          className={page.btnPrimary}
          disabled={createNote.isPending}
        >
          {createNote.isPending ? "Creating…" : "Create Credit Note"}
        </button>
        <button type="button" className={page.btnSecondary} onClick={() => void navigate(back)}>
          Cancel
        </button>
      </footer>

      <CustomerFormDialog
        initialName={addingCustomer}
        onClose={() => setAddingCustomer(null)}
        onSaved={(saved) => {
          setCustomerId(saved.id);
          setBuyerName(saved.name);
          setBuyerGstin(saved.gstin ?? "");
          setPlaceOfSupply(saved.place_of_supply ?? "");
          setAddingCustomer(null);
        }}
      />

      {addingItem && (
        <NewItemDialog
          initialName={addingItem.name}
          onClose={() => setAddingItem(null)}
          onSaved={(saved) => {
            const targetIdx = addingItem.idx;
            setLines((prev) =>
              prev.map((l, i) =>
                i !== targetIdx
                  ? l
                  : {
                      ...l,
                      product_id: saved.id,
                      description: saved.name,
                      hsn_code: saved.hsn ?? "",
                      unit: saved.unit ?? "nos",
                      rate: String(saved.base_price ?? 0),
                      gst_rate: String(saved.gst_rate ?? 18),
                    },
              ),
            );
            setAddingItem(null);
          }}
        />
      )}
    </div>
  );
}
