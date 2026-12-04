/**
 * NEW / EDIT AMC PLAN (the owner, 2026-12-04), its own page:
 *
 *   Customer and machines   the customer (fixed once the plan is made), then one
 *                           or more of THEIR active machines, picked Zoho's way
 *                           (`MultiPicker`: chips in the box, the list under it)
 *   Contract                type, start and end, service interval, notes
 *   Each visit does         the services and parts a visit does (quantity 1 each;
 *                           a quantity set before is kept)
 *   Planned visits          shown as you type, worked out the server's way: the
 *                           first on the start date, then one every N months
 *
 * The server checks all of it again -- above all NO DOUBLE COVER: a machine in
 * another live plan for part of the period is refused, with that plan named
 * when the person may see it.
 */

import { useMemo, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page, listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useAccess } from "../../../../shell/access";
import { apiErrorMessage } from "../../shared/api/errorMessage";
import { formatDate } from "../../shared/format/date";
import { MultiPicker } from "../../sales/components/MultiPicker";
import { SearchPicker } from "../../sales/components/SearchPicker";
import type { CustomerChoice, Named } from "../assets/api/assets";
import type { AmcFrequency, AmcPlan, AmcPlanInput, AmcType } from "./api/amcPlans";
import {
  useAmcAssetChoices,
  useAmcCustomerChoices,
  useAmcItemChoices,
  useAmcPlans,
  useCreateAmcPlan,
  useUpdateAmcPlan,
} from "./hooks/useAmcPlans";
import {
  AMC_FREQUENCY_LABEL,
  AMC_TYPE_LABEL,
  amcPlanBack,
  amcPlansPath,
  visitDates,
} from "./amcPlanWords";
import styles from "../requests/Requests.module.css";

type Errors = Partial<Record<"customer" | "assets" | "period" | "form", string>>;

interface Fields {
  amc_type: AmcType;
  start_date: string;
  end_date: string;
  frequency: AmcFrequency;
  notes: string;
}

const options = <T extends string>(labels: Record<T, string>) =>
  (Object.keys(labels) as T[]).map((value) => (
    <option key={value} value={value}>
      {labels[value]}
    </option>
  ));

export function AmcPlanFormScreen() {
  const { membership } = useShellContext();
  const { planId } = useParams<{ planId: string }>();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const back = amcPlanBack(search.get("back"), membership.org_slug);
  const list = amcPlansPath(membership.org_slug);
  const { data: plans, isPending } = useAmcPlans();
  const existing = planId ? plans?.find((plan) => plan.id === planId) : undefined;

  if (planId && isPending) {
    return <p className={listStyles.missing}>Loading the AMC plan…</p>;
  }
  if (planId && !existing) {
    return (
      <p className={listStyles.missing} role="status">
        That AMC plan does not exist.{" "}
        <Link to={back} className={listStyles.linkButton}>
          Go back
        </Link>
      </p>
    );
  }

  return (
    <AmcPlanForm
      key={planId ?? "new"}
      existing={existing}
      onCancel={() => void navigate(back)}
      // A new plan opens beside the list; an edit goes back where it came from.
      onSaved={(saved) => void navigate(existing ? back : `${list}/${saved.id}`)}
    />
  );
}

function AmcPlanForm({
  existing,
  onCancel,
  onSaved,
}: {
  existing: AmcPlan | undefined;
  onCancel: () => void;
  onSaved: (saved: AmcPlan) => void;
}) {
  const access = useAccess();
  const cancelled = existing?.status === "CANCELLED";
  const allowed =
    access.can(existing ? "dms.amc_plan.update" : "dms.amc_plan.create") && !cancelled;
  const bannerRef = useRef<HTMLParagraphElement>(null);
  const [errors, setErrors] = useState<Errors>({});

  const [customer, setCustomer] = useState<Named | null>(existing?.customer ?? null);
  const [customerTyped, setCustomerTyped] = useState(existing?.customer.name ?? "");
  const { data: customers } = useAmcCustomerChoices(customer ? "" : customerTyped);
  const { data: assetChoices } = useAmcAssetChoices(customer?.id ?? null);
  const { data: itemChoices } = useAmcItemChoices();

  const [assetIds, setAssetIds] = useState<string[]>(existing?.assets.map((a) => a.id) ?? []);
  const [itemIds, setItemIds] = useState<string[]>(
    existing?.items.flatMap((line) => (line.product_id ? [line.product_id] : [])) ?? [],
  );
  const [fields, setFields] = useState<Fields>({
    amc_type: existing?.amc_type ?? "COMPREHENSIVE",
    start_date: existing?.start_date ?? "",
    end_date: existing?.end_date ?? "",
    frequency: existing?.frequency ?? "QUARTERLY",
    notes: existing?.notes ?? "",
  });

  const create = useCreateAmcPlan();
  const update = useUpdateAmcPlan();
  const saving = create.isPending || update.isPending;

  // The plan's own machines and items stay pickable on Edit even if the lists
  // no longer offer them (a machine made inactive, an item no longer sold).
  const machines = useMemo(() => {
    const offered = assetChoices ?? [];
    const kept = (existing?.assets ?? []).filter((a) => !offered.some((o) => o.id === a.id));
    return [...offered, ...kept];
  }, [assetChoices, existing]);
  const items = useMemo(() => {
    const offered = (itemChoices ?? []).map((item) => ({
      id: item.id,
      name: item.name,
      kind: item.item_type === "SERVICE" ? "Service" : "Part",
    }));
    const kept = (existing?.items ?? [])
      .filter((line) => line.product_id && !offered.some((o) => o.id === line.product_id))
      .map((line) => ({ id: line.product_id ?? "", name: line.item_name, kind: "" }));
    return [...offered, ...kept];
  }, [itemChoices, existing]);

  const planned = visitDates(fields.start_date, fields.end_date, fields.frequency);
  const visitsDone = existing?.visits.filter((v) => v.status !== "PLANNED") ?? [];

  const set = <K extends keyof Fields>(key: K, value: Fields[K]) => {
    setFields((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, period: undefined, form: undefined }));
  };

  const pickCustomer = (picked: CustomerChoice) => {
    setCustomer(picked);
    setCustomerTyped(picked.name);
    // Another customer's machines do not go with this one.
    setAssetIds([]);
    setErrors((current) => ({ ...current, customer: undefined }));
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    const found: Errors = {};
    if (!customer) found.customer = "Choose the customer the AMC is with.";
    if (assetIds.length === 0) found.assets = "Pick the machines the AMC covers (at least one).";
    if (!fields.start_date || !fields.end_date) {
      found.period = "Give the AMC's start and end dates.";
    } else if (fields.end_date < fields.start_date) {
      found.period = "The AMC cannot end before it starts.";
    }
    setErrors(found);
    if (Object.keys(found).length > 0 || !customer) return;

    const quantities = new Map(
      (existing?.items ?? []).map((line) => [line.product_id ?? "", line.quantity]),
    );
    // The customer is fixed once made: only a new plan sends it.
    const input: Omit<AmcPlanInput, "customer_id"> = {
      asset_ids: assetIds,
      amc_type: fields.amc_type,
      start_date: fields.start_date,
      end_date: fields.end_date,
      frequency: fields.frequency,
      notes: fields.notes.trim(),
      items: itemIds.map((id) => ({ product_id: id, quantity: quantities.get(id) ?? 1 })),
    };
    const onError = (err: unknown) => {
      setErrors({ form: apiErrorMessage(err, "The AMC plan was not saved. Please try again.") });
      requestAnimationFrame(() => bannerRef.current?.scrollIntoView({ block: "start" }));
    };
    if (existing) {
      update.mutate({ planId: existing.id, input }, { onSuccess: onSaved, onError });
    } else {
      create.mutate({ customer_id: customer.id, ...input }, { onSuccess: onSaved, onError });
    }
  };

  const fieldError = (key: keyof Errors) =>
    errors[key] ? (
      <p id={`amc-${key}-error`} className={page.fieldError} role="alert">
        {errors[key]}
      </p>
    ) : null;

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <button type="button" className={page.back} onClick={onCancel} aria-label="Back">
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>
              {existing ? `Edit ${existing.amc_no}` : "New AMC Plan"}
            </h1>
            <p className={page.subtitle}>
              A maintenance contract: which machines, for how long, and how often they are
              serviced.
            </p>
          </div>
        </div>
      </header>

      <form id="amc-plan-form" className={page.body} onSubmit={handleSubmit} noValidate>
        {!allowed && (
          <p className={page.notice}>
            {cancelled
              ? "This AMC plan is cancelled. Restore it to change it."
              : `You can view AMC plans but not ${existing ? "edit" : "make"} them.`}
          </p>
        )}
        {errors.form && (
          <p ref={bannerRef} className={page.banner} role="alert">
            {errors.form}
          </p>
        )}

        {/* ---- Whose machines ---- */}
        <section className={page.card} aria-labelledby="amc-card-customer">
          <h2 id="amc-card-customer" className={page.cardTitle}>
            Customer and machines
          </h2>
          <div className={page.pair}>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="amc-customer">
                Customer<span className={page.required}>*</span>
              </label>
              <SearchPicker
                items={customers}
                value={customerTyped}
                selectedId={customer?.id ?? null}
                onType={(text) => {
                  setCustomerTyped(text);
                  setCustomer(null);
                  setAssetIds([]);
                }}
                onPick={pickCustomer}
                meta={(choice) =>
                  [choice.shipping_address.city, choice.shipping_address.state]
                    .filter(Boolean)
                    .join(", ")
                }
                noun={{ one: "customer", many: "customers" }}
                inputId="amc-customer"
                disabled={Boolean(existing)}
              />
              {fieldError("customer") ??
                (existing && (
                  <p className={page.hint}>The customer of a plan cannot change.</p>
                ))}
            </div>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="amc-assets">
                Machines covered<span className={page.required}>*</span>
              </label>
              <MultiPicker
                items={machines}
                selectedIds={assetIds}
                onChange={(ids) => {
                  setAssetIds(ids);
                  setErrors((current) => ({ ...current, assets: undefined }));
                }}
                meta={(asset) => [asset.serial_number, asset.item_name].filter(Boolean).join(" · ")}
                noun={{ one: "machine", many: "machines" }}
                inputId="amc-assets"
                disabled={!customer}
                invalid={Boolean(errors.assets)}
                describedBy={errors.assets ? "amc-assets-error" : undefined}
                emptyHint={
                  !customer
                    ? "Pick the customer first."
                    : machines.length === 0
                      ? `${customer.name} has no active machines. Add the asset first.`
                      : "The customer's machines this AMC covers."
                }
              />
              {fieldError("assets")}
            </div>
          </div>
        </section>

        {/* ---- The contract ---- */}
        <section className={page.card} aria-labelledby="amc-card-contract">
          <h2 id="amc-card-contract" className={page.cardTitle}>
            Contract
          </h2>
          <div className={page.pair}>
            <div className={page.field}>
              <label className={page.label} htmlFor="amc-type">
                AMC type
              </label>
              <select
                id="amc-type"
                className={page.select}
                value={fields.amc_type}
                onChange={(event) => set("amc_type", event.target.value as AmcType)}
              >
                {options(AMC_TYPE_LABEL)}
              </select>
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="amc-frequency">
                Service interval
              </label>
              <select
                id="amc-frequency"
                className={page.select}
                value={fields.frequency}
                onChange={(event) => set("frequency", event.target.value as AmcFrequency)}
              >
                {options(AMC_FREQUENCY_LABEL)}
              </select>
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="amc-start">
                Start date<span className={page.required}>*</span>
              </label>
              <input
                id="amc-start"
                type="date"
                className={page.input}
                value={fields.start_date}
                onChange={(event) => set("start_date", event.target.value)}
              />
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="amc-end">
                End date<span className={page.required}>*</span>
              </label>
              <input
                id="amc-end"
                type="date"
                className={page.input}
                min={fields.start_date || undefined}
                value={fields.end_date}
                onChange={(event) => set("end_date", event.target.value)}
              />
            </div>
            {errors.period && <div className={page.fieldWide}>{fieldError("period")}</div>}
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="amc-notes">
                Notes
              </label>
              <textarea
                id="amc-notes"
                className={page.textarea}
                rows={3}
                value={fields.notes}
                placeholder="e.g. Filters included; gate code 4411"
                onChange={(event) => set("notes", event.target.value)}
              />
            </div>
          </div>
        </section>

        {/* ---- What each visit does ---- */}
        <section className={page.card} aria-labelledby="amc-card-items">
          <h2 id="amc-card-items" className={page.cardTitle}>
            Each visit does
          </h2>
          <div className={page.field}>
            <label className={page.label} htmlFor="amc-items">
              Services and parts
            </label>
            <MultiPicker
              items={items}
              selectedIds={itemIds}
              onChange={setItemIds}
              meta={(item) => item.kind}
              noun={{ one: "item", many: "items" }}
              inputId="amc-items"
              emptyHint="Optional: what each visit's work order will carry, e.g. Quarterly service."
            />
          </div>
        </section>

        {/* ---- The visits, as they will be planned ---- */}
        <section className={page.card} aria-labelledby="amc-card-visits">
          <h2 id="amc-card-visits" className={page.cardTitle}>
            Planned visits
          </h2>
          {planned.length === 0 ? (
            <p className={page.hint}>Give the start and end dates to see the visits.</p>
          ) : (
            <>
              <p className={page.hint}>
                {planned.length === 1 ? "1 visit" : `${String(planned.length)} visits`}:
                the first on the start date, then{" "}
                {AMC_FREQUENCY_LABEL[fields.frequency].toLowerCase()}.
                {visitsDone.length > 0 &&
                  " Visits already done or skipped stay as they are; only planned ones move."}
              </p>
              <ol className={styles.chips} aria-label="Planned visit dates">
                {planned.map((due, index) => (
                  <li key={due} className={styles.chip}>
                    {`${String(index + 1)}. ${formatDate(due)}`}
                  </li>
                ))}
              </ol>
            </>
          )}
        </section>
      </form>

      <footer className={page.footer}>
        <button
          type="submit"
          form="amc-plan-form"
          className={page.btnPrimary}
          disabled={saving || !allowed}
        >
          {saving ? "Saving…" : "Save AMC Plan"}
        </button>
        <button type="button" className={page.btnSecondary} onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </footer>
    </div>
  );
}
