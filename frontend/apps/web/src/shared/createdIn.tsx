/**
 * CREATED IN (the owner, 2026-12-24): the app a shared record -- a customer, a vendor, an item, an
 * order -- was made in. The server says it (`source_app`); here it is a column and a filter.
 *
 * ONLY WHERE IT SAYS SOMETHING: in a company with one of the apps that make these records, every row
 * would say the same word, so neither is drawn.
 */

import { useState } from "react";
import { ChevronDownIcon } from "lucide-react";
import { listPageStyles as listStyles } from "@xpredict/ui";

import type { AppKey } from "../shell/api/auth";
import { useShellContext } from "../shell/context";
import { findApp } from "../shell/navigation";
import { isAccountsRoute, isProcurementRoute } from "./appContext";
import { organisationHas } from "./otherApp";

/** A record that says which app it was made in. */
export interface MadeInAnApp {
  source_app?: string;
}

/** The apps whose own screens make each kind of record. */
export const MADE_BY = {
  customers: ["dms", "sms", "accounts"],
  vendors: ["accounts", "procurement", "dms"],
  items: ["dms", "sms", "accounts", "inventory", "procurement", "ecommerce"],
  salesOrders: ["dms", "accounts"],
  purchaseOrders: ["dms", "accounts", "procurement", "ecommerce"],
} as const satisfies Record<string, readonly AppKey[]>;

/** Orders of every app are listed only where they are all worked on; elsewhere, the app's own. */
export function listsEveryAppsOrders(): boolean {
  return isAccountsRoute() || isProcurementRoute();
}

export function appName(app: string | undefined): string {
  return app ? (findApp(app)?.name ?? app) : "";
}

const ALL = "all";

export function useCreatedIn(
  rows: readonly MadeInAnApp[] | undefined,
  madeBy: readonly AppKey[],
  { everyApps = true }: { everyApps?: boolean } = {},
) {
  const { membership } = useShellContext();
  const [app, setApp] = useState<string>(ALL);
  const found = (rows ?? []).flatMap((row) => (row.source_app ? [row.source_app] : []));
  const apps = [...new Set<string>([...madeBy.filter((a) => organisationHas(membership, a)), ...found])];
  const shown = everyApps && apps.length > 1;
  return {
    /** Draw the column and the filter. */
    shown,
    matches: (row: MadeInAnApp) => !shown || app === ALL || row.source_app === app,
    filter: shown ? <CreatedInFilter value={app} apps={apps} onChange={setApp} /> : null,
  };
}

function CreatedInFilter({
  value,
  apps,
  onChange,
}: {
  value: string;
  apps: string[];
  onChange: (app: string) => void;
}) {
  return (
    <div className={listStyles.filter}>
      <label htmlFor="created-in" className={listStyles.visuallyHidden}>
        Created in
      </label>
      <select
        id="created-in"
        className={listStyles.select}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        <option value={ALL}>Created in: any app</option>
        {apps.map((app) => (
          <option key={app} value={app}>
            Created in {appName(app)}
          </option>
        ))}
      </select>
      <ChevronDownIcon size={16} className={listStyles.chevron} aria-hidden="true" />
    </div>
  );
}
