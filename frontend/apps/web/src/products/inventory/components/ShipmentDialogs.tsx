/** Ship, edit transport, and Mark delivered (2026-12-23). Neither moves stock: the invoice did. */

import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { asProblem } from "@xpredict/api-client";
import { formDialogStyles as styles } from "@xpredict/ui";

import { apiErrorMessage } from "../../../shared/api/errorMessage";
import { GST_STATES } from "../../dms/shared/gstStates";
import type { ShippablePackage, TransportInput, TransportMode } from "../api/movement";
import { useDeliverShipment, useShipPackage, useUpdateTransport } from "../hooks/useMovement";
import { today } from "./stockWords";
import own from "./Inventory.module.css";

function Shell({
  title,
  description,
  submitLabel,
  pending,
  error,
  onSubmit,
  onClose,
  children,
}: {
  title: string;
  description: string;
  submitLabel: string;
  pending: boolean;
  error: string;
  onSubmit: () => void;
  onClose: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (ref.current && !ref.current.open) ref.current.showModal();
  }, []);
  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-label={title}>
      <div className={styles.header}>
        <div>
          <h2 className={styles.title}>{title}</h2>
          <p className={styles.description}>{description}</p>
        </div>
      </div>
      <form
        className={styles.form}
        noValidate
        onSubmit={(event: FormEvent) => {
          event.preventDefault();
          onSubmit();
        }}
      >
        <div className={styles.body}>
          {children}
          {error && (
            <p className={styles.error} role="alert">
              {error}
            </p>
          )}
        </div>
        <div className={styles.footer}>
          <button type="button" className={styles.btnSecondary} onClick={onClose} disabled={pending}>
            Cancel
          </button>
          <button type="submit" className={styles.btnPrimary} disabled={pending}>
            {pending ? "Saving…" : submitLabel}
          </button>
        </div>
      </form>
    </dialog>
  );
}

function Field({
  id,
  label,
  value,
  onChange,
  type = "text",
  max,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  type?: "text" | "date";
  max?: number;
}) {
  return (
    <div className={styles.field}>
      <label className={styles.label} htmlFor={id}>
        {label}
      </label>
      <input
        id={id}
        type={type}
        className={styles.input}
        value={value}
        maxLength={max}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  );
}

const REASONS = [
  ["SUPPLY", "Supply (sale)"],
  ["APPROVAL", "Supply on approval"],
  ["JOB_WORK", "Job work"],
  ["REPAIR", "Repair or replacement"],
  ["EXHIBITION", "Exhibition or demonstration"],
  ["OWN_USE", "For own use"],
  ["OTHER", "Others"],
] as const;

const MODES = [
  ["ROAD", "Road"],
  ["RAIL", "Rail"],
  ["AIR", "Air"],
  ["SHIP", "Ship"],
] as const;

/**
 * SHIP a package -- its delivery challan is numbered as it is saved -- or, once it has gone,
 * EDIT THE TRANSPORT: the vehicle and the e-way bill are often known only afterwards.
 */
export function ShipDialog({ pkg, onClose }: { pkg: ShippablePackage; onClose: () => void }) {
  const ship = useShipPackage();
  const update = useUpdateTransport();
  const existing = pkg.shipment;
  const [error, setError] = useState("");
  const [shippedOn, setShippedOn] = useState(today());
  const [reason, setReason] = useState("SUPPLY");
  const [place, setPlace] = useState("");
  // Asked only when the server cannot tell the state from the customer.
  const [askPlace, setAskPlace] = useState(false);
  const [values, setValues] = useState<Record<keyof TransportInput, string>>({
    mode: existing?.mode ?? "ROAD",
    transporter: existing?.transporter ?? "",
    transporter_id: existing?.transporter_id ?? "",
    vehicle_no: existing?.vehicle_no ?? "",
    lr_no: existing?.lr_no ?? "",
    lr_date: existing?.lr_date ?? "",
    eway_bill_no: existing?.eway_bill_no ?? "",
    boxes: existing?.boxes ? String(existing.boxes) : "",
    weight: existing?.weight ?? "",
    notes: existing?.notes ?? "",
  });
  const set = (key: keyof typeof values) => (value: string) => {
    setError("");
    setValues((current) => ({ ...current, [key]: value }));
  };

  const submit = () => {
    if (values.boxes.trim() && !/^[1-9]\d*$/.test(values.boxes.trim())) {
      setError("Boxes is a whole number.");
      return;
    }
    const transport: TransportInput = {
      ...values,
      mode: values.mode as TransportMode,
      lr_date: values.lr_date || null,
      boxes: values.boxes.trim() ? Number(values.boxes) : null,
    };
    const callbacks = {
      onSuccess: onClose,
      onError: (e: unknown) => {
        if (asProblem(e).code === "place_of_supply_missing") setAskPlace(true);
        setError(apiErrorMessage(e, "It was not saved. Try again."));
      },
    };
    if (existing) update.mutate({ id: existing.id, input: transport }, callbacks);
    else
      ship.mutate(
        {
          packageId: pkg.id,
          input: {
            ...transport,
            shipped_on: shippedOn || today(),
            reason,
            place_of_supply: place,
          },
        },
        callbacks,
      );
  };

  return (
    <Shell
      title={existing ? `Transport details of ${existing.challan_no ?? pkg.package_no}` : `Ship ${pkg.package_no}`}
      description={
        existing
          ? "Items, values and addresses on the challan stay as they were when it was issued."
          : `To ${pkg.customer_name}. The delivery challan is numbered when you save. You can add the vehicle and e-way bill later.`
      }
      submitLabel={existing ? "Save" : "Ship and issue challan"}
      pending={ship.isPending || update.isPending}
      error={error}
      onClose={onClose}
      onSubmit={submit}
    >
      <div className={own.pair}>
        {!existing && (
          <>
            <Field id="ship-on" type="date" label="Challan date" value={shippedOn} onChange={setShippedOn} />
            <Choice id="ship-reason" label="Reason for transport" options={REASONS} value={reason} onChange={setReason} />
          </>
        )}
        {askPlace && (
          <Choice
            id="ship-place"
            label="Place of supply"
            options={[["", "Pick the state"], ...GST_STATES.map((s) => [s.name, s.name] as const)]}
            value={place}
            onChange={(value) => {
              setError("");
              setPlace(value);
            }}
          />
        )}
        <Choice id="ship-mode" label="Mode of transport" options={MODES} value={values.mode} onChange={set("mode")} />
        <Field id="ship-by" label="Transporter" max={120} value={values.transporter} onChange={set("transporter")} />
        <Field id="ship-by-id" label="Transporter GSTIN or ID" max={15} value={values.transporter_id} onChange={set("transporter_id")} />
        <Field id="ship-vehicle" label="Vehicle number" max={20} value={values.vehicle_no} onChange={set("vehicle_no")} />
        <Field id="ship-lr" label="LR / RR / AWB number" max={60} value={values.lr_no} onChange={set("lr_no")} />
        <Field id="ship-lr-date" type="date" label="LR date" value={values.lr_date} onChange={set("lr_date")} />
        <Field id="ship-eway" label="E-way bill number" max={20} value={values.eway_bill_no} onChange={set("eway_bill_no")} />
        <Field id="ship-boxes" label="Boxes" max={6} value={values.boxes} onChange={set("boxes")} />
        <Field id="ship-weight" label="Gross weight" max={40} value={values.weight} onChange={set("weight")} />
        <Field id="ship-notes" label="Remarks" value={values.notes} onChange={set("notes")} />
      </div>
    </Shell>
  );
}

function Choice({
  id,
  label,
  options,
  value,
  onChange,
}: {
  id: string;
  label: string;
  options: readonly (readonly [string, string])[];
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <div className={styles.field}>
      <label className={styles.label} htmlFor={id}>
        {label}
      </label>
      <select id={id} className={styles.input} value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map(([key, name]) => (
          <option key={key} value={key}>
            {name}
          </option>
        ))}
      </select>
    </div>
  );
}

export function DeliverDialog({ pkg, onClose }: { pkg: ShippablePackage; onClose: () => void }) {
  const deliver = useDeliverShipment();
  const [error, setError] = useState("");
  const [on, setOn] = useState(today());
  const [by, setBy] = useState("");
  const shipment = pkg.shipment;
  if (!shipment) return null;
  return (
    <Shell
      title={`Deliver ${pkg.package_no}`}
      description="Marks it delivered to the customer. This is final."
      submitLabel="Mark delivered"
      pending={deliver.isPending}
      error={error}
      onClose={onClose}
      onSubmit={() =>
        deliver.mutate(
          { id: shipment.id, delivered_on: on || today(), received_by: by },
          {
            onSuccess: onClose,
            onError: (e) => setError(apiErrorMessage(e, "It was not marked delivered.")),
          },
        )
      }
    >
      <Field id="deliver-on" type="date" label="Delivered on" value={on} onChange={(v) => { setError(""); setOn(v); }} />
      <Field id="deliver-by" label="Received by" max={120} value={by} onChange={setBy} />
    </Shell>
  );
}
