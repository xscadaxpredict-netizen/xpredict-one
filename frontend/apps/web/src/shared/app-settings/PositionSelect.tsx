/**
 * The POSITION select of an app's Add User and Edit (position chart step 5,
 * 2026-11-27): REQUIRED, beside the role. The organisation's chart without
 * the Owner position (`position-choices/`).
 *
 * MOUNTED ONLY WITH ITS OPTIONS, like Edit's role select: swapping options in
 * under a registered select made the browser show the first one while the form
 * held another. While they load, a disabled stand-in says so.
 */

import type { UseFormRegisterReturn } from "react-hook-form";

import pickerStyles from "./PositionSelect.module.css";
import { useSettingsApp } from "./settingsApp";
import { useAppPositionChoices } from "./useAppUsers";

interface PositionSelectProps {
  id: string;
  registration: UseFormRegisterReturn;
  error: string | undefined;
  /** The saved position, if it is on offer: then there is no "Select…" line. */
  current?: string | null;
}

export function PositionSelect({ id, registration, error, current }: PositionSelectProps) {
  const app = useSettingsApp();
  const { data: positions, isError } = useAppPositionChoices();
  const errorId = `${id}-error`;

  return (
    <div className={pickerStyles.field}>
      <label className={pickerStyles.label} htmlFor={id}>
        Position in {app.name}
      </label>
      {positions && positions.length > 0 ? (
        <select
          id={id}
          className={pickerStyles.select}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? errorId : undefined}
          {...registration}
        >
          {!positions.some((position) => position.id === current) && (
            <option value="">Select a position…</option>
          )}
          {positions.map((position) => (
            <option key={position.id} value={position.id}>
              {position.name}
            </option>
          ))}
        </select>
      ) : (
        <select id={id} className={pickerStyles.select} disabled>
          <option>
            {isError
              ? "Could not load positions"
              : positions
                ? "No positions yet"
                : "Loading positions…"}
          </option>
        </select>
      )}
      {positions && positions.length === 0 && (
        <p className={pickerStyles.hint}>Add positions in the Admin panel → Security &amp; Controls → Position first.</p>
      )}
      {error && (
        <p id={errorId} className={pickerStyles.note} role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
