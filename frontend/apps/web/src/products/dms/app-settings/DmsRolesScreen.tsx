/**
 * DMS settings -> Users & Roles -> ROLES (2026-11-28, "like the Admin panel"):
 * DMS's roles in the shared list format, a role opening beside the list.
 *
 *   Filter     All roles, Built-in roles (the Owner and Xpredict's eight,
 *              read-only), Custom roles (this organisation's own).
 *   New Role   its own page (`roles/new`), for `dms.role.create`.
 *   Order      HIGHEST FIRST (the owner, 2026-12-23), as the Admin panel's:
 *              somebody gives and changes only roles below their own. A new
 *              role starts last; the ⋮ moves it (`dms.role.update`).
 *   Table      Order, Role Name (summary under it), Users (this organisation's
 *              people holding it, pending included), Modified By ("—" for a
 *              built-in), and a ⋮ on a custom role: Edit Role, Move up,
 *              Move down, Delete Role.
 *
 * The topbar's box searches it by role name. A custom role is given to people
 * in Users -> Add User / Edit, which offer it with the built-in ones.
 *
 * R2 (2026-12-18): A ROLE BELONGS TO A TERRITORY. The owner sees every one, with a
 * Territory column; anybody else sees the built-ins, their own territory's and
 * the organisation's shared ones (tagged "Shared"; read-only from a territory,
 * so no ⋮ there -- `editable` comes from the server).
 */

import { asProblem } from "@xpredict/api-client";
import {
  ErrorState,
  ListFilter,
  TableSkeleton,
  listPageStyles as listStyles,
} from "@xpredict/ui";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { useSettingsAccess } from "./settingsAccess";
import { useShellContext } from "../../../shell/context";
import { usePageSearch } from "../../../stores/pageSearchStore";
import { DmsRoleActions, DmsRolePanel, type MoveDmsRole } from "./DmsRolePanel";
import { roleInitials, type DmsRole } from "./roles";
import { useDmsRoles, useMoveDmsRole } from "./useDmsRoles";

type RoleFilter = "all" | "built_in" | "custom";

const FILTERS = [
  { value: "all", label: "All roles" },
  { value: "built_in", label: "Built-in roles" },
  { value: "custom", label: "Custom roles" },
] as const;

const FILTER_WORD: Record<RoleFilter, string> = {
  all: "",
  built_in: "built-in ",
  custom: "custom ",
};

export function DmsRolesScreen() {
  const access = useSettingsAccess();
  const { membership, app } = useShellContext();
  const navigate = useNavigate();
  const { roleCode } = useParams<{ roleCode: string }>();
  const basePath = `/${membership.org_slug}/${app?.key ?? "dms"}/settings/roles`;
  const { data: roles, isPending, isError, error, refetch } = useDmsRoles();
  const query = usePageSearch((state) => state.query);
  const [filter, setFilter] = useState<RoleFilter>("all");
  const canCreate = access.can("dms.role.create");
  const { mutate: move, error: moveError } = useMoveDmsRole();
  const onMove: MoveDmsRole = (role, direction) =>
    // Refused means the order here is out of date: read it again.
    move({ code: role.code, direction }, { onError: () => void refetch() });
  // The owner sees every territory's roles, so says whose each is (R2).
  const showTerritory = membership.role === "owner";

  const selected = roleCode ? roles?.find((role) => role.code === roleCode) : undefined;
  const needle = query.trim().toLowerCase();
  const shown = roles
    ?.filter((role) => filter === "all" || role.built_in === (filter === "built_in"))
    .filter((role) => needle === "" || role.name.toLowerCase().includes(needle));

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Roles</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="dms-roles-filter" value={filter} options={FILTERS} onChange={setFilter} />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 role" : `${String(shown.length)} roles`}
          </span>
        )}
        <span className={listStyles.count}>
          Highest first. People give only roles below their own.
        </span>
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canCreate ? undefined : true}
          title={canCreate ? undefined : "You can view roles but not build them."}
          onClick={() => {
            if (canCreate) void navigate(`${basePath}/new`);
          }}
        >
          <PlusIcon />
          New Role
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton
              label="roles"
              columns={showTerritory ? [60, 360, 160, 120, 160] : [60, 360, 120, 160]}
              rows={4}
            />
          )}

          {isError && (
            <ErrorState
              title="Could not load roles"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {moveError && (
            <p className={listStyles.missing} role="alert">
              {asProblem(moveError).detail}
            </p>
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <thead>
                  <tr>
                    <th scope="col" className={listStyles.order}>
                      Order
                    </th>
                    <th scope="col">Role Name</th>
                    {showTerritory && <th scope="col">Territory</th>}
                    <th scope="col" className={listStyles.number}>
                      Users
                    </th>
                    <th scope="col">Modified By</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((role) => (
                    <RoleRow
                      key={role.code}
                      role={role}
                      href={`${basePath}/${role.code}`}
                      showTerritory={showTerritory}
                      isOpen={role.code === selected?.code}
                      onOpen={() => void navigate(`${basePath}/${role.code}`)}
                      onMove={onMove}
                    />
                  ))}
                </tbody>
              </table>

              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {needle
                    ? `No ${FILTER_WORD[filter]}roles match “${query.trim()}”.`
                    : filter === "custom"
                      ? "No custom roles yet. Build one with New Role."
                      : `No ${FILTER_WORD[filter]}roles.`}
                </p>
              )}
            </div>
          )}

          {/* A link to a role that is not there: a stale link, or another organisation's. */}
          {roleCode && roles && !selected && (
            <p className={listStyles.missing} role="status">
              That role is not in {membership.org_name}.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all roles
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            {/* `key`: a new panel per role, so one role's tab does not carry over. */}
            <DmsRolePanel
              key={selected.code}
              role={selected}
              onClose={() => void navigate(basePath)}
              onMove={onMove}
            />
          </div>
        )}
      </div>
    </div>
  );
}

interface RoleRowProps {
  role: DmsRole;
  href: string;
  showTerritory: boolean;
  isOpen: boolean;
  onOpen: () => void;
  onMove: MoveDmsRole;
}

/** One role: the whole row opens it; the name is a real link for the keyboard. */
function RoleRow({ role, href, showTerritory, isOpen, onOpen, onMove }: RoleRowProps) {
  return (
    <tr className={listStyles.row} data-open={isOpen || undefined} onClick={onOpen}>
      <td className={listStyles.order}>
        {role.order ?? <span className={listStyles.none}>—</span>}
      </td>
      <th scope="row">
        <div className={listStyles.entity}>
          <span className={listStyles.badge} aria-hidden="true">
            {roleInitials(role.name)}
          </span>
          <div className={listStyles.stack}>
            <Link
              to={href}
              className={listStyles.primary}
              aria-current={isOpen ? "page" : undefined}
              onClick={(event) => event.stopPropagation()}
            >
              {role.name}
            </Link>
            {role.summary && <span className={listStyles.sub}>{role.summary}</span>}
          </div>
          {role.shared && <span className={listStyles.tag}>Shared</span>}
        </div>
      </th>
      {showTerritory && (
        <td>
          {role.territory_name ?? <span className={listStyles.none}>Built-in</span>}
        </td>
      )}
      <td className={listStyles.number}>{role.users}</td>
      <td>{role.modified_by ?? <span className={listStyles.none}>—</span>}</td>
      {/* Stops clicks from the ⋮ menu (a portal) reaching the row. */}
      <td className={listStyles.actions} onClick={(event) => event.stopPropagation()}>
        <DmsRoleActions role={role} onMove={onMove} />
      </td>
    </tr>
  );
}

function PlusIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true" focusable="false">
      <path
        d="M7 2.5v9M2.5 7h9"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
    </svg>
  );
}
