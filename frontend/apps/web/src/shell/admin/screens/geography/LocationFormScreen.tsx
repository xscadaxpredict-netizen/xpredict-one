/**
 * NEW LOCATION and EDIT LOCATION -- one form on its OWN PAGE (the geography
 * tree, 2026-12-22), in the big-form format (`formPageStyles`), like the
 * position chart's: name and "In" (where it sits); Save / Cancel.
 *
 * EDIT IS THIS PAGE FILLED IN, and changing "In" MOVES the location and
 * everything under it -- no separate Move. "In" never offers the location
 * itself or anything under it.
 *
 *   admin/geography/new
 *   admin/geography/<id>/edit
 *
 * THE SERVER DECIDES (C19): a taken name or a refused move shows on its field.
 */

import { useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { asProblem } from "@xpredict/api-client";
import { ErrorState, formPageStyles as page, listPageStyles as listStyles } from "@xpredict/ui";

import { useAccess } from "../../../access";
import { useShellContext } from "../../../context";
import {
  buildMap,
  locationsUnder,
  type LocationInput,
  type LocationMap,
  type LocationNode,
} from "../../api/geography";
import { useCreateLocation, useLocations, useUpdateLocation } from "../../hooks/useGeography";

export function LocationFormScreen({ mode }: { mode: "new" | "edit" }) {
  const { membership } = useShellContext();
  const { locationId } = useParams<{ locationId: string }>();
  const { data: locations, isPending, isError, error, refetch } = useLocations();
  const map = useMemo(() => buildMap(locations ?? []), [locations]);
  const navigate = useNavigate();

  const mapPath = `/${membership.org_slug}/admin/geography`;
  const editing = mode === "edit";
  const node = locationId ? map.byId.get(locationId) : undefined;
  const backPath = editing && locationId ? `${mapPath}/${locationId}` : mapPath;

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <Link to={backPath} className={page.back} aria-label="Back">
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </Link>
          <div>
            <h1 className={page.title}>{editing ? "Edit Location" : "New Location"}</h1>
          </div>
        </div>
      </header>

      {isPending && <p className={listStyles.missing}>Loading the map…</p>}
      {isError && (
        <ErrorState
          title="Could not load the map"
          code={asProblem(error).code}
          traceId={asProblem(error).trace_id}
          onRetry={() => void refetch()}
        />
      )}

      {locations && editing && (!node || node.location.is_root) && (
        <p className={listStyles.missing} role="status">
          {node
            ? "This is the top of the map. It is not edited here."
            : "That location is not on the map."}{" "}
          <Link to={mapPath} className={listStyles.linkButton}>
            Back to the map
          </Link>
        </p>
      )}

      {locations && map.root && (!editing || (node && !node.location.is_root)) && (
        <LocationForm
          map={map}
          editing={node}
          onCancel={() => void navigate(backPath)}
          onSaved={(id) => void navigate(`${mapPath}/${id}`)}
        />
      )}
    </div>
  );
}

type Errors = Partial<Record<"name" | "parent" | "form", string>>;

function LocationForm({
  map,
  editing,
  onCancel,
  onSaved,
}: {
  map: LocationMap;
  editing: LocationNode | undefined;
  onCancel: () => void;
  onSaved: (locationId: string) => void;
}) {
  const allowed = useAccess().can(editing ? "admin.geography.update" : "admin.geography.create");
  const create = useCreateLocation();
  const update = useUpdateLocation();
  const saving = create.isPending || update.isPending;
  const rootId = map.root?.location.id ?? "";

  const [name, setName] = useState(editing?.location.name ?? "");
  const [parent, setParent] = useState(editing?.parent?.location.id ?? rootId);
  const [errors, setErrors] = useState<Errors>({});

  // Never itself or anything under it: that would cut the branch off the map.
  const excluded = useMemo(() => {
    if (!editing) return new Set<string>();
    const under = locationsUnder(editing);
    under.add(editing.location.id);
    return under;
  }, [editing]);
  const options = [...map.byId.values()].filter((node) => !excluded.has(node.location.id));

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim()) {
      setErrors({ name: "Name the location." });
      return;
    }
    const body: LocationInput = {
      name: name.trim(),
      // The top shows the organisation: the server takes null for it.
      parent_id: parent === rootId ? null : parent,
    };
    const onError = (err: unknown) => {
      const problem = asProblem(err);
      if (problem.code === "location_name_taken") {
        setErrors({ name: problem.detail });
      } else if (problem.code === "location_move_into_itself") {
        setErrors({ parent: problem.detail });
      } else {
        setErrors({ form: problem.detail || "The location was not saved. Please try again." });
      }
    };
    const onSuccess = (saved: { id: string }) => onSaved(saved.id);
    if (editing) {
      update.mutate({ locationId: editing.location.id, body }, { onSuccess, onError });
    } else {
      create.mutate(body, { onSuccess, onError });
    }
  };

  return (
    <>
      <form id="location-form" className={page.body} onSubmit={handleSubmit} noValidate>
        {!allowed && (
          <p className={page.notice}>
            You can view the map but not {editing ? "edit" : "add"} locations.
          </p>
        )}
        {errors.form && (
          <p className={page.banner} role="alert">
            {errors.form}
          </p>
        )}

        <section className={page.card} aria-labelledby="location-card">
          <h2 id="location-card" className={page.cardTitle}>
            Location
          </h2>
          <div className={page.pair}>
            <div className={page.field}>
              <label className={page.label} htmlFor="location-name">
                Location name<span className={page.required}>*</span>
              </label>
              <input
                id="location-name"
                className={page.input}
                value={name}
                placeholder="e.g. Karnataka"
                aria-invalid={errors.name ? true : undefined}
                aria-describedby={errors.name ? "location-name-error" : undefined}
                onChange={(event) => {
                  setName(event.target.value);
                  setErrors({});
                }}
              />
              {errors.name && (
                <p id="location-name-error" className={page.fieldError}>
                  {errors.name}
                </p>
              )}
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="location-parent">
                In<span className={page.required}>*</span>
              </label>
              <select
                id="location-parent"
                className={page.select}
                value={parent}
                aria-invalid={errors.parent ? true : undefined}
                aria-describedby={errors.parent ? "location-parent-error" : undefined}
                onChange={(event) => {
                  setParent(event.target.value);
                  setErrors({});
                }}
              >
                {options.map((node) => (
                  <option key={node.location.id} value={node.location.id}>
                    {node.location.is_root ? `${node.location.name} (top)` : node.location.name}
                  </option>
                ))}
              </select>
              {errors.parent && (
                <p id="location-parent-error" className={page.fieldError}>
                  {errors.parent}
                </p>
              )}
            </div>
          </div>
        </section>
      </form>

      <footer className={page.footer}>
        <button
          type="submit"
          form="location-form"
          className={page.btnPrimary}
          disabled={saving || !allowed}
        >
          {saving ? "Saving…" : "Save"}
        </button>
        <button type="button" className={page.btnSecondary} onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </footer>
    </>
  );
}
