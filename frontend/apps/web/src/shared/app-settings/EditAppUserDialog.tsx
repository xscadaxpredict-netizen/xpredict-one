/**
 * Edit, on an app's Users page (the owner, 2026-11-24): the Admin panel's
 * Edit -- first name, last name, email -- PLUS their role in the app.
 *
 * EVERY ROLE OF THE APP IS OFFERED (`users/<id>/roles/`; the owner, 2026-11-24: only
 * app roles -- a role says WHAT, the territory WHERE).
 *
 * ONLY A ROLE BELOW YOUR OWN (the owner, 2026-12-23): the others are greyed,
 * saying why; the role they hold now stays choosable. ON YOUR OWN ROW only the
 * name is yours: role and position are shown, not changed.
 *
 * TERRITORY IS SHOWN, NOT CHANGED (the owner, 2026-12-15): a person works at
 * one territory at most, given and taken only on the territory's People tab in
 * the Admin panel (Remove, then Assign users) -- so Edit cannot move anybody.
 * CAN SEE RECORDS OF (T4b): the territories UNDER their own that they also
 * see -- exactly what is ticked; their place locked. Somebody placed nowhere
 * has nothing to tick; somebody pending has no place yet (C83).
 *
 * A JOINED PERSON'S EMAIL IS HOW THEY SIGN IN and cannot change (C25); a
 * pending person's still can, as in the Admin panel.
 */

import { useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";
import {
  TERRITORIES_PAGE,
  asProblem,
  buildTree,
  sightRows,
  useTerritories,
  whyNotGiven,
} from "@xpredict/api-client";

import { TerritoryTickList } from "@xpredict/ui";

import { Button } from "../../shell/components/Button";
import { FormBanner } from "../../shell/components/FormBanner";
import { TextField } from "../../shell/components/TextField";
import styles from "../../shell/admin/components/EditUserDialog.module.css";
import pickerStyles from "../../shell/admin/components/RolePicker.module.css";
import type { AppUser } from "./api";
import { PositionSelect } from "./PositionSelect";
import { useSettingsApp } from "./settingsApp";
import { useAppPersonRoles, useUpdateAppUser } from "./useAppUsers";

const editSchema = z.object({
  first_name: z.string().trim().min(1, "Enter a first name."),
  last_name: z.string().trim().min(1, "Enter a last name."),
  email: z.string().trim().min(1, "Enter an email address.").email("Enter a valid email address."),
  role: z.string().min(1, "Choose a role."),
  // Their position in the app: required, and changed here (the owner, 2026-11-27).
  position: z.string().min(1, "Choose a position."),
});

type EditFields = z.infer<typeof editSchema>;

interface EditAppUserDialogProps {
  user: AppUser;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function EditAppUserDialog({ user, open, onOpenChange }: EditAppUserDialogProps) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className={styles.overlay} />
        <Dialog.Content className={styles.dialog}>
          {/* Keyed on the person and on open: reopening starts from what is saved. */}
          <EditForm
            key={`${user.id}-${String(open)}`}
            user={user}
            onDone={() => onOpenChange(false)}
          />
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function EditForm({ user, onDone }: { user: AppUser; onDone: () => void }) {
  const app = useSettingsApp();
  const isPending = user.status === "pending";
  const [formError, setFormError] = useState<{ message: string; traceId?: string } | null>(null);
  const { data: roles, isPending: rolesLoading, isError: rolesFailed } = useAppPersonRoles(user.id);
  const { mutateAsync: update, isPending: saving } = useUpdateAppUser();
  const { data: territories } = useTerritories();
  const places = user.places;
  // "Can see records of" (T4b): the ticks under their place.
  const [canSee, setCanSee] = useState(() => user.can_see.map((place) => place.id));
  const tree = buildTree(territories ?? []);
  const sight = sightRows(
    tree,
    { code: app.key, name: app.name },
    places.map((place) => place.id),
  );

  const {
    register,
    handleSubmit,
    watch,
    formState: { errors },
  } = useForm<EditFields>({
    resolver: zodResolver(editSchema),
    mode: "onSubmit",
    reValidateMode: "onChange",
    defaultValues: {
      first_name: user.first_name,
      last_name: user.last_name,
      email: user.email,
      role: user.role?.code ?? "",
      position: user.position?.id ?? "",
    },
  });

  const chosen = roles?.find((role) => role.code === watch("role"));

  async function onSubmit(values: EditFields) {
    setFormError(null);
    try {
      await update({
        userId: user.id,
        // What they can see goes with the save -- for somebody who has joined.
        // Your own save changes your name only: the rest goes back as it is.
        body:
          isPending || user.is_you
          ? values
          : {
              ...values,
              // Only what the list shows, never their place (seen by rule): a
              // tick from before the rule, beside or above it, lets go here.
              // Not sent at all until the tree has loaded -- an empty list
              // then would clear every tick they have.
              ...(territories && {
                can_see: canSee.filter((id) => sight.some((row) => row.id === id && !row.locked)),
              }),
            },
      });
      onDone();
    } catch (error) {
      const problem = asProblem(error);
      setFormError({
        message: problem.detail,
        traceId: problem.status >= 500 ? problem.trace_id : undefined,
      });
    }
  }

  return (
    <>
      <div className={styles.header}>
        <Dialog.Title className={styles.title}>Edit user</Dialog.Title>
        <Dialog.Description className={styles.description}>
          {user.is_you
            ? "Your name. Your role, position and what you can see are changed by somebody above you."
            : `Their basic information, their role and position in ${app.name}, and what they can see.`}
        </Dialog.Description>
      </div>

      <form className={styles.form} onSubmit={(e) => void handleSubmit(onSubmit)(e)} noValidate>
        <div className={styles.body}>
          {formError && <FormBanner traceId={formError.traceId}>{formError.message}</FormBanner>}

          <div className={styles.pair}>
            <TextField
              label="First name"
              required
              autoFocus
              error={errors.first_name?.message}
              {...register("first_name")}
            />
            <TextField
              label="Last name"
              required
              error={errors.last_name?.message}
              {...register("last_name")}
            />
          </div>

          <TextField
            label="Email"
            type="email"
            required
            readOnly={!isPending}
            aria-describedby="app-email-note"
            error={errors.email?.message}
            {...register("email")}
          />
          <p id="app-email-note" className={styles.hint}>
            {isPending
              ? "They have not joined yet, so this can still be corrected."
              : "This is how they sign in, so it cannot be changed here."}
          </p>

          {user.is_you ? (
            <>
              <TextField label={`Role in ${app.name}`} readOnly value={user.role?.name ?? "—"} />
              <TextField label="Position" readOnly value={user.position?.name ?? "—"} />
            </>
          ) : (
            <>
              <div className={pickerStyles.field}>
                <label className={pickerStyles.label} htmlFor="app-edit-role">
                  Role in {app.name}
                </label>
                {/*
                  THE FORM'S SELECT EXISTS ONLY ONCE THE ROLES DO. Swapping its
                  options under it (current role first, then the full list) made the
                  browser fall back to the FIRST option while the form still held the
                  saved one -- the screen showed one role and Save would have sent
                  another. Mounted with its options, it starts on the saved role.
                */}
                {roles ? (
                  <select
                    id="app-edit-role"
                    className={pickerStyles.select}
                    aria-invalid={errors.role ? true : undefined}
                    aria-describedby={errors.role ? "app-edit-role-error" : undefined}
                    {...register("role")}
                  >
                    {!roles.some((role) => role.code === user.role?.code) && (
                      <option value="">Select a role…</option>
                    )}
                    {roles.map((role) => {
                      // The role they hold now stays choosable, so the select shows it.
                      const offered = role.grantable || role.code === user.role?.code;
                      return (
                        <option key={role.code} value={role.code} disabled={!offered}>
                          {offered ? role.name : `${role.name} — ${whyNotGiven(role) ?? ""}`}
                        </option>
                      );
                    })}
                  </select>
                ) : (
                  <select id="app-edit-role" className={pickerStyles.select} disabled>
                    <option>{rolesFailed ? "Could not load roles" : "Loading roles…"}</option>
                  </select>
                )}
                {errors.role && (
                  <p id="app-edit-role-error" className={pickerStyles.note} role="alert">
                    {errors.role.message}
                  </p>
                )}
                {chosen && <p className={pickerStyles.hint}>{chosen.summary}</p>}
              </div>

              <PositionSelect
                id="app-edit-position"
                registration={register("position")}
                error={errors.position?.message}
                current={user.position?.id}
              />
            </>
          )}

          <TextField
            label="Business"
            readOnly
            aria-describedby="app-territory-note"
            value={
              isPending
                ? "Placed once they have joined"
                : places.length > 0
                  ? places.map((place) => place.name).join(", ")
                  : "Not placed yet"
            }
          />
          <p id="app-territory-note" className={styles.hint}>
            Changed in the Admin panel: {TERRITORIES_PAGE} → the business's People tab.
          </p>

          {!isPending && !user.is_you && territories && (
            <div className={pickerStyles.field}>
              <span className={pickerStyles.label}>Can see records of</span>
              <TerritoryTickList
                rows={sight}
                value={canSee}
                onChange={setCanSee}
                label="Can see records of"
              />
              <p className={pickerStyles.hint}>
                Businesses under where they work. A tick gives that business only — not what is
                under it, and not businesses added later.
              </p>
            </div>
          )}
        </div>

        <div className={styles.actions}>
          <Dialog.Close asChild>
            <Button type="button" variant="secondary">
              Cancel
            </Button>
          </Dialog.Close>
          {/* `disabled` replaces the button's own busy rule, so saving is named too. */}
          <Button type="submit" isLoading={saving} disabled={rolesLoading || saving}>
            {saving ? "Saving…" : "Save changes"}
          </Button>
        </div>
      </form>
    </>
  );
}
