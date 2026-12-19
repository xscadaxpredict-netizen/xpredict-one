/**
 * THE AMC TYPE OF A QUOTE OR A SALES ORDER (the owner, 2026-12-19): one of the
 * organisation's own (DMS settings -> Masters -> AMC Types) -- the active types
 * of the territory the record is filed at, and the ones the organisation
 * shares. Was two fixed choices, Comprehensive and Non-Comprehensive.
 *
 * `kept` is what the saved record already says. It stays on offer whatever
 * happened to the type since; a record written before the types were the
 * organisation's own has a name and no type, and shows that wording until a
 * type is picked.
 */

import { useEffect } from "react";
import { formPageStyles as page } from "@xpredict/ui";

import { useAmcTypesAt } from "../hooks/useEnquiries";

export function AmcTypeSelect({
  id,
  className,
  territory,
  value,
  onChange,
  kept,
  ...aria
}: {
  id: string;
  className: string | undefined;
  /** Where the record is (or will be) filed; none until its customer is picked. */
  territory: string | undefined;
  value: string;
  onChange: (typeId: string) => void;
  kept?: { id: string | null; name: string } | undefined;
  "aria-invalid"?: boolean | undefined;
  "data-field"?: string;
}) {
  const { data: types } = useAmcTypesAt(territory);
  const keptNotOffered = kept?.id && types && !types.some((type) => type.id === kept.id);

  // Another customer's territory may not offer the type picked for the last one.
  useEffect(() => {
    if (!types || !value || value === kept?.id) return;
    if (!types.some((type) => type.id === value)) onChange("");
    // Only when the list or the pick changes: `onChange` is new on every render.
  }, [types, value, kept?.id]);

  return (
    <>
      <select
        {...aria}
        id={id}
        className={className}
        value={value}
        disabled={!territory}
        onChange={(event) => onChange(event.target.value)}
      >
        <option value="">
          {!territory ? "Pick the customer first" : kept && !kept.id ? kept.name : "Choose…"}
        </option>
        {kept?.id && keptNotOffered && <option value={kept.id}>{kept.name}</option>}
        {types?.map((type) => (
          <option key={type.id} value={type.id}>
            {type.name}
          </option>
        ))}
      </select>
      {territory && types?.length === 0 && (
        <span className={page.hint}>
          No AMC types here yet. They are added in DMS settings → Masters → AMC Types.
        </span>
      )}
    </>
  );
}
