/**
 * "Where are they on the chart, in this app?" -- the POSITION beside the role
 * (position chart step 5, 2026-11-27). Shared by Assign applications, Assign
 * users and the app tile's Edit, like `RolePicker`.
 *
 * EVERY APP BUT THE ADMIN PANEL (the owner, 2026-12-17; DMS alone before):
 * each picks from the organisation's ONE chart, a position per app. It
 * renders nothing for the Admin panel. REQUIRED -- the server refuses the
 * app without one -- so it starts on "Select a position…" and the dialog
 * refuses to go on until one is chosen. The Owner position is never
 * offered: it is the owner's alone.
 */

import type { PositionChoice } from "../api/applications";
import { useApplicationPositions } from "../hooks/useApplications";
import styles from "./RolePicker.module.css";

/** The apps whose people hold a position: all but the Admin panel (the server's `app_takes_a_position`). */
export function takesPosition(appKey: string): boolean {
  return appKey !== "admin";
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
    takesPosition(appKey),
  );
  if (!takesPosition(appKey)) return null;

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
        No positions yet. Add them in Security &amp; Controls → Position.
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
