/**
 * NEW / EDIT AMC PLAN -- THE CONTRACT ONLY (the owner, 2026-12-04; split
 * 2026-12-07), its own page:
 *
 *   Customer and assets   the customer (fixed once the plan is made), then one
 *                         or more of THEIR active assets, picked Zoho's way
 *                         (`MultiPicker`: chips in the box, the list under it)
 *   Contract              the AMC TYPE (the organisation's own, 2026-12-07),
 *                         TENURE and start date -- the END DATE is worked out
 *                         and only shown -- and notes
 *   Clauses               the type's clauses, filled in when the type is picked
 *                         and changed here for this customer; the plan keeps
 *                         its own copy
 *
 * How often each asset is serviced, its visits and what they do are SCHEDULED
 * MAINTENANCE's. The server checks all of it again -- above all NO DOUBLE
 * COVER: an asset in another live plan for part of the period is refused, with
 * that plan named when the person may see it.
 */

import { useMemo, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page, listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useServiceAccess } from "../../../../shared/appContext";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import { formatDate } from "../../../../shared/format/date";
import { MultiPicker } from "../../../../shared/components/MultiPicker";
import { SearchPicker } from "../../../../shared/components/SearchPicker";
import type { CustomerChoice, Named } from "../assets/api/assets";
import type { AmcPlan, AmcPlanInput, AmcTenure } from "./api/amcPlans";
import { ClausesEditor } from "../../../../shared/components/ClausesEditor";
import {
  useAmcAssetChoices,
  useAmcCustomerChoices,
  useAmcPlans,
  useAmcTypeChoices,
  useCreateAmcPlan,
  useUpdateAmcPlan,
} from "./hooks/useAmcPlans";
import {
  AMC_TENURES,
  coversWord,
  amcPlanBack,
  amcPlansPath,
  tenureEnd,
} from "./amcPlanWords";
import { OwnerField, useOwnerPick } from "../../../../shared/components/OwnerField";

type Errors = Partial<Record<"customer" | "assets" | "type" | "period" | "form", string>>;

interface Fields {
  start_date: string;
  tenure_months: AmcTenure;
  notes: string;
}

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
  const owner = useOwnerPick("sms", existing?.owner, existing?.territory_id);
  const access = useServiceAccess();
  const cancelled = existing?.status === "CANCELLED";
  const allowed =
    access.can(existing ? "dms.amc_plan.update" : "dms.amc_plan.create") && !cancelled;
  const bannerRef = useRef<HTMLParagraphElement>(null);
  const [errors, setErrors] = useState<Errors>({});

  const [customer, setCustomer] = useState<Named | null>(existing?.customer ?? null);
  const [customerTyped, setCustomerTyped] = useState(existing?.customer.name ?? "");
  const { data: customers } = useAmcCustomerChoices(customer ? "" : customerTyped);
  const { data: assetChoices } = useAmcAssetChoices(customer?.id ?? null);

  const [assetIds, setAssetIds] = useState<string[]>(existing?.assets.map((a) => a.id) ?? []);
  // THE ORGANISATION'S OWN TYPES (2026-12-07): the active ones filed at the
  // plan's territory or above it (2026-12-08), plus the plan's own if it has
  // since been made inactive (a plan may keep it).
  const { data: typeChoices } = useAmcTypeChoices(existing?.id ?? null);
  const types = useMemo(() => {
    const offered = typeChoices ?? [];
    const own = existing?.plan_type;
    return own && !offered.some((t) => t.id === own.id)
      ? [...offered, { ...own, description: "", clauses: [] }]
      : offered;
  }, [typeChoices, existing]);
  const [planTypeId, setPlanTypeId] = useState(existing?.plan_type.id ?? "");
  const pickedType = types.find((t) => t.id === planTypeId);
  const [clauses, setClauses] = useState<string[]>(
    existing?.clauses.map((clause) => clause.text) ?? [],
  );

  /** A newly picked type brings its clauses (the copy is then the plan's own). */
  const pickType = (id: string) => {
    setPlanTypeId(id);
    setClauses(types.find((t) => t.id === id)?.clauses.map((clause) => clause.text) ?? []);
    setErrors((current) => ({ ...current, type: undefined }));
  };

  const [fields, setFields] = useState<Fields>({
    start_date: existing?.start_date ?? "",
    tenure_months: existing?.tenure_months ?? 12,
    notes: existing?.notes ?? "",
  });

  const create = useCreateAmcPlan();
  const update = useUpdateAmcPlan();
  const saving = create.isPending || update.isPending;

  // The plan's own assets stay pickable on Edit even if the list no longer
  // offers them (an asset made inactive).
  const assets = useMemo(() => {
    const offered = assetChoices ?? [];
    const kept = (existing?.assets ?? []).filter((a) => !offered.some((o) => o.id === a.id));
    return [...offered, ...kept];
  }, [assetChoices, existing]);

  // Worked out, never typed (the owner, 2026-12-04); the server does the same sum.
  const endDate = tenureEnd(fields.start_date, fields.tenure_months);

  const set = <K extends keyof Fields>(key: K, value: Fields[K]) => {
    setFields((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, period: undefined, form: undefined }));
  };

  const pickCustomer = (picked: CustomerChoice) => {
    setCustomer(picked);
    setCustomerTyped(picked.name);
    // Another customer's assets do not go with this one.
    setAssetIds([]);
    setErrors((current) => ({ ...current, customer: undefined }));
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    const found: Errors = {};
    if (!customer) found.customer = "Choose the customer the AMC is with.";
    if (assetIds.length === 0) found.assets = "Pick the assets the AMC covers (at least one).";
    if (!planTypeId) found.type = "Choose the AMC type.";
    if (!fields.start_date) found.period = "Give the AMC's start date.";
    setErrors(found);
    if (Object.keys(found).length > 0 || !customer) return;

    // The customer is fixed once made: only a new plan sends it.
    const input: Omit<AmcPlanInput, "customer_id"> = {
      ...owner.body,
      asset_ids: assetIds,
      plan_type_id: planTypeId,
      clauses: clauses.map((clause) => clause.trim()).filter(Boolean),
      start_date: fields.start_date,
      tenure_months: fields.tenure_months,
      notes: fields.notes.trim(),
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
              A maintenance contract: which assets, and for how long.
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

        {/* ---- Whose assets ---- */}
        <section className={page.card} aria-labelledby="amc-card-customer">
          <h2 id="amc-card-customer" className={page.cardTitle}>
            Customer and assets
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
                Assets<span className={page.required}>*</span>
              </label>
              <MultiPicker
                items={assets}
                selectedIds={assetIds}
                onChange={(ids) => {
                  setAssetIds(ids);
                  setErrors((current) => ({ ...current, assets: undefined }));
                }}
                meta={(asset) => [asset.serial_number, asset.item_name].filter(Boolean).join(" · ")}
                noun={{ one: "asset", many: "assets" }}
                inputId="amc-assets"
                disabled={!customer}
                invalid={Boolean(errors.assets)}
                describedBy={errors.assets ? "amc-assets-error" : undefined}
                emptyHint={
                  !customer
                    ? "Pick the customer first."
                    : assets.length === 0
                      ? `${customer.name} has no active assets. Add the asset first.`
                      : "The customer's assets this AMC covers."
                }
              />
              {fieldError("assets")}
            </div>
          </div>
          <OwnerField
            module="sms"
            id="amc-owner"
            value={owner.value}
            onChange={owner.setValue}
            current={existing?.owner}
            territoryId={existing?.territory_id}
          />
        </section>

        {/* ---- The contract ---- */}
        <section className={page.card} aria-labelledby="amc-card-contract">
          <h2 id="amc-card-contract" className={page.cardTitle}>
            Contract
          </h2>
          <div className={page.pair}>
            <div className={page.field}>
              <label className={page.label} htmlFor="amc-type">
                AMC type<span className={page.required}>*</span>
              </label>
              <select
                id="amc-type"
                className={page.select}
                value={planTypeId}
                aria-invalid={errors.type ? true : undefined}
                aria-describedby="amc-type-hint"
                onChange={(event) => pickType(event.target.value)}
              >
                <option value="" disabled>
                  Choose a type
                </option>
                {types.map((type) => (
                  <option key={type.id} value={type.id}>
                    {type.is_active ? type.name : `${type.name} (inactive)`}
                  </option>
                ))}
              </select>
              {fieldError("type") ?? (
                <p id="amc-type-hint" className={page.hint}>
                  {pickedType
                    ? `${coversWord(pickedType.covers_parts)}.${pickedType.description ? ` ${pickedType.description}` : ""}`
                    : "Types are managed in DMS settings → Masters → AMC Types."}
                </p>
              )}
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="amc-tenure">
                AMC tenure
              </label>
              <select
                id="amc-tenure"
                className={page.select}
                value={fields.tenure_months}
                onChange={(event) =>
                  set("tenure_months", Number(event.target.value) as AmcTenure)
                }
              >
                {AMC_TENURES.map((tenure) => (
                  <option key={tenure.months} value={tenure.months}>
                    {tenure.label}
                  </option>
                ))}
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
                End date
              </label>
              <input
                id="amc-end"
                className={page.input}
                readOnly
                value={endDate ? formatDate(endDate) : ""}
                placeholder="Worked out from the start date"
                aria-describedby="amc-end-hint"
              />
              <p id="amc-end-hint" className={page.hint}>
                The start date plus the tenure; it cannot be typed.
              </p>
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

        {/* ---- Clauses: the type's, as changed for this customer ---- */}
        <section className={page.card} aria-labelledby="amc-card-clauses">
          <h2 id="amc-card-clauses" className={page.cardTitle}>
            Clauses
          </h2>
          <p className={page.hint}>
            Filled in from the AMC type when it is picked -- picking another type replaces
            them. Changes here are this plan's only; the type is not touched.
          </p>
          <ClausesEditor
            clauses={clauses}
            onChange={setClauses}
            idPrefix="amc-clause"
            emptyHint={planTypeId ? "This type has no clauses. Add any for this plan." : "Pick the AMC type first."}
          />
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
