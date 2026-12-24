/**
 * THE OWNER PICKER (the owner, 2026-12-09) -- one field on the New / Edit
 * form of every main Sales and Services record. A record's owner is whoever
 * made it unless the form names somebody else, and it is changed by EDITING
 * the record (there is no separate "Change owner"). FOR NOW IT IS A FIELD ONLY:
 * it decides nothing about who sees a record.
 *
 * Offers the people of the app's module (`<module>/owner-choices/`): DMS Sales'
 * and Purchase's, or SMS's for Services (2026-12-16). On a NEW
 * record it starts on the person filling it in; on Edit, on the record's owner
 * -- who is kept, marked, even if they are not one of the app's people (a
 * customer is shown by DMS and SMS, and its owner may hold only the other).
 */

import { useState } from "react";
import { formPageStyles as page } from "@xpredict/ui";
import { useOrgQuery } from "@xpredict/api-client";

import { useShellContext } from "../../shell/context";
import { request } from "../api/request";
import { isAccountsRoute, isProcurementRoute, isSmsRoute } from "../appContext";

export interface OwnerChoice {
  id: string;
  name: string;
}

/** Whose choices: DMS Sales' and Purchase's forms ask DMS; Services' forms ask SMS. */
export type OwnerModule = "sales" | "purchase" | "sms";

/** The OPEN app's owner choices (2026-12-17): SMS's and Accounts' own, else DMS's module. */
function ownerChoicesUrl(orgSlug: string, module: OwnerModule): string {
  if (module === "sms" || isSmsRoute()) return `/api/v1/orgs/${orgSlug}/sms/owner-choices/`;
  if (isAccountsRoute()) return `/api/v1/orgs/${orgSlug}/accounts/owner-choices/`;
  if (isProcurementRoute()) return `/api/v1/orgs/${orgSlug}/procurement/owner-choices/`;
  return `/api/v1/orgs/${orgSlug}/dms/${module}/owner-choices/`;
}

function ownerApp(module: OwnerModule): string {
  if (module === "sms" || isSmsRoute()) return "sms";
  if (isProcurementRoute()) return "procurement";
  return isAccountsRoute() ? "accounts" : "dms";
}

function fetchOwnerChoices(
  orgSlug: string,
  module: OwnerModule,
  territoryId: string | null,
): Promise<OwnerChoice[]> {
  const query = territoryId ? `?territory_id=${encodeURIComponent(territoryId)}` : "";
  return request<OwnerChoice[]>(`${ownerChoicesUrl(orgSlug, module)}${query}`);
}

/**
 * WHO MAY OWN IT (2026-12-09): the people who can see the territory the record
 * is filed at (`territoryId`: the record's, or its parent's for a new child);
 * none given -- a new record -- where the person's new record would be filed.
 */
export function useOwnerChoices(module: OwnerModule, territoryId?: string | null) {
  return useOrgQuery({
    key: [ownerApp(module), module, "owner-choices", territoryId ?? "home"],
    queryFn: (orgSlug) => fetchOwnerChoices(orgSlug, module, territoryId ?? null),
    staleTime: 60_000,
  });
}

interface OwnerFieldProps {
  module: OwnerModule;
  id: string;
  /** The chosen owner's id; "" until one is chosen (the form saves its default). */
  value: string;
  onChange: (ownerId: string) => void;
  /** The record's owner when editing, so somebody outside the app still shows. */
  current?: OwnerChoice | null;
  /** Where the record is filed (or its parent), so only who can see it is offered. */
  territoryId?: string | null;
  disabled?: boolean;
  /** The form's own class names, when it is not a page form (a dialog). */
  classes?: { field?: string; label?: string; select?: string };
}

export function OwnerField({
  module,
  id,
  value,
  onChange,
  current,
  territoryId,
  disabled,
  classes,
}: OwnerFieldProps) {
  const { data: choices, isPending } = useOwnerChoices(module, territoryId);
  const missing = current && !choices?.some((choice) => choice.id === current.id) ? current : null;
  return (
    <div className={classes?.field ?? page.field}>
      <label className={classes?.label ?? page.label} htmlFor={id}>
        Owner
      </label>
      <select
        id={id}
        className={classes?.select ?? page.select}
        value={value}
        disabled={disabled || isPending}
        onChange={(event) => onChange(event.target.value)}
      >
        {!value && <option value="">{isPending ? "Loading…" : "Choose the owner"}</option>}
        {missing && <option value={missing.id}>{`${missing.name} (cannot see it now)`}</option>}
        {choices?.map((choice) => (
          <option key={choice.id} value={choice.id}>
            {choice.name}
          </option>
        ))}
      </select>
    </div>
  );
}

/**
 * The owner a form starts on: the record's owner when editing, else the
 * person filling it in -- once they are known to be one of the DMS people
 * (until then "", and the server makes the creator the owner anyway).
 */
export function initialOwnerId(
  recordOwner: OwnerChoice | null | undefined,
  meId: string,
  choices: OwnerChoice[] | undefined,
): string {
  if (recordOwner) return recordOwner.id;
  return choices?.some((choice) => choice.id === meId) ? meId : "";
}

/**
 * A form's owner: what it shows and what it sends. `value` is the owner chosen,
 * else the starting one (`initialOwnerId`); `body` is `{ owner_user_id }` to
 * spread into the save, or `{}` while nobody is known yet.
 */
export function useOwnerPick(
  module: OwnerModule,
  recordOwner?: OwnerChoice | null,
  territoryId?: string | null,
) {
  const { me } = useShellContext();
  const { data: choices } = useOwnerChoices(module, territoryId);
  const [picked, setPicked] = useState("");
  const value = picked || initialOwnerId(recordOwner, me.id, choices);
  return {
    value,
    setValue: setPicked,
    body: value ? { owner_user_id: value } : {},
  };
}
