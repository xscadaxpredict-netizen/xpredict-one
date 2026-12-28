/**
 * NEW / EDIT APPOINTMENT (the owner, 2026-12-03), its own page:
 *
 *   Work order   which job (open ones you may see); fixed once made. Its
 *                customer and address are the visit's, shown, not typed.
 *   Visit        the technician (people at the work order's territory or under
 *                it, in the territories you see: the owner, 2026-12-28) -- OR NOBODY YET, assigned later (the owner, 2026-12-07,
 *                as Zoho FSM) -- the date, start and end time, notes
 *   Services     the work order's services, picked Zoho's way (`MultiPicker`:
 *                chips in the box, the list under it): at least one; one already
 *                on another appointment is shown greyed and cannot be picked.
 *                Parts are never here -- the service report will say which were used.
 *
 * The server checks all of it again (the technician, the date not in the past,
 * the end after the start, a service on one appointment at a time).
 */

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page, listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useAccess } from "../../../../shell/access";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import { MultiPicker } from "../../../../shared/components/MultiPicker";
import { SearchPicker } from "../../../../shared/components/SearchPicker";
import type { Named } from "../assets/api/assets";
import type {
  Appointment,
  AppointmentInput,
  AppointmentWorkOrderChoice,
} from "./api/appointments";
import {
  useAppointmentServices,
  useAppointmentTechnicians,
  useAppointmentWorkOrder,
  useAppointmentWorkOrders,
  useAppointments,
  useCreateAppointment,
  useUpdateAppointment,
} from "./hooks/useAppointments";
import { appointmentBack, appointmentsPath, isOpenAppointment } from "./appointmentWords";
import styles from "../requests/Requests.module.css";
import { OwnerField, useOwnerPick } from "../../../../shared/components/OwnerField";

type Errors = Partial<
  Record<"work_order" | "when" | "services" | "form", string>
>;

/** The picked work order: enough to show and send. */
interface PickedWorkOrder {
  id: string;
  wo_no: string;
  summary: string;
  customer: Named;
}

interface Fields {
  scheduled_date: string;
  start_time: string;
  end_time: string;
  notes: string;
}

/** Today as `YYYY-MM-DD`, the person's own day (what a date box shows). */
function todayIso(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${String(d.getFullYear())}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function AppointmentFormScreen() {
  const { membership } = useShellContext();
  const { appointmentId } = useParams<{ appointmentId: string }>();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const back = appointmentBack(search.get("back"), membership.org_slug);
  const list = appointmentsPath(membership.org_slug);
  const { data: appointments, isPending } = useAppointments();
  const existing = appointmentId ? appointments?.find((a) => a.id === appointmentId) : undefined;

  if (appointmentId && isPending) {
    return <p className={listStyles.missing}>Loading the appointment…</p>;
  }
  if (appointmentId && !existing) {
    return (
      <p className={listStyles.missing} role="status">
        That appointment does not exist.{" "}
        <Link to={back} className={listStyles.linkButton}>
          Go back
        </Link>
      </p>
    );
  }

  return (
    <AppointmentForm
      key={appointmentId ?? "new"}
      existing={existing}
      presetWorkOrderId={appointmentId ? null : search.get("work_order")}
      onCancel={() => void navigate(back)}
      // A new appointment opens beside the list; an edit goes back where it came from.
      onSaved={(saved) => void navigate(existing ? back : `${list}/${saved.id}`)}
    />
  );
}

function AppointmentForm({
  existing,
  presetWorkOrderId,
  onCancel,
  onSaved,
}: {
  existing: Appointment | undefined;
  /** A new appointment for this work order (its panel's "Schedule appointment"). */
  presetWorkOrderId: string | null;
  onCancel: () => void;
  onSaved: (saved: Appointment) => void;
}) {
  const owner = useOwnerPick("sms", existing?.owner, existing?.territory_id);
  const access = useAccess();
  const closed = existing ? !isOpenAppointment(existing.status) : false;
  const allowed =
    access.can(existing ? "sms.service_appointment.update" : "sms.service_appointment.create") &&
    !closed;
  const today = todayIso();
  const bannerRef = useRef<HTMLParagraphElement>(null);
  const [errors, setErrors] = useState<Errors>({});

  const [workOrder, setWorkOrder] = useState<PickedWorkOrder | null>(
    existing ? { ...existing.work_order, customer: existing.customer } : null,
  );
  const [workOrderTyped, setWorkOrderTyped] = useState(existing?.work_order.wo_no ?? "");
  const { data: workOrderChoices } = useAppointmentWorkOrders(workOrder ? "" : workOrderTyped);
  // Asked for by id: the plain list stops at 50, and the preset may be older.
  const { data: presetChoices } = useAppointmentWorkOrder(workOrder ? null : presetWorkOrderId);
  const target = { workOrderId: workOrder?.id ?? null, appointmentId: existing?.id ?? null };
  const { data: technicians } = useAppointmentTechnicians(target);
  const { data: serviceChoices } = useAppointmentServices(target);

  const [technicianId, setTechnicianId] = useState(existing?.technician?.id ?? "");
  // One already started keeps somebody (the server refuses unassigning it).
  const mustKeepTechnician = Boolean(existing && existing.status !== "SCHEDULED");
  const [lineIds, setLineIds] = useState<string[]>(existing?.services.map((s) => s.id) ?? []);
  const [fields, setFields] = useState<Fields>({
    scheduled_date: existing?.scheduled_date ?? "",
    start_time: existing?.start_time ?? "",
    end_time: existing?.end_time ?? "",
    notes: existing?.notes ?? "",
  });

  const create = useCreateAppointment();
  const update = useUpdateAppointment();
  const saving = create.isPending || update.isPending;

  const pickWorkOrder = (picked: AppointmentWorkOrderChoice) => {
    setWorkOrder({
      id: picked.id,
      wo_no: picked.wo_no,
      summary: picked.summary,
      customer: picked.customer,
    });
    setWorkOrderTyped(picked.wo_no);
    // Another job: another territory's people and its own services.
    setTechnicianId("");
    setLineIds([]);
    setErrors((current) => ({ ...current, work_order: undefined }));
  };

  // "Schedule appointment" on a work order: it comes picked.
  useEffect(() => {
    if (!presetWorkOrderId || workOrder) return;
    const found = presetChoices?.find((choice) => choice.id === presetWorkOrderId);
    if (found) pickWorkOrder(found);
    // Once, when it arrives (`pickWorkOrder` is new every render).
  }, [presetWorkOrderId, presetChoices]);

  const set = <K extends keyof Fields>(key: K, value: Fields[K]) => {
    setFields((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, when: undefined, form: undefined }));
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    const found: Errors = {};
    if (!workOrder) found.work_order = "Choose the work order this visit is for.";
    const dateChanged = !existing || existing.scheduled_date !== fields.scheduled_date;
    if (!fields.scheduled_date || !fields.start_time || !fields.end_time) {
      found.when = "Choose the date, the start time and the end time.";
    } else if (fields.end_time <= fields.start_time) {
      found.when = "The appointment ends after it starts.";
    } else if (dateChanged && fields.scheduled_date < today) {
      found.when = "The appointment date cannot be in the past.";
    }
    if (lineIds.length === 0) found.services = "Pick at least one of the work order's services.";
    setErrors(found);
    if (Object.keys(found).length > 0 || !workOrder) return;

    const input: AppointmentInput = {
      ...owner.body,
      technician_user_id: technicianId || null,
      line_ids: lineIds,
      scheduled_date: fields.scheduled_date,
      start_time: fields.start_time,
      end_time: fields.end_time,
      notes: fields.notes.trim(),
    };
    const onError = (err: unknown) => {
      setErrors({ form: apiErrorMessage(err, "The appointment was not saved. Please try again.") });
      requestAnimationFrame(() => bannerRef.current?.scrollIntoView({ block: "start" }));
    };
    if (existing) {
      update.mutate({ appointmentId: existing.id, input }, { onSuccess: onSaved, onError });
    } else {
      create.mutate({ ...input, work_order_id: workOrder.id }, { onSuccess: onSaved, onError });
    }
  };

  const fieldError = (key: keyof Errors) =>
    errors[key] ? (
      <p id={`sa-${key}-error`} className={page.fieldError} role="alert">
        {errors[key]}
      </p>
    ) : null;

  const pickerItems = workOrderChoices?.map((choice) => ({ ...choice, name: choice.wo_no }));

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <button type="button" className={page.back} onClick={onCancel} aria-label="Back">
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>
              {existing ? `Edit ${existing.sa_no}` : "New Appointment"}
            </h1>
            <p className={page.subtitle}>
              One visit by one technician, for some of a work order's services.
            </p>
          </div>
        </div>
      </header>

      <form id="appointment-form" className={page.body} onSubmit={handleSubmit} noValidate>
        {!allowed && (
          <p className={page.notice}>
            {closed
              ? "This appointment is finished. Reopen or restore it to change it."
              : `You can view appointments but not ${existing ? "edit" : "make"} them.`}
          </p>
        )}
        {errors.form && (
          <p ref={bannerRef} className={page.banner} role="alert">
            {errors.form}
          </p>
        )}

        {/* ---- Which job ---- */}
        <section className={page.card} aria-labelledby="sa-card-work-order">
          <h2 id="sa-card-work-order" className={page.cardTitle}>
            Work order
          </h2>
          <div className={page.pair}>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="sa-work-order">
                Work order<span className={page.required}>*</span>
              </label>
              <SearchPicker
                items={pickerItems}
                value={workOrderTyped}
                selectedId={workOrder?.id ?? null}
                onType={(text) => {
                  setWorkOrderTyped(text);
                  setWorkOrder(null);
                  setTechnicianId("");
                  setLineIds([]);
                }}
                onPick={pickWorkOrder}
                meta={(choice) => `${choice.summary} · ${choice.customer.name}`}
                searchText={(choice) => `${choice.summary} ${choice.customer.name}`}
                noun={{ one: "work order", many: "work orders" }}
                inputId="sa-work-order"
                emptyHint="Open work orders: type a number, summary or customer."
                disabled={Boolean(existing)}
              />
              {fieldError("work_order")}
            </div>
            {workOrder && (
              <div className={`${page.field} ${page.fieldWide}`}>
                <span className={page.label}>For</span>
                <p className={styles.historyMeta}>
                  {workOrder.summary} · {workOrder.customer.name}
                </p>
              </div>
            )}
          </div>
          <OwnerField
            module="sms"
            id="sa-owner"
            value={owner.value}
            onChange={owner.setValue}
            current={existing?.owner}
            territoryId={existing?.territory_id}
          />
        </section>

        {/* ---- The visit ---- */}
        <section className={page.card} aria-labelledby="sa-card-visit">
          <h2 id="sa-card-visit" className={page.cardTitle}>
            Visit
          </h2>
          <div className={page.pair}>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="sa-technician">
                Technician
              </label>
              <select
                id="sa-technician"
                className={page.select}
                value={technicianId}
                disabled={!workOrder}
                onChange={(event) => setTechnicianId(event.target.value)}
              >
                <option value="" disabled={mustKeepTechnician}>
                  {workOrder ? "Unassigned (assign later)" : "Pick the work order first"}
                </option>
                {technicians?.map((person) => (
                  <option key={person.user_id} value={person.user_id}>
                    {person.name}
                  </option>
                ))}
              </select>
              <p className={page.hint}>
                People who work at the work order&apos;s business or under it, in the businesses
                you can see. Leave it unassigned to choose later; it cannot be started until
                somebody is assigned.
              </p>
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="sa-date">
                Date<span className={page.required}>*</span>
              </label>
              <input
                id="sa-date"
                type="date"
                className={page.input}
                min={today}
                value={fields.scheduled_date}
                onChange={(event) => set("scheduled_date", event.target.value)}
              />
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="sa-start">
                Start time<span className={page.required}>*</span>
              </label>
              <input
                id="sa-start"
                type="time"
                className={page.input}
                value={fields.start_time}
                onChange={(event) => set("start_time", event.target.value)}
              />
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="sa-end">
                End time<span className={page.required}>*</span>
              </label>
              <input
                id="sa-end"
                type="time"
                className={page.input}
                min={fields.start_time || undefined}
                value={fields.end_time}
                onChange={(event) => set("end_time", event.target.value)}
              />
            </div>
            {errors.when && <div className={page.fieldWide}>{fieldError("when")}</div>}
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="sa-notes">
                Notes for the technician
              </label>
              <textarea
                id="sa-notes"
                className={page.textarea}
                rows={3}
                value={fields.notes}
                placeholder="e.g. Gate code 4412; call Priya on arrival"
                onChange={(event) => set("notes", event.target.value)}
              />
            </div>
          </div>
        </section>

        {/* ---- The work order's services ---- */}
        <section className={page.card} aria-labelledby="sa-card-services">
          <h2 id="sa-card-services" className={page.cardTitle}>
            Services
          </h2>
          <div className={page.field}>
            <label className={page.label} htmlFor="sa-services">
              Services to do<span className={page.required}>*</span>
            </label>
            <MultiPicker
              items={serviceChoices?.map((service) => ({ ...service, name: service.item_name }))}
              selectedIds={lineIds}
              onChange={(ids) => {
                setLineIds(ids);
                setErrors((current) => ({ ...current, services: undefined }));
              }}
              meta={(service) =>
                [`${String(service.quantity)} ${service.unit}`.trim(), service.description]
                  .filter(Boolean)
                  .join(" · ")
              }
              unavailable={(service) =>
                service.booked_on ? `On ${service.booked_on.sa_no}` : undefined
              }
              noun={{ one: "service", many: "services" }}
              inputId="sa-services"
              disabled={!workOrder}
              invalid={Boolean(errors.services)}
              describedBy={errors.services ? "sa-services-error" : undefined}
              emptyHint={
                !workOrder
                  ? "Pick the work order first."
                  : serviceChoices?.length === 0
                    ? `${workOrder.wo_no} has no services. Add a service line to the work order first.`
                    : "The work order's services this visit does."
              }
            />
            {fieldError("services")}
          </div>
        </section>
      </form>

      <footer className={page.footer}>
        <button
          type="submit"
          form="appointment-form"
          className={page.btnPrimary}
          disabled={saving || !allowed}
        >
          {saving ? "Saving…" : "Save Appointment"}
        </button>
        <button type="button" className={page.btnSecondary} onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </footer>
    </div>
  );
}
