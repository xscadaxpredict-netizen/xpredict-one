/**
 * NEW / EDIT AMC TYPE (the owner, 2026-12-07), its own page: the name (unique),
 * a short description, what it covers (labour and parts, or labour only), and
 * its CLAUSES in order -- copied onto each new AMC plan of this type; plans
 * already made keep their own. Documents are added on the type's panel.
 *
 * ITS TERRITORY (R4, 2026-12-19): the owner's to choose on New, anybody else's
 * is where they work; used on records filed there only. An ORGANISATION type has
 * "Shared with every territory", ticked by default as on New Item. Shown, not
 * changed, on Edit. A shared type is not a territory's to edit.
 */

import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page, listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useAccess } from "../../../../shell/access";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import { ClausesEditor } from "../../../../shared/components/ClausesEditor";
import { KIND_LABEL } from "@xpredict/api-client";
import type { AmcTypePlace, AmcTypeRecord } from "./amcTypes";
import { amcTypesPath, SHARED_NOTE } from "./amcTypeWords";
import {
  useAmcTypePlaces,
  useAmcTypes,
  useCreateAmcType,
  useUpdateAmcType,
} from "./useAmcTypes";

/** "Delhi Motors (Dealer)" -- as every territory picker reads (no dashes). */
function placeLabel(place: AmcTypePlace): string {
  return `${place.name} (${KIND_LABEL[place.kind]})`;
}

export function AmcTypeFormScreen() {
  const { membership } = useShellContext();
  const { typeId } = useParams<{ typeId: string }>();
  const navigate = useNavigate();
  const list = amcTypesPath(membership.org_slug);
  const { data: types, isPending } = useAmcTypes();
  const existing = typeId ? types?.find((t) => t.id === typeId) : undefined;

  if (typeId && isPending) return <p className={listStyles.missing}>Loading the AMC type…</p>;
  if (typeId && !existing) {
    return (
      <p className={listStyles.missing} role="status">
        That AMC type does not exist.{" "}
        <Link to={list} className={listStyles.linkButton}>
          Back to AMC types
        </Link>
      </p>
    );
  }
  return (
    <AmcTypeForm
      key={typeId ?? "new"}
      existing={existing}
      onCancel={() => void navigate(existing ? `${list}/${existing.id}` : list)}
      onSaved={(saved) => void navigate(`${list}/${saved.id}`)}
    />
  );
}

function AmcTypeForm({
  existing,
  onCancel,
  onSaved,
}: {
  existing: AmcTypeRecord | undefined;
  onCancel: () => void;
  onSaved: (saved: AmcTypeRecord) => void;
}) {
  const access = useAccess();
  const { membership } = useShellContext();
  const permitted = access.can(existing ? "dms.amc_type.update" : "dms.amc_type.create");
  const allowed = permitted && (existing ? existing.editable : true);
  const { data: places } = useAmcTypePlaces(!existing && permitted);
  // Blank until chosen: the server files it at the person's own place, which
  // is also the first one offered (the root for the owner).
  const [territoryId, setTerritoryId] = useState("");
  const shownTerritory = territoryId || places?.[0]?.id || "";
  const atOrganisation = existing
    ? existing.territory_name === membership.org_name
    : places?.find((place) => place.id === shownTerritory)?.kind === "organisation";
  const [shared, setShared] = useState(existing?.shared ?? true);
  const [name, setName] = useState(existing?.name ?? "");
  const [description, setDescription] = useState(existing?.description ?? "");
  const [coversParts, setCoversParts] = useState(existing?.covers_parts ?? true);
  const [clauses, setClauses] = useState<string[]>(existing?.clauses.map((c) => c.text) ?? []);
  const [errors, setErrors] = useState<{ name?: string; form?: string }>({});
  const create = useCreateAmcType();
  const update = useUpdateAmcType();
  const saving = create.isPending || update.isPending;

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim()) {
      setErrors({ name: "Give the AMC type a name." });
      return;
    }
    setErrors({});
    const input = {
      ...(existing ? {} : { territory_id: shownTerritory || undefined }),
      name: name.trim(),
      description: description.trim(),
      covers_parts: coversParts,
      ...(atOrganisation ? { shared } : {}),
      clauses: clauses.map((c) => c.trim()).filter(Boolean),
    };
    const onError = (err: unknown) =>
      setErrors({ form: apiErrorMessage(err, "The AMC type was not saved. Please try again.") });
    if (existing) update.mutate({ typeId: existing.id, input }, { onSuccess: onSaved, onError });
    else create.mutate(input, { onSuccess: onSaved, onError });
  };

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <button type="button" className={page.back} onClick={onCancel} aria-label="Back">
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>{existing ? `Edit ${existing.name}` : "New AMC Type"}</h1>
            <p className={page.subtitle}>A kind of maintenance contract, with its own terms.</p>
          </div>
        </div>
      </header>

      <form id="amc-type-form" className={page.body} onSubmit={handleSubmit} noValidate>
        {!allowed && (
          <p className={page.notice}>
            {permitted && existing
              ? SHARED_NOTE
              : `You can view AMC types but not ${existing ? "edit" : "make"} them.`}
          </p>
        )}
        {errors.form && (
          <p className={page.banner} role="alert">
            {errors.form}
          </p>
        )}

        <section className={page.card} aria-labelledby="amct-card-type">
          <h2 id="amct-card-type" className={page.cardTitle}>
            AMC type
          </h2>
          <div className={page.pair}>
            <div className={page.field}>
              <label className={page.label} htmlFor="amct-name">
                Name<span className={page.required}>*</span>
              </label>
              <input
                id="amct-name"
                className={page.input}
                value={name}
                placeholder="e.g. Gold"
                aria-invalid={errors.name ? true : undefined}
                onChange={(event) => setName(event.target.value)}
              />
              {errors.name && (
                <p className={page.fieldError} role="alert">
                  {errors.name}
                </p>
              )}
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="amct-territory">
                Territory{!existing && <span className={page.required}>*</span>}
              </label>
              {existing ? (
                <input
                  id="amct-territory"
                  className={page.input}
                  value={existing.territory_name}
                  readOnly
                  disabled
                />
              ) : (
                <select
                  id="amct-territory"
                  className={page.select}
                  value={shownTerritory}
                  disabled={!places || places.length === 0}
                  onChange={(event) => setTerritoryId(event.target.value)}
                >
                  {!places && <option value="">Loading…</option>}
                  {places?.map((place) => (
                    <option key={place.id} value={place.id}>
                      {placeLabel(place)}
                    </option>
                  ))}
                </select>
              )}
              <p className={page.hint}>
                {existing
                  ? "Fixed once made."
                  : atOrganisation
                    ? "Fixed once made."
                    : "Used only on AMC quotes, sales orders and plans filed here. Fixed once made."}
              </p>
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="amct-covers">
                Covers
              </label>
              <select
                id="amct-covers"
                className={page.select}
                value={coversParts ? "yes" : "no"}
                onChange={(event) => setCoversParts(event.target.value === "yes")}
              >
                <option value="yes">Labour and parts</option>
                <option value="no">Labour only (parts charged)</option>
              </select>
            </div>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="amct-description">
                Description
              </label>
              <input
                id="amct-description"
                className={page.input}
                value={description}
                placeholder="A short line shown when picking the type"
                onChange={(event) => setDescription(event.target.value)}
              />
            </div>
            {atOrganisation && (
              <div className={`${page.field} ${page.fieldWide}`}>
                <label style={{ display: "flex", alignItems: "center", gap: "var(--space-2)" }}>
                  <input
                    type="checkbox"
                    checked={shared}
                    onChange={(event) => setShared(event.target.checked)}
                  />
                  Shared with every territory
                </label>
                <p className={page.hint}>
                  Every territory may use it on its AMC quotes, sales orders and plans, but only the
                  organisation changes it. Switching it off stops new use; whatever is already on it
                  keeps it.
                </p>
              </div>
            )}
          </div>
        </section>

        <section className={page.card} aria-labelledby="amct-card-clauses">
          <h2 id="amct-card-clauses" className={page.cardTitle}>
            Clauses
          </h2>
          <p className={page.hint}>
            Copied onto each new AMC plan of this type, where they can be changed for that
            customer. Plans already made keep their own.
          </p>
          <ClausesEditor
            clauses={clauses}
            onChange={setClauses}
            idPrefix="amct-clause"
            emptyHint="No clauses yet, e.g. “Two preventive visits a year.”"
          />
        </section>
      </form>

      <footer className={page.footer}>
        <button type="submit" form="amc-type-form" className={page.btnPrimary} disabled={saving || !allowed}>
          {saving ? "Saving…" : "Save AMC Type"}
        </button>
        <button type="button" className={page.btnSecondary} onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </footer>
    </div>
  );
}
