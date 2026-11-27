/**
 * "Where are they on the app's chart?" -- the POSITION beside the role
 * (position chart step 5, 2026-11-27). Shared by Assign applications, Assign
 * users and the app tile's Edit, like `RolePicker`.
 *
 * ONLY FOR AN APP WITH A CHART (DMS today): it renders nothing for any other.
 * REQUIRED there -- the server refuses DMS without one -- so it starts on
 * "Select a position…" and the dialog refuses to go on until one is chosen.
 * The Owner position is never offered: it is the owner's alone.
 */

import type { PositionChoice } from "../api/applications";
import { useApplicationPositions } from "../hooks/useApplications";
import styles from "./RolePicker.module.css";

/** The apps that have a reporting chart. */
export function hasChart(appKey: string): boolean {
  return appKey === "dms";
}

interface PositionPickerProps {
  appName: string;
  appKey: string;
  value: string;
  onChange: (positionId: string) => void;
}

export function PositionPicker({
  appName,
  appKey,
  value,
  onChange,
}: PositionPickerProps) {
  const { data: positions, isPending } = useApplicationPositions(
    appKey,
    hasChart(appKey),
  );
  if (!hasChart(appKey)) return null;

  const id = `position-${appKey}`;
  if (isPending) {
    return (
      <p className={styles.note}>
        <strong>{appName}</strong> — loading positions…
      </p>
    );
  }
  if (!positions || positions.length === 0) {
    return (
      <p className={styles.note}>
        No positions yet. Add them in DMS settings → Position and Sharing.
      </p>
    );
  }

  return (
    <div className={styles.field}>
      <label className={styles.label} htmlFor={id}>
        Position in {appName}
      </label>
      <select
        id={id}
        className={styles.select}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        {!value && <option value="">Select a position…</option>}
        {positions.map((position: PositionChoice) => (
          <option key={position.id} value={position.id}>
            {position.name}
          </option>
        ))}
      </select>
    </div>
  );
}
