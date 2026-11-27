/**
 * WHAT A ROLE HOLDS, page by page, for a role's side panel: every action of
 * each page as a chip, the held ones filled in (Zoho's look), a count per
 * module, and a search over pages and actions. Read from the same tree as
 * the role builder's grid, so the names are the same as in New Role.
 *
 * Born in the Admin panel's role panel; moved here when DMS settings -> Roles
 * became its second user (2026-11-28, the rule of two).
 */

import { useState } from "react";

import panel from "./RecordPanel.module.css";
import type { RoleGridModule } from "./RolePermissionGrid";
import styles from "./RolePermissionsList.module.css";

interface RolePermissionsListProps {
  /** The role's name: "Search Field Sales's permissions". */
  roleName: string;
  modules: RoleGridModule[];
  held: Set<string>;
}

export function RolePermissionsList({ roleName, modules, held }: RolePermissionsListProps) {
  const [query, setQuery] = useState("");
  const needle = query.trim().toLowerCase();

  return (
    <>
      <div className={panel.search}>
        <svg
          width="16"
          height="16"
          viewBox="0 0 24 24"
          className={panel.searchIcon}
          aria-hidden="true"
          focusable="false"
        >
          <circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" strokeWidth="2" />
          <path d="M20 20l-3.5-3.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
        </svg>
        <label htmlFor="role-permissions-search" className={panel.visuallyHidden}>
          Search {roleName}&rsquo;s permissions
        </label>
        <input
          id="role-permissions-search"
          type="search"
          placeholder="Search"
          className={panel.searchInput}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      </div>

      <div className={panel.scroll}>
        {modules.map((module) => {
          const rows = module.rows.filter(
            (row) =>
              !needle ||
              row.name.toLowerCase().includes(needle) ||
              row.actions.some((action) => action.name.toLowerCase().includes(needle)),
          );
          if (rows.length === 0) return null;
          const count = module.rows
            .flatMap((row) => row.actions)
            .filter((action) => held.has(action.permission)).length;

          return (
            <section key={module.code} aria-label={module.name} className={styles.category}>
              <h3 className={styles.categoryTitle}>
                {module.name}
                {count > 0 && (
                  <span className={styles.categoryCount} aria-label={`${String(count)} held`}>
                    {count}
                  </span>
                )}
              </h3>
              {rows.map((row) => (
                <div key={row.code} className={styles.page}>
                  <h4 className={styles.pageTitle}>{row.name}</h4>
                  <ul className={styles.chips} aria-label={`${row.name} permissions`}>
                    {row.actions.map((action) => {
                      const on = held.has(action.permission);
                      return (
                        <li
                          key={action.code}
                          className={styles.chip}
                          data-held={on || undefined}
                          aria-label={`${action.name}: ${on ? "held" : "not held"}`}
                        >
                          {action.name}
                        </li>
                      );
                    })}
                  </ul>
                </div>
              ))}
            </section>
          );
        })}
      </div>
    </>
  );
}
