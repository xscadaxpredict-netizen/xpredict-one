/**
 * DMS settings -> Roles -> NEW ROLE and EDIT ROLE, on their own page (the big
 * form format, `formPageStyles`), as the Admin panel's (2026-11-28):
 *
 *   Role       Role name*, Copy permissions from (New Role only: a built-in
 *              DMS role or one of the organisation's own), Description.
 *   Permissions  the role builder's grid on DMS's section tree, shared with
 *              the Admin panel (`RolePermissionGrid`): ticking anything ticks
 *              View; unticking View clears the row; Full ticks the row.
 *
 * The server checks every rule again, and that nobody builds a role with more
 * than they hold. Save and Cancel go back to the list (New) or the role (Edit).
 */

import { asProblem } from "@xpredict/api-client";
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

import { useSettingsAccess } from "./settingsAccess";
import { useShellContext } from "../../../shell/context";
import type { DmsRoleBuilder } from "./roles";
import {
  useCreateDmsRole,
  useDmsRoleBuilder,
  useDmsRoles,
  useUpdateDmsRole,
} from "./useDmsRoles";

interface EditedRole {
  code: string;
  name: string;
  summary: string;
  permissions: string[];
}

export function DmsRoleFormScreen({ mode }: { mode: "new" | "edit" }) {
  const { membership, app } = useShellContext();
  const { roleCode = "" } = useParams<{ roleCode: string }>();
  const roles = useDmsRoles();
  const builder = useDmsRoleBuilder();
  const rolesPath = `/${membership.org_slug}/${app?.key ?? "dms"}/settings/roles`;
  const editing = mode === "edit";
  const backPath = editing ? `${rolesPath}/${roleCode}` : rolesPath;

  let body;
  if (roles.isPending || builder.isPending) {
    body = <p className={listStyles.missing}>Loading DMS&rsquo;s pages…</p>;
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
      !role || role.built_in || !template ? (
        <p className={listStyles.missing}>
          {role?.built_in
            ? "Built-in roles cannot be changed."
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
  builder: DmsRoleBuilder;
  backPath: string;
  editing?: EditedRole;
}

function RoleForm({ builder, backPath, editing }: RoleFormProps) {
  const access = useSettingsAccess();
  const navigate = useNavigate();
  const create = useCreateDmsRole();
  const update = useUpdateDmsRole();
  const saving = create.isPending || update.isPending;
  const allowed = access.can(editing ? "dms.role.update" : "dms.role.create");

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
    const body = { name: name.trim(), description: description.trim(), permissions: [...held] };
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
      <form id="dms-role-form" className={page.body} onSubmit={handleSubmit} noValidate>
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

        <section className={page.card} aria-labelledby="dms-role-card">
          <h2 id="dms-role-card" className={page.cardTitle}>
            Role
          </h2>
          <div className={page.pair}>
            <div className={page.field}>
              <label className={page.label} htmlFor="dms-role-name">
                Role name<span className={page.required}>*</span>
              </label>
              <input
                id="dms-role-name"
                className={page.input}
                maxLength={100}
                value={name}
                placeholder="e.g. Field Sales"
                aria-invalid={nameError ? true : undefined}
                aria-describedby={nameError ? "dms-role-name-error" : undefined}
                onChange={(event) => {
                  setName(event.target.value);
                  setNameError(null);
                }}
              />
              {nameError && (
                <p id="dms-role-name-error" className={page.fieldError}>
                  {nameError}
                </p>
              )}
            </div>
            {!editing && (
              <div className={page.field}>
                <label className={page.label} htmlFor="dms-role-copy">
                  Copy permissions from
                </label>
                <select
                  id="dms-role-copy"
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
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="dms-role-description">
                Description
              </label>
              <textarea
                id="dms-role-description"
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

        <section className={page.card} aria-labelledby="dms-role-permissions">
          <div className={page.cardHeader}>
            <h2 id="dms-role-permissions" className={page.cardTitle}>
              Permissions
            </h2>
            <p className={page.hint} aria-live="polite">
              {held.size} of {total} permissions selected
            </p>
          </div>
          <RolePermissionGrid modules={builder.modules} held={held} onChange={setHeld} />
          <p className={page.notice}>
            Ticking any action ticks View too: you cannot act on a page you cannot see. Site
            Services, Installation &amp; Tech Support, E-Commerce and Tools join here once they
            are rebuilt.
          </p>
        </section>
      </form>

      <footer className={page.footer}>
        <button
          type="submit"
          form="dms-role-form"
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
