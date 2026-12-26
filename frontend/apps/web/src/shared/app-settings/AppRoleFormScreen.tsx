/**
 * An app's Roles -> NEW ROLE and EDIT ROLE, on their own page (the big
 * form format, `formPageStyles`), as the Admin panel's (2026-11-28):
 *
 *   Role       Role name*, Copy permissions from (New Role only: a built-in
 *              role or one of the organisation's own), Description.
 *   Permissions  the role builder's grid on the app's section tree, shared with
 *              the Admin panel (`RolePermissionGrid`): ticking anything ticks
 *              View; unticking View clears the row; Full ticks the row.
 *
 * The server checks every rule again, and that nobody builds a role with more
 * than they hold. Save and Cancel go back to the list (New) or the role (Edit).
 *
 * R2 (2026-12-18): A ROLE BELONGS TO A TERRITORY.
 *   Territory  the OWNER's New Role only: where it belongs, the organisation by
 *              default (any territory running the app). Anybody else's goes to their
 *              own territory, so they are not asked. Fixed once made: Edit shows
 *              it, read-only.
 *   Shared     only on an organisation role: every territory may then give it
 *              (not change it). Switching it off stops new giving; whoever holds
 *              it keeps it.
 */

import { asProblem, KIND_LABEL, type TerritoryKind } from "@xpredict/api-client";
import {
  ErrorState,
  RolePermissionGrid,
  formPageStyles as page,
  listPageStyles as listStyles,
  rolePermissionCount,
} from "@xpredict/ui";
import { ArrowLeftIcon } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { useShellContext } from "../../shell/context";
import styles from "./AppRoleFormScreen.module.css";
import { EXAMPLE_ROLE, PAGES_NOT_YET, type AppRoleBuilder, type AppRoleInput } from "./roles";
import { useSettingsApp } from "./settingsApp";
import {
  useCreateAppRole,
  useAppRoleBuilder,
  useAppRoles,
  useUpdateAppRole,
} from "./useAppRoles";
import { useAppInviteTerritories } from "./useAppUsers";

interface EditedRole {
  code: string;
  name: string;
  summary: string;
  permissions: string[];
  territoryId: string | null;
  territoryName: string | null;
  shared: boolean;
}

export function AppRoleFormScreen({ mode }: { mode: "new" | "edit" }) {
  const app = useSettingsApp();
  const { roleCode = "" } = useParams<{ roleCode: string }>();
  const roles = useAppRoles();
  const builder = useAppRoleBuilder();
  const rolesPath = `${app.path}/roles`;
  const editing = mode === "edit";
  const backPath = editing ? `${rolesPath}/${roleCode}` : rolesPath;

  let body;
  if (roles.isPending || builder.isPending) {
    body = <p className={listStyles.missing}>Loading {app.name}&rsquo;s pages…</p>;
  } else if (roles.isError || builder.isError) {
    const failure = asProblem(roles.error ?? builder.error);
    body = (
      <ErrorState
        title="Could not load the role builder"
        code={failure.code}
        traceId={failure.trace_id}
        onRetry={() => {
          void roles.refetch();
          void builder.refetch();
        }}
      />
    );
  } else if (editing) {
    const role = roles.data.find((r) => r.code === roleCode);
    const template = builder.data.templates.find((t) => t.code === roleCode);
    body =
      !role || role.built_in || !role.editable || !template ? (
        <p className={listStyles.missing}>
          {role?.built_in
            ? "Built-in roles cannot be changed."
            : role && !role.editable
              ? "This role is not yours to change."
              : "This role does not exist, or was deleted."}
        </p>
      ) : (
        <RoleForm
          builder={builder.data}
          backPath={backPath}
          editing={{
            code: role.code,
            name: role.name,
            summary: role.summary,
            permissions: template.permissions,
            territoryId: role.territory_id,
            territoryName: role.territory_name,
            shared: role.shared,
          }}
        />
      );
  } else {
    body = <RoleForm builder={builder.data} backPath={backPath} />;
  }

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <Link to={backPath} className={page.back} aria-label="Back">
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </Link>
          <div>
            <h1 className={page.title}>{editing ? "Edit Role" : "New Role"}</h1>
          </div>
        </div>
      </header>
      {body}
    </div>
  );
}

interface RoleFormProps {
  builder: AppRoleBuilder;
  backPath: string;
  editing?: EditedRole;
}

function RoleForm({ builder, backPath, editing }: RoleFormProps) {
  const app = useSettingsApp();
  const notYet = PAGES_NOT_YET[app.key];
  const { membership } = useShellContext();
  const isOwner = membership.role === "owner";
  // The app's territories (the root is the one of kind "organisation"): the owner's
  // Territory choices, and how anybody tells whether a role is the organisation's.
  const places = useAppInviteTerritories();
  const rootId = places.data?.territories.find((t) => t.kind === "organisation")?.id ?? null;
  const [territory, setTerritory] = useState("");
  const [shared, setShared] = useState(editing?.shared ?? false);
  const atOrganisation = editing
    ? editing.territoryId !== null && editing.territoryId === rootId
    : isOwner
      ? territory === "" || territory === rootId
      : rootId !== null && membership.territory?.id === rootId;
  const navigate = useNavigate();
  const create = useCreateAppRole();
  const update = useUpdateAppRole();
  const saving = create.isPending || update.isPending;
  const allowed = app.can(editing ? "role.update" : "role.create");

  const [name, setName] = useState(editing?.name ?? "");
  const [description, setDescription] = useState(editing?.summary ?? "");
  const [held, setHeld] = useState<Set<string>>(() => new Set(editing?.permissions ?? []));
  const [nameError, setNameError] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const total = rolePermissionCount(builder.modules);

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!allowed || saving) return;
    setProblem(null);
    setNameError(null);
    if (!name.trim()) {
      setNameError("Enter a role name.");
      return;
    }
    if (held.size === 0) {
      setProblem("Tick at least one permission.");
      return;
    }
    const body: AppRoleInput = {
      name: name.trim(),
      description: description.trim(),
      permissions: [...held],
    };
    // Shared only on an organisation role; left out otherwise (Edit: unchanged).
    if (atOrganisation) body.shared = shared;
    if (!editing && isOwner && territory && territory !== rootId) body.territory = territory;
    const done = { onSuccess: () => void navigate(backPath) };
    const failed = (failure: unknown) => {
      const found = asProblem(failure);
      const message = found.errors?.[0]?.detail ?? found.detail;
      if (found.code === "role_name_taken") setNameError(message);
      else setProblem(message);
    };
    if (editing) {
      update.mutate({ code: editing.code, body }, { ...done, onError: failed });
    } else {
      create.mutate(body, { ...done, onError: failed });
    }
  }

  return (
    <>
      <form id="app-role-form" className={page.body} onSubmit={handleSubmit} noValidate>
        {!allowed && (
          <p className={page.notice}>
            You can view roles but not {editing ? "edit" : "build"} them.
          </p>
        )}
        {problem && (
          <p className={page.banner} role="alert">
            {problem}
          </p>
        )}

        <section className={page.card} aria-labelledby="app-role-card">
          <h2 id="app-role-card" className={page.cardTitle}>
            Role
          </h2>
          <div className={page.pair}>
            <div className={page.field}>
              <label className={page.label} htmlFor="app-role-name">
                Role name<span className={page.required}>*</span>
              </label>
              <input
                id="app-role-name"
                className={page.input}
                maxLength={100}
                value={name}
                placeholder={`e.g. ${EXAMPLE_ROLE[app.key]}`}
                aria-invalid={nameError ? true : undefined}
                aria-describedby={nameError ? "app-role-name-error" : undefined}
                onChange={(event) => {
                  setName(event.target.value);
                  setNameError(null);
                }}
              />
              {nameError && (
                <p id="app-role-name-error" className={page.fieldError}>
                  {nameError}
                </p>
              )}
            </div>
            {!editing && (
              <div className={page.field}>
                <label className={page.label} htmlFor="app-role-copy">
                  Copy permissions from
                </label>
                <select
                  id="app-role-copy"
                  className={page.select}
                  defaultValue=""
                  onChange={(event) => {
                    const template = builder.templates.find((t) => t.code === event.target.value);
                    setHeld(new Set(template?.permissions ?? []));
                  }}
                >
                  <option value="">Start blank</option>
                  {builder.templates.map((template) => (
                    <option key={template.code} value={template.code}>
                      {template.name}
                    </option>
                  ))}
                </select>
              </div>
            )}
            {isOwner && !editing && (
              <div className={page.field}>
                <label className={page.label} htmlFor="app-role-territory">
                  Territory
                </label>
                <select
                  id="app-role-territory"
                  className={page.select}
                  value={territory}
                  disabled={places.isPending || places.isError}
                  onChange={(event) => {
                    setTerritory(event.target.value);
                    if (event.target.value && event.target.value !== rootId) setShared(false);
                  }}
                >
                  <option value="">
                    {places.isPending ? "Loading territories…" : "The organisation"}
                  </option>
                  {places.data?.territories
                    .filter((place) => place.kind !== "organisation")
                    .map((place) => (
                      <option key={place.id} value={place.id}>
                        {`${place.name} (${KIND_LABEL[place.kind as TerritoryKind]})`}
                      </option>
                    ))}
                </select>
                <p className={page.hint}>
                  Only people working there can hold it; its own admins see and manage it.
                </p>
              </div>
            )}
            {editing?.territoryName && (
              <div className={page.field}>
                <span className={page.label}>Territory</span>
                <p className={styles.readOnly}>{editing.territoryName}</p>
              </div>
            )}
            {atOrganisation && (
              <div className={`${page.field} ${page.fieldWide}`}>
                <label className={styles.check}>
                  <input
                    type="checkbox"
                    checked={shared}
                    onChange={(event) => setShared(event.target.checked)}
                  />
                  <span>
                    Shared with every territory
                    <span className={page.hint}>
                      {" "}
                      — every territory&rsquo;s admins may give it, but only the organisation
                      changes it. Switching it off stops new giving; whoever holds it keeps it.
                    </span>
                  </span>
                </label>
              </div>
            )}
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="app-role-description">
                Description
              </label>
              <textarea
                id="app-role-description"
                className={page.textarea}
                rows={3}
                maxLength={500}
                placeholder="Max. 500 characters"
                value={description}
                onChange={(event) => setDescription(event.target.value)}
              />
            </div>
          </div>
        </section>

        <section className={page.card} aria-labelledby="app-role-permissions">
          <div className={page.cardHeader}>
            <h2 id="app-role-permissions" className={page.cardTitle}>
              Permissions
            </h2>
            <p className={page.hint} aria-live="polite">
              {held.size} of {total} permissions selected
            </p>
          </div>
          <RolePermissionGrid modules={builder.modules} held={held} onChange={setHeld} />
          <p className={page.notice}>
            Ticking any action ticks View too: you cannot act on a page you cannot see.
            {notYet && ` ${notYet}`}
          </p>
        </section>
      </form>

      <footer className={page.footer}>
        <button
          type="submit"
          form="app-role-form"
          className={page.btnPrimary}
          disabled={saving || !allowed}
        >
          {saving ? "Saving…" : "Save"}
        </button>
        <button
          type="button"
          className={page.btnSecondary}
          onClick={() => void navigate(backPath)}
          disabled={saving}
        >
          Cancel
        </button>
      </footer>
    </>
  );
}
