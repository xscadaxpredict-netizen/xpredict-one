/**
 * NEW / EDIT SCHEDULED MAINTENANCE (the owner, 2026-12-07), its own page:
 *
 *   AMC plan and asset     the customer, then one of THEIR LIVE AMC plans, then
 *                          ONE of that plan's assets -- all three fixed once made
 *   Schedule               how often and the first visit (the plan's start unless
 *                          changed; inside the plan's period), and the
 *                          RESPONSIBLE PERSON (2026-12-08): the daily run makes
 *                          each visit's work order in their name, two days before
 *   Work order template    summary, type, priority, description, and INSIDE IT
 *                          the services and parts -- the work order's own line
 *                          table (`LineItemsCard itemsOnly`, the owner,
 *                          2026-12-07: "match them"); each work order locks the
 *                          catalogue's base price when it is made
 *   Appointment template   start and end time and notes. NO TECHNICIAN: each
 *                          visit's appointment is made unassigned
 *   Visits                 the dates, shown before saving, worked out the
 *                          server's way (`visitDates`)
 *
 * The server checks all of it again: a live plan, the plan's asset, the first
 * visit inside the period, plan and asset fixed.
 */

import { useMemo, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page, listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useAccess } from "../../../../shell/access";
import { apiErrorMessage } from "../../shared/api/errorMessage";
import { formatDate } from "../../shared/format/date";
import type { QuotationItem } from "../../sales/api/types";
import { LineItemsCard } from "../../sales/components/LineItemsCard";
import { SearchPicker } from "../../sales/components/SearchPicker";
import type { AmcFrequency } from "../amc-plans/api/amcPlans";
import { AMC_FREQUENCY_LABEL, visitDates } from "../amc-plans/amcPlanWords";
import type { CustomerChoice, Named } from "../assets/api/assets";
import type { RequestPriority, RequestType } from "../requests/api/requests";
import { PRIORITY_LABEL, REQUEST_TYPE_LABEL } from "../requests/requestWords";
import type {
  MaintenancePlanChoice,
  MaintenanceSchedule,
  MaintenanceScheduleInput,
} from "./api/maintenanceSchedules";
import {
  useCreateMaintenanceSchedule,
  useMaintenanceAssetChoices,
  useMaintenanceCustomerChoices,
  useMaintenanceItemChoices,
  useMaintenancePlanChoices,
  useMaintenanceResponsibleChoices,
  useMaintenanceSchedules,
  useUpdateMaintenanceSchedule,
} from "./hooks/useMaintenanceSchedules";
import { maintenanceBack, maintenancePath } from "./maintenanceWords";
import requestStyles from "../requests/Requests.module.css";

type Errors = Partial<
  Record<"customer" | "plan" | "asset" | "summary" | "first" | "times" | "lines" | "form", string>
>;

interface Fields {
  frequency: AmcFrequency;
  first_visit_date: string;
  summary: string;
  description: string;
  work_type: RequestType;
  priority: RequestPriority;
  start_time: string;
  end_time: string;
  appointment_notes: string;
}

/** The plan the form is working under: its number and period. */
type PlanInHand = Pick<MaintenancePlanChoice, "id" | "amc_no" | "start_date" | "end_date">;

const options = <T extends string>(labels: Record<T, string>) =>
  (Object.keys(labels) as T[]).map((value) => (
    <option key={value} value={value}>
      {labels[value]}
    </option>
  ));

export function MaintenanceFormScreen() {
  const { membership } = useShellContext();
  const { scheduleId } = useParams<{ scheduleId: string }>();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const back = maintenanceBack(search.get("back"), membership.org_slug);
  const list = maintenancePath(membership.org_slug);
  const { data: schedules, isPending } = useMaintenanceSchedules();
  const existing = scheduleId ? schedules?.find((s) => s.id === scheduleId) : undefined;

  if (scheduleId && isPending) {
    return <p className={listStyles.missing}>Loading the scheduled maintenance…</p>;
  }
  if (scheduleId && !existing) {
    return (
      <p className={listStyles.missing} role="status">
        That scheduled maintenance does not exist.{" "}
        <Link to={back} className={listStyles.linkButton}>
          Go back
        </Link>
      </p>
    );
  }

  return (
    <MaintenanceForm
      key={scheduleId ?? "new"}
      existing={existing}
      onCancel={() => void navigate(back)}
      // A new one opens beside the list; an edit goes back where it came from.
      onSaved={(saved) => void navigate(existing ? back : `${list}/${saved.id}`)}
    />
  );
}

function MaintenanceForm({
  existing,
  onCancel,
  onSaved,
}: {
  existing: MaintenanceSchedule | undefined;
  onCancel: () => void;
  onSaved: (saved: MaintenanceSchedule) => void;
}) {
  const access = useAccess();
  const { me } = useShellContext();
  const cancelled = existing?.status === "CANCELLED";
  const allowed =
    access.can(existing ? "dms.maintenance_schedule.update" : "dms.maintenance_schedule.create") &&
    !cancelled;
  const bannerRef = useRef<HTMLParagraphElement>(null);
  const [errors, setErrors] = useState<Errors>({});

  // ---- Customer, then plan, then asset (all fixed once made) ----
  const [customer, setCustomer] = useState<Named | null>(existing?.customer ?? null);
  const [customerTyped, setCustomerTyped] = useState(existing?.customer.name ?? "");
  const { data: customers } = useMaintenanceCustomerChoices(customer ? "" : customerTyped);

  const [plan, setPlan] = useState<PlanInHand | null>(existing?.plan ?? null);
  const [planTyped, setPlanTyped] = useState(existing?.plan.amc_no ?? "");
  const { data: planChoices } = useMaintenancePlanChoices(existing ? null : (customer?.id ?? null));
  const plans = useMemo(
    () => (planChoices ?? []).map((choice) => ({ ...choice, name: choice.amc_no })),
    [planChoices],
  );

  const [asset, setAsset] = useState<Named | null>(existing?.asset ?? null);
  const [assetTyped, setAssetTyped] = useState(existing?.asset.name ?? "");
  const { data: assetChoices } = useMaintenanceAssetChoices(existing ? null : (plan?.id ?? null));

  const { data: itemChoices } = useMaintenanceItemChoices();

  // WHO THE DAILY RUN MAKES EACH VISIT IN THE NAME OF (2026-12-08): somebody
  // who can see the plan's territory. Whoever saves it, unless changed.
  const { data: responsibleChoices } = useMaintenanceResponsibleChoices(plan?.id ?? null);
  const [responsibleId, setResponsibleId] = useState(existing?.responsible?.id ?? "");
  const shownResponsible =
    responsibleId ||
    (responsibleChoices?.some((person) => person.user_id === me.id) ? me.id : "");

  const [fields, setFields] = useState<Fields>({
    frequency: existing?.frequency ?? "QUARTERLY",
    first_visit_date: existing?.first_visit_date ?? "",
    summary: existing?.summary ?? "",
    description: existing?.description ?? "",
    work_type: existing?.work_type ?? "GENERAL_SERVICE",
    priority: existing?.priority ?? "MEDIUM",
    start_time: existing?.start_time ?? "",
    end_time: existing?.end_time ?? "",
    appointment_notes: existing?.appointment_notes ?? "",
  });
  // SERVICES & PARTS: the work order's own line table (the owner, 2026-12-07).
  const [lines, setLines] = useState<QuotationItem[]>(() =>
    (existing?.items ?? []).map((line) => ({ ...line })),
  );

  const create = useCreateMaintenanceSchedule();
  const update = useUpdateMaintenanceSchedule();
  const saving = create.isPending || update.isPending;

  // The first visit is the plan's start unless changed; the visits are worked
  // out the server's way, inside the plan's period.
  const firstVisit = fields.first_visit_date || plan?.start_date || "";
  const planned = plan ? visitDates(firstVisit, plan.end_date, fields.frequency) : [];

  const set = <K extends keyof Fields>(key: K, value: Fields[K]) => {
    setFields((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, first: undefined, times: undefined, form: undefined }));
  };

  const pickCustomer = (picked: CustomerChoice) => {
    setCustomer(picked);
    setCustomerTyped(picked.name);
    // Another customer's plans and assets do not go with this one.
    setPlan(null);
    setPlanTyped("");
    setAsset(null);
    setAssetTyped("");
    setErrors((current) => ({ ...current, customer: undefined }));
  };

  const pickPlan = (picked: MaintenancePlanChoice) => {
    setPlan(picked);
    setPlanTyped(picked.amc_no);
    setAsset(null);
    setAssetTyped("");
    // A new plan's period: the first visit starts on its start again.
    set("first_visit_date", "");
    setErrors((current) => ({ ...current, plan: undefined }));
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    const found: Errors = {};
    if (!customer) found.customer = "Choose the customer.";
    if (!plan) found.plan = "Choose the AMC plan.";
    if (!asset) found.asset = "Choose the asset to service.";
    if (!fields.summary.trim()) found.summary = "The work order template needs a summary.";
    if (plan && firstVisit && (firstVisit < plan.start_date || firstVisit > plan.end_date)) {
      found.first = `The first visit must fall inside ${plan.amc_no}'s period (${formatDate(plan.start_date)} to ${formatDate(plan.end_date)}).`;
    }
    if (fields.start_time && fields.end_time && fields.end_time <= fields.start_time) {
      found.times = "The appointment ends after it starts.";
    }
    // EVERY LINE IS AN ITEM, as on a work order.
    if (lines.some((line) => !line.product_id || line.quantity < 1)) {
      found.lines =
        "Every line needs an item (pick one, or type its name to add a new one) and a quantity of at least 1.";
    }
    setErrors(found);
    if (Object.keys(found).length > 0 || !plan || !asset) return;

    const input = {
      frequency: fields.frequency,
      first_visit_date: firstVisit || null,
      summary: fields.summary.trim(),
      description: fields.description.trim(),
      work_type: fields.work_type,
      priority: fields.priority,
      start_time: fields.start_time || null,
      end_time: fields.end_time || null,
      appointment_notes: fields.appointment_notes.trim(),
      ...(shownResponsible ? { responsible_user_id: shownResponsible } : {}),
      items: lines.map((line) => ({
        product_id: line.product_id ?? "",
        description: line.description,
        hsn: line.hsn,
        unit: line.unit,
        base_price: line.base_price,
        margin: line.margin,
        gst_rate: line.gst_rate,
        quantity: line.quantity,
      })),
    };
    const onError = (err: unknown) => {
      setErrors({
        form: apiErrorMessage(err, "The scheduled maintenance was not saved. Please try again."),
      });
      requestAnimationFrame(() => bannerRef.current?.scrollIntoView({ block: "start" }));
    };
    if (existing) {
      // The plan and the asset are fixed once made: an edit does not send them.
      update.mutate({ scheduleId: existing.id, input }, { onSuccess: onSaved, onError });
    } else {
      const full: MaintenanceScheduleInput = { plan_id: plan.id, asset_id: asset.id, ...input };
      create.mutate(full, { onSuccess: onSaved, onError });
    }
  };

  const fieldError = (key: keyof Errors) =>
    errors[key] ? (
      <p id={`sm-${key}-error`} className={page.fieldError} role="alert">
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
              {existing ? `Edit ${existing.sm_no}` : "New Scheduled Maintenance"}
            </h1>
            <p className={page.subtitle}>
              Service an asset under an AMC plan, this often, the same way each time.
            </p>
          </div>
        </div>
      </header>

      <form id="maintenance-form" className={page.body} onSubmit={handleSubmit} noValidate>
        {!allowed && (
          <p className={page.notice}>
            {cancelled
              ? "This scheduled maintenance is cancelled. Restore it to change it."
              : `You can view scheduled maintenance but not ${existing ? "edit" : "make"} it.`}
          </p>
        )}
        {errors.form && (
          <p ref={bannerRef} className={page.banner} role="alert">
            {errors.form}
          </p>
        )}

        {/* ---- Which asset, under which plan ---- */}
        <section className={page.card} aria-labelledby="sm-card-plan">
          <h2 id="sm-card-plan" className={page.cardTitle}>
            AMC plan and asset
          </h2>
          <div className={page.pair}>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="sm-customer">
                Customer<span className={page.required}>*</span>
              </label>
              <SearchPicker
                items={customers}
                value={customerTyped}
                selectedId={customer?.id ?? null}
                onType={(text) => {
                  setCustomerTyped(text);
                  setCustomer(null);
                  setPlan(null);
                  setPlanTyped("");
                  setAsset(null);
                  setAssetTyped("");
                }}
                onPick={pickCustomer}
                meta={(choice) =>
                  [choice.shipping_address.city, choice.shipping_address.state]
                    .filter(Boolean)
                    .join(", ")
                }
                noun={{ one: "customer", many: "customers" }}
                inputId="sm-customer"
                disabled={Boolean(existing)}
              />
              {fieldError("customer")}
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="sm-plan">
                AMC plan<span className={page.required}>*</span>
              </label>
              <SearchPicker
                items={plans}
                value={planTyped}
                selectedId={plan?.id ?? null}
                onType={(text) => {
                  setPlanTyped(text);
                  setPlan(null);
                  setAsset(null);
                  setAssetTyped("");
                }}
                onPick={pickPlan}
                meta={(choice) =>
                  `${formatDate(choice.start_date)} – ${formatDate(choice.end_date)}`
                }
                noun={{ one: "AMC plan", many: "AMC plans" }}
                inputId="sm-plan"
                disabled={Boolean(existing) || !customer}
                emptyHint={
                  !customer
                    ? "Pick the customer first."
                    : plans.length === 0 && planChoices
                      ? `${customer.name} has no live AMC plan. Make one first.`
                      : "One of the customer's live AMC plans."
                }
              />
              {fieldError("plan")}
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="sm-asset">
                Asset<span className={page.required}>*</span>
              </label>
              <SearchPicker
                items={assetChoices}
                value={assetTyped}
                selectedId={asset?.id ?? null}
                onType={(text) => {
                  setAssetTyped(text);
                  setAsset(null);
                }}
                onPick={(picked) => {
                  setAsset(picked);
                  setAssetTyped(picked.name);
                  setErrors((current) => ({ ...current, asset: undefined }));
                }}
                meta={(choice) =>
                  [choice.serial_number, choice.item_name].filter(Boolean).join(" · ")
                }
                noun={{ one: "asset", many: "assets" }}
                inputId="sm-asset"
                disabled={Boolean(existing) || !plan}
                emptyHint={plan ? "One of the assets the plan covers." : "Pick the AMC plan first."}
              />
              {fieldError("asset")}
            </div>
            {existing && (
              <p className={`${page.hint} ${page.fieldWide}`}>
                The plan and the asset of a scheduled maintenance cannot change. To service
                another asset, make a new one.
              </p>
            )}
          </div>
        </section>

        {/* ---- How often ---- */}
        <section className={page.card} aria-labelledby="sm-card-schedule">
          <h2 id="sm-card-schedule" className={page.cardTitle}>
            Schedule
          </h2>
          <div className={page.pair}>
            <div className={page.field}>
              <label className={page.label} htmlFor="sm-frequency">
                How often
              </label>
              <select
                id="sm-frequency"
                className={page.select}
                value={fields.frequency}
                onChange={(event) => set("frequency", event.target.value as AmcFrequency)}
              >
                {options(AMC_FREQUENCY_LABEL)}
              </select>
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="sm-first">
                First visit
              </label>
              <input
                id="sm-first"
                type="date"
                className={page.input}
                value={firstVisit}
                min={plan?.start_date}
                max={plan?.end_date}
                disabled={!plan}
                aria-invalid={errors.first ? true : undefined}
                aria-describedby="sm-first-hint"
                onChange={(event) => set("first_visit_date", event.target.value)}
              />
              <p id="sm-first-hint" className={page.hint}>
                {plan
                  ? `The plan's start unless changed; inside ${formatDate(plan.start_date)} – ${formatDate(plan.end_date)}.`
                  : "Pick the AMC plan first."}
              </p>
              {fieldError("first")}
            </div>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="sm-responsible">
                Responsible person
              </label>
              <select
                id="sm-responsible"
                className={page.select}
                value={shownResponsible}
                disabled={!plan || !responsibleChoices}
                aria-describedby="sm-responsible-hint"
                onChange={(event) => setResponsibleId(event.target.value)}
              >
                {!plan && <option value="">Pick the AMC plan first</option>}
                {plan && !shownResponsible && <option value="">You (whoever saves it)</option>}
                {existing?.responsible &&
                  !responsibleChoices?.some((p) => p.user_id === existing.responsible?.id) && (
                    <option value={existing.responsible.id}>
                      {`${existing.responsible.name} (can no longer see it)`}
                    </option>
                  )}
                {responsibleChoices?.map((person) => (
                  <option key={person.user_id} value={person.user_id}>
                    {person.user_id === me.id ? `${person.name} (you)` : person.name}
                  </option>
                ))}
              </select>
              <p id="sm-responsible-hint" className={page.hint}>
                Each visit's work order and appointment are made automatically two days
                before the visit, in this person's name. Only people placed at the plan's
                territory or above it can be chosen.
              </p>
            </div>
          </div>
        </section>

        {/* ---- Each visit's work order ---- */}
        <section className={page.card} aria-labelledby="sm-card-wo">
          <h2 id="sm-card-wo" className={page.cardTitle}>
            Work order template
          </h2>
          <div className={page.pair}>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="sm-summary">
                Summary<span className={page.required}>*</span>
              </label>
              <input
                id="sm-summary"
                className={page.input}
                value={fields.summary}
                placeholder="e.g. Quarterly service"
                aria-invalid={errors.summary ? true : undefined}
                onChange={(event) => {
                  set("summary", event.target.value);
                  setErrors((current) => ({ ...current, summary: undefined }));
                }}
              />
              {fieldError("summary")}
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="sm-type">
                Type
              </label>
              <select
                id="sm-type"
                className={page.select}
                value={fields.work_type}
                onChange={(event) => set("work_type", event.target.value as RequestType)}
              >
                {options(REQUEST_TYPE_LABEL)}
              </select>
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="sm-priority">
                Priority
              </label>
              <select
                id="sm-priority"
                className={page.select}
                value={fields.priority}
                onChange={(event) => set("priority", event.target.value as RequestPriority)}
              >
                {options(PRIORITY_LABEL)}
              </select>
            </div>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="sm-description">
                Description
              </label>
              <textarea
                id="sm-description"
                className={page.textarea}
                rows={3}
                value={fields.description}
                placeholder="What each visit is to do"
                onChange={(event) => set("description", event.target.value)}
              />
            </div>
          </div>

          {/* Services & parts: the work order's own table, inside its template. */}
          <LineItemsCard
            lines={lines}
            onChange={(update) => {
              setLines(update);
              setErrors((current) => ({ ...current, lines: undefined }));
            }}
            products={itemChoices}
            idPrefix="sm-item"
            title="Services & parts"
            itemsOnly
            embedded
          />
          {fieldError("lines")}
        </section>

        {/* ---- Each visit's appointment ---- */}
        <section className={page.card} aria-labelledby="sm-card-sa">
          <h2 id="sm-card-sa" className={page.cardTitle}>
            Appointment template
          </h2>
          <div className={page.pair}>
            <div className={page.field}>
              <label className={page.label} htmlFor="sm-start-time">
                Start time
              </label>
              <input
                id="sm-start-time"
                type="time"
                className={page.input}
                value={fields.start_time}
                onChange={(event) => set("start_time", event.target.value)}
              />
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="sm-end-time">
                End time
              </label>
              <input
                id="sm-end-time"
                type="time"
                className={page.input}
                value={fields.end_time}
                aria-invalid={errors.times ? true : undefined}
                onChange={(event) => set("end_time", event.target.value)}
              />
              {fieldError("times")}
            </div>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="sm-notes">
                Notes for the technician
              </label>
              <textarea
                id="sm-notes"
                className={page.textarea}
                rows={2}
                value={fields.appointment_notes}
                placeholder="e.g. Carry a spare filter"
                onChange={(event) => set("appointment_notes", event.target.value)}
              />
              <p className={page.hint}>
                No technician here: each visit's appointment is made unassigned, and somebody
                is picked on it nearer the day.
              </p>
            </div>
          </div>
        </section>

        {/* ---- The visits, as they will fall ---- */}
        <section className={page.card} aria-labelledby="sm-card-visits">
          <h2 id="sm-card-visits" className={page.cardTitle}>
            Visits
          </h2>
          {!plan ? (
            <p className={page.hint}>Pick the AMC plan to see the visits.</p>
          ) : planned.length === 0 ? (
            <p className={page.hint}>No visit falls inside the plan's period.</p>
          ) : (
            <>
              <p className={page.hint}>
                {planned.length === 1 ? "1 visit" : `${String(planned.length)} visits`}: the
                first on {formatDate(firstVisit)}, then{" "}
                {AMC_FREQUENCY_LABEL[fields.frequency].toLowerCase()}, until the plan ends on{" "}
                {formatDate(plan.end_date)}.
                {existing?.visits.some((visit) => visit.made) &&
                  " Work orders already made stay as they are."}
              </p>
              <ol className={requestStyles.chips} aria-label="Visit dates">
                {planned.map((due, index) => (
                  <li key={due} className={requestStyles.chip}>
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
          form="maintenance-form"
          className={page.btnPrimary}
          disabled={saving || !allowed}
        >
          {saving ? "Saving…" : "Save Scheduled Maintenance"}
        </button>
        <button type="button" className={page.btnSecondary} onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </footer>
    </div>
  );
}
