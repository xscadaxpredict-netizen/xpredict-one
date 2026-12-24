/**
 * One DMS role, opened beside the Roles list -- the Admin panel's role panel,
 * for DMS (2026-11-28): the shared side-panel format, a header with the
 * role's initials, name, description and ⋮, then two tabs.
 *
 *   Permissions  what the role holds, page by page, on DMS's tree (the chips
 *                shared with the Admin panel, `RolePermissionsList`).
 *   Users        who holds it in this organisation, from DMS settings -> Users.
 *
 * THE ⋮ IS A CUSTOM ROLE'S ONLY: Edit Role (its page, filled in,
 * `dms.role.update`) and Delete Role (`dms.role.delete`; the server refuses
 * while anybody holds it, and says so). Built-in roles cannot be changed --
 * nor the organisation's shared roles from a territory (R2), nor a role that is
 * not below your own (2026-12-23) -- `editable` says all three. Move up / Move
 * down change its place in the order (`dms.role.update`).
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

import { useSettingsAccess } from "./settingsAccess";
import { useShellContext } from "../../../shell/context";
import { roleInitials, type DmsRole } from "./roles";
import { useDeleteDmsRole, useDmsRoleBuilder } from "./useDmsRoles";
import { useDmsUsers } from "./useDmsUsers";

/** The Roles list moves the role, and shows why when it could not. */
export type MoveDmsRole = (role: DmsRole, direction: "up" | "down") => void;

/** A custom role's ⋮, on its row or in its panel: Edit, Move up, Move down, Delete. */
export function DmsRoleActions({ role, onMove }: { role: DmsRole; onMove: MoveDmsRole }) {
  const access = useSettingsAccess();
  const { membership, app } = useShellContext();
  const navigate = useNavigate();
  const location = useLocation();
  const rolesPath = `/${membership.org_slug}/${app?.key ?? "dms"}/settings/roles`;
  const remove = useDeleteDmsRole();
  const [confirming, setConfirming] = useState(false);
  const [refusal, setRefusal] = useState<string | null>(null);

  if (role.built_in || !role.editable) return null;
  const canUpdate = access.can("dms.role.update");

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
            disabled: !access.can("dms.role.delete"),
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
function RoleOwnership({ role }: { role: DmsRole }) {
  if (role.built_in || !role.territory_name) return null;
  let words = `Belongs to ${role.territory_name}`;
  if (role.shared) {
    words += role.editable || !role.grantable
      ? " · Shared with every territory"
      : " · Shared by the organisation: you can give it, not change it";
  }
  return <p className={panel.description}>{words}</p>;
}

type Tab = "permissions" | "users";

interface DmsRolePanelProps {
  role: DmsRole;
  onClose: () => void;
  onMove: MoveDmsRole;
}

export function DmsRolePanel({ role, onClose, onMove }: DmsRolePanelProps) {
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
          <DmsRoleActions role={role} onMove={onMove} />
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
            id={`dms-role-tab-${id}`}
            aria-selected={tab === id}
            aria-controls={`dms-role-panel-${id}`}
            className={panel.tab}
            onClick={() => setTab(id)}
          >
            {label}
          </button>
        ))}
      </div>

      <div
        role="tabpanel"
        id={`dms-role-panel-${tab}`}
        aria-labelledby={`dms-role-tab-${tab}`}
        className={panel.panel}
      >
        {tab === "permissions" ? <Permissions role={role} /> : <Holders role={role} />}
      </div>
    </DetailPanel>
  );
}

/** What the role holds on DMS's tree. The Owner's row is a rule, not a list. */
function Permissions({ role }: { role: DmsRole }) {
  const { data: builder, isPending, isError } = useDmsRoleBuilder();

  if (role.code === "owner") {
    return <p className={panel.note}>The owner holds every DMS permission by rule.</p>;
  }
  if (isPending) return <p className={panel.note}>Loading…</p>;
  if (isError) return <p className={panel.note}>Could not load this role&rsquo;s permissions.</p>;

  const held = new Set(builder.templates.find((t) => t.code === role.code)?.permissions ?? []);
  return (
    <>
      <RolePermissionsList roleName={role.name} modules={builder.modules} held={held} />
      {/* The held modules are not on DMS's tree yet, so a role shows none of them. */}
      <p className={panel.note}>
        Site Services, Installation &amp; Tech Support, E-Commerce and Tools join the role
        builder once they are rebuilt.
      </p>
    </>
  );
}

/** Who holds it: DMS settings -> Users, matched on each person's DMS role. */
function Holders({ role }: { role: DmsRole }) {
  const { data: users, isPending, isError } = useDmsUsers();

  if (isPending) return <p className={panel.note}>Loading…</p>;
  if (isError) return <p className={panel.note}>Could not load who holds this role.</p>;

  const holders = users.filter((user) =>
    role.code === "owner" ? user.is_owner : user.role?.code === role.code,
  );
  if (holders.length === 0) {
    return (
      <p className={panel.note}>
        Nobody has this role yet. Give it in Users &rarr; Add User or Edit.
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
    </div>
  );
}
