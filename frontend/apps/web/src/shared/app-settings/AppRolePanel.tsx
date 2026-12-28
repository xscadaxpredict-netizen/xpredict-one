/**
 * One role of an app, opened beside its Roles list -- the Admin panel's role
 * panel (2026-11-28): the shared side-panel format, a header with the
 * role's initials, name, description and ⋮, then two tabs.
 *
 *   Permissions  what the role holds, page by page, on the app's tree (the chips
 *                shared with the Admin panel, `RolePermissionsList`).
 *   Users        who holds it in this organisation, from the app's Users page.
 *
 * THE ⋮ IS A CUSTOM ROLE'S ONLY: Edit Role (its page, filled in,
 * `role.update`) and Delete Role (`role.delete`; the server refuses
 * while anybody holds it, and says so). Built-in roles cannot be changed --
 * nor the organisation's shared roles from a territory (R2), nor a role that is
 * not below your own (2026-12-23) -- `editable` says all three. Move up / Move
 * down change its place in the order (`role.update`).
 */

import { asProblem } from "@xpredict/api-client";
import {
  ConfirmDialog,
  DetailPanel,
  RolePermissionsList,
  RowMenu,
  recordPanelStyles as panel,
} from "@xpredict/ui";
import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import { PAGES_NOT_YET, roleInitials, type AppRole } from "./roles";
import { useSettingsApp } from "./settingsApp";
import { useDeleteAppRole, useAppRoleBuilder } from "./useAppRoles";
import { useAppUsers } from "./useAppUsers";

/** The Roles list moves the role, and shows why when it could not. */
export type MoveAppRole = (role: AppRole, direction: "up" | "down") => void;

/** A custom role's ⋮, on its row or in its panel: Edit, Move up, Move down, Delete. */
export function AppRoleActions({ role, onMove }: { role: AppRole; onMove: MoveAppRole }) {
  const app = useSettingsApp();
  const navigate = useNavigate();
  const location = useLocation();
  const rolesPath = `${app.path}/roles`;
  const remove = useDeleteAppRole();
  const [confirming, setConfirming] = useState(false);
  const [refusal, setRefusal] = useState<string | null>(null);

  if (role.built_in || !role.editable) return null;
  const canUpdate = app.can("role.update");

  return (
    <>
      <RowMenu
        label={`More actions for ${role.name}`}
        items={[
          {
            label: "Edit Role",
            disabled: !canUpdate,
            onSelect: () => void navigate(`${rolesPath}/${role.code}/edit`),
          },
          {
            label: "Move up",
            disabled: !canUpdate || !role.can_move_up,
            onSelect: () => onMove(role, "up"),
          },
          {
            label: "Move down",
            disabled: !canUpdate || !role.can_move_down,
            onSelect: () => onMove(role, "down"),
          },
          {
            label: "Delete Role",
            danger: true,
            disabled: !app.can("role.delete"),
            onSelect: () => setConfirming(true),
          },
        ]}
      />
      <ConfirmDialog
        open={confirming}
        title={`Delete ${role.name}?`}
        message="Are you sure you want to delete this role? It cannot be undone."
        confirmLabel="Delete"
        intent="danger"
        onCancel={() => setConfirming(false)}
        onConfirm={() => {
          setConfirming(false);
          remove.mutate(role.code, {
            onSuccess: () => {
              // Off the deleted role's address, if it is the one open.
              if (location.pathname.startsWith(`${rolesPath}/${role.code}`)) {
                void navigate(rolesPath);
              }
            },
            onError: (failure) => setRefusal(asProblem(failure).detail),
          });
        }}
      />
      <ConfirmDialog
        open={refusal !== null}
        title={`${role.name} was not deleted`}
        message={refusal ?? ""}
        confirmLabel="OK"
        onCancel={() => setRefusal(null)}
        onConfirm={() => setRefusal(null)}
      />
    </>
  );
}

/**
 * Whose role it is (R2): a built-in says nothing; otherwise its territory and
 * whether the organisation shares it -- and, seen from a territory, that a
 * shared role can be given but not changed.
 */
function RoleOwnership({ role }: { role: AppRole }) {
  if (role.built_in || !role.territory_name) return null;
  let words = `Belongs to ${role.territory_name}`;
  if (role.shared) {
    words += role.editable || !role.grantable
      ? " · Shared with every business"
      : " · Shared by the organisation: you can give it, not change it";
  }
  return <p className={panel.description}>{words}</p>;
}

type Tab = "permissions" | "users";

interface AppRolePanelProps {
  role: AppRole;
  onClose: () => void;
  onMove: MoveAppRole;
}

export function AppRolePanel({ role, onClose, onMove }: AppRolePanelProps) {
  const [tab, setTab] = useState<Tab>("permissions");

  return (
    <DetailPanel
      label={role.name}
      onClose={onClose}
      header={
        <>
          <span className={panel.badge} aria-hidden="true">
            {roleInitials(role.name)}
          </span>
          <div className={panel.heading}>
            <h2 className={panel.name}>{role.name}</h2>
            {role.summary && <p className={panel.description}>{role.summary}</p>}
            <RoleOwnership role={role} />
          </div>
          <AppRoleActions role={role} onMove={onMove} />
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${role.name} details`}>
        {(
          [
            ["permissions", "Permissions"],
            ["users", "Users"],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`app-role-tab-${id}`}
            aria-selected={tab === id}
            aria-controls={`app-role-panel-${id}`}
            className={panel.tab}
            onClick={() => setTab(id)}
          >
            {label}
          </button>
        ))}
      </div>

      <div
        role="tabpanel"
        id={`app-role-panel-${tab}`}
        aria-labelledby={`app-role-tab-${tab}`}
        className={panel.panel}
      >
        {tab === "permissions" ? <Permissions role={role} /> : <Holders role={role} />}
      </div>
    </DetailPanel>
  );
}

/** What the role holds on the app's tree. The Owner's row is a rule, not a list. */
function Permissions({ role }: { role: AppRole }) {
  const app = useSettingsApp();
  const { data: builder, isPending, isError } = useAppRoleBuilder();
  const notYet = PAGES_NOT_YET[app.key];

  if (role.code === "owner") {
    return <p className={panel.note}>The owner holds every {app.name} permission by rule.</p>;
  }
  if (isPending) return <p className={panel.note}>Loading…</p>;
  if (isError) return <p className={panel.note}>Could not load this role&rsquo;s permissions.</p>;

  const held = new Set(builder.templates.find((t) => t.code === role.code)?.permissions ?? []);
  return (
    <>
      <RolePermissionsList roleName={role.name} modules={builder.modules} held={held} />
      {notYet && <p className={panel.note}>{notYet}</p>}
    </>
  );
}

/**
 * Who holds it: the app's Users page, matched on each person's role. That page
 * lists the businesses you see, while the role's count is everybody's: the
 * difference is said, never "nobody has this role".
 */
function Holders({ role }: { role: AppRole }) {
  const { data: users, isPending, isError } = useAppUsers();

  if (isPending) return <p className={panel.note}>Loading…</p>;
  if (isError) return <p className={panel.note}>Could not load who holds this role.</p>;

  const holders = users.filter((user) =>
    role.code === "owner" ? user.is_owner : user.role?.code === role.code,
  );
  const elsewhere = Math.max(0, role.users - holders.length);
  const unseen =
    elsewhere === 1
      ? "1 person with this role works in a business you do not see."
      : `${String(elsewhere)} people with this role work in businesses you do not see.`;
  if (holders.length === 0) {
    return (
      <p className={panel.note}>
        {elsewhere > 0 ? (
          unseen
        ) : (
          <>Nobody has this role yet. Give it in Users &rarr; Add User or Edit.</>
        )}
      </p>
    );
  }

  return (
    <div className={panel.scroll}>
      <p className={panel.count}>
        {holders.length === 1 ? "1 user" : `${String(holders.length)} users`}
      </p>
      <ul className={panel.people} aria-label={`People with ${role.name}`}>
        {holders.map((user) => {
          const name = [user.first_name, user.last_name].filter(Boolean).join(" ") || user.email;
          return (
            <li key={user.id} className={panel.person}>
              <span className={panel.avatar} aria-hidden="true">
                {roleInitials(name)}
              </span>
              <div className={panel.personText}>
                <span className={panel.personName}>{name}</span>
                {name !== user.email && <span className={panel.email}>{user.email}</span>}
              </div>
            </li>
          );
        })}
      </ul>
      {elsewhere > 0 && <p className={panel.note}>{unseen}</p>}
    </div>
  );
}
