/**
 * Add User, on an app's Users page (the owner, 2026-11-24; called "Add",
 * not "Invite", at the owner's word, as the Admin panel's): a person --
 * first name, last name, email -- and their ROLE. Nothing about the app: they
 * are invited FROM it, so they get it ("since the user is getting
 * created in the app they will get the app in which they are created").
 *
 * THE ROLES THAT FIT WHERE THEY WILL WORK (R2, 2026-12-18): built-in roles,
 * the organisation's shared ones, and the chosen territory's own; with no
 * territory chosen, a built-in or a shared role only. Changing the territory
 * clears a role that no longer fits -- the picker offers what the save will take.
 *
 * THE ADMIN PANEL'S ADD USER, plus a role: the same dialog styles, the same
 * fields, and the same ending -- nothing is emailed, the inviter gets the link
 * to send themselves (`InviteLinkPanel`, C56).
 */

import { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";
import {
  asProblem,
  KIND_LABEL,
  roleFitsTerritory,
  whyNotGiven,
  type TerritoryKind,
} from "@xpredict/api-client";
import { InfoHint, InviteLinkPanel } from "@xpredict/ui";

import { Button } from "../../shell/components/Button";
import { FormBanner } from "../../shell/components/FormBanner";
import { TextField } from "../../shell/components/TextField";
import dialogStyles from "../../shell/admin/components/InviteUserDialog.module.css";
import pickerStyles from "../../shell/admin/components/RolePicker.module.css";
import { listPageStyles as listStyles } from "@xpredict/ui";
import { PositionSelect } from "./PositionSelect";
import { useSettingsApp } from "./settingsApp";
import {
  useAppInviteLink,
  useAppInviteRoles,
  useAppInviteTerritories,
  useInviteAppUser,
} from "./useAppUsers";

const inviteSchema = z.object({
  first_name: z.string().min(1, "Enter a first name."),
  last_name: z.string().min(1, "Enter a last name."),
  email: z.string().min(1, "Enter an email address.").email("Enter a valid email address."),
  role: z.string().min(1, "Choose a role."),
  // Required wherever an app is given (position chart step 5, 2026-11-27).
  position: z.string().min(1, "Choose a position."),
  // Where they will work (TC1): required of an inviter narrower than the
  // organisation -- checked below against what the server says.
  territory: z.string(),
});

type InviteFields = z.infer<typeof inviteSchema>;

interface AddAppUserDialogProps {
  orgName: string;
}

export function AddAppUserDialog({ orgName }: AddAppUserDialogProps) {
  const [open, setOpen] = useState(false);

  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger className={listStyles.primaryButton}>
        <PlusIcon />
        Add User
      </Dialog.Trigger>

      <Dialog.Portal>
        <Dialog.Overlay className={dialogStyles.overlay} />
        {/* The explanation is behind the ⓘ, as in Add User; the missing
            description is deliberate. */}
        <Dialog.Content className={dialogStyles.dialog} aria-describedby={undefined}>
          {/* Remounted each time it opens: no half-typed form from last time. */}
          <InviteForm key={String(open)} orgName={orgName} onDone={() => setOpen(false)} />
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

interface InviteFormProps {
  orgName: string;
  onDone: () => void;
}

function InviteForm({ orgName, onDone }: InviteFormProps) {
  const app = useSettingsApp().name;
  const [formError, setFormError] = useState<{ message: string; traceId?: string } | null>(
    null,
  );
  const [invited, setInvited] = useState<{ id: string; email: string } | null>(null);

  const { data: roles, isPending: rolesLoading, isError: rolesFailed } = useAppInviteRoles();
  const { mutateAsync: invite, isPending } = useInviteAppUser();
  // The link from the app's own door: whoever may add its users may read it.
  const { mutateAsync: loadLink } = useAppInviteLink();
  const places = useAppInviteTerritories();
  const mustPlace = places.data?.required ?? false;

  const {
    register,
    handleSubmit,
    watch,
    setError,
    setValue,
    formState: { errors },
  } = useForm<InviteFields>({
    resolver: zodResolver(inviteSchema),
    mode: "onSubmit",
    reValidateMode: "onChange",
    defaultValues: {
      first_name: "",
      last_name: "",
      email: "",
      role: "",
      position: "",
      territory: "",
    },
  });

  // R2: only the roles that fit the territory chosen (none: placed nowhere).
  const territory = watch("territory");
  const offered = roles?.filter((role) => roleFitsTerritory(role, territory || null));
  const chosen = offered?.find((role) => role.code === watch("role"));
  const roleStillFits = !watch("role") || chosen !== undefined;
  useEffect(() => {
    if (offered && !roleStillFits) setValue("role", "");
  }, [offered, roleStillFits, setValue]);

  async function onSubmit(values: InviteFields) {
    setFormError(null);
    if (mustPlace && values.territory === "") {
      setError("territory", { message: "Choose the territory where they will work." });
      return;
    }
    try {
      const created = await invite({ ...values, territory: values.territory || null });
      setInvited({ id: created.id, email: created.email });
    } catch (error) {
      const problem = asProblem(error);
      setFormError({
        message: problem.detail,
        traceId: problem.status >= 500 ? problem.trace_id : undefined,
      });
    }
  }

  if (invited) {
    return (
      <>
        <div className={dialogStyles.header}>
          <div className={dialogStyles.titleRow}>
            <Dialog.Title className={dialogStyles.title}>User added</Dialog.Title>
            <InfoHint label="About this link">
              They are added as pending until they join. Nothing has been sent — Xpredict
              One does not email anyone. Anyone who opens this link joins as
              {invited.email}, so send it to them directly.
            </InfoHint>
          </div>
        </div>

        <div className={dialogStyles.body}>
          <InviteLinkPanel
            userId={invited.id}
            email={invited.email}
            version={0}
            isFresh={false}
            loadLink={loadLink}
            describeError={(error) => asProblem(error).detail}
          />
        </div>

        <div className={dialogStyles.actions}>
          <Button type="button" onClick={onDone}>
            Done
          </Button>
        </div>
      </>
    );
  }

  return (
    <>
      <div className={dialogStyles.header}>
        <div className={dialogStyles.titleRow}>
          <Dialog.Title className={dialogStyles.title}>Add user</Dialog.Title>
          <InfoHint label={`About adding somebody to ${app}`}>
            They join {orgName} with {app} and the role you choose, and set their own password.
            Nothing is emailed: you get a link to send them, and they show as Pending until
            they join.
          </InfoHint>
        </div>
      </div>

      <form
        className={dialogStyles.form}
        onSubmit={(event) => void handleSubmit(onSubmit)(event)}
        noValidate
      >
        <div className={dialogStyles.body}>
          {formError && <FormBanner traceId={formError.traceId}>{formError.message}</FormBanner>}

          <div className={dialogStyles.nameRow}>
            <TextField
              label="First name"
              autoFocus
              error={errors.first_name?.message}
              {...register("first_name")}
            />
            <TextField label="Last name" error={errors.last_name?.message} {...register("last_name")} />
          </div>

          <TextField
            label="Email"
            type="email"
            placeholder="name@company.com"
            error={errors.email?.message}
            {...register("email")}
          />

          <div className={pickerStyles.field}>
            <label className={pickerStyles.label} htmlFor="app-invite-role">
              Role in {app}
            </label>
            <select
              id="app-invite-role"
              className={pickerStyles.select}
              disabled={rolesLoading || rolesFailed}
              aria-invalid={errors.role ? true : undefined}
              aria-describedby={errors.role ? "app-invite-role-error" : undefined}
              {...register("role")}
            >
              <option value="">
                {rolesLoading
                  ? "Loading roles…"
                  : rolesFailed
                    ? "Could not load roles"
                    : "Select a role…"}
              </option>
              {offered?.map((role) => (
                <option key={role.code} value={role.code} disabled={!role.grantable}>
                  {role.grantable ? role.name : `${role.name} — ${whyNotGiven(role) ?? ""}`}
                </option>
              ))}
            </select>
            {errors.role && (
              <p id="app-invite-role-error" className={pickerStyles.note} role="alert">
                {errors.role.message}
              </p>
            )}
            {/* The chosen role's own summary: the person choosing is usually not
                the person who will do the job. */}
            {chosen ? (
              <p className={pickerStyles.hint}>{chosen.summary}</p>
            ) : (
              !territory && (
                <p className={pickerStyles.hint}>
                  With no territory, only built-in and shared roles fit. Choose a territory
                  below for its own roles.
                </p>
              )
            )}
          </div>

          <PositionSelect
            id="app-invite-position"
            registration={register("position")}
            error={errors.position?.message}
          />

          {/* WHERE THEY WILL WORK (TC1): only territories running the app inside
              your reach; somebody narrower than the organisation must choose,
              so nobody they add vanishes from their sight. */}
          <div className={pickerStyles.field}>
            <label className={pickerStyles.label} htmlFor="app-invite-territory">
              Territory
            </label>
            <select
              id="app-invite-territory"
              className={pickerStyles.select}
              disabled={places.isPending || places.isError}
              aria-invalid={errors.territory ? true : undefined}
              aria-describedby={errors.territory ? "app-invite-territory-error" : undefined}
              {...register("territory")}
            >
              <option value="">
                {places.isPending
                  ? "Loading territories…"
                  : places.isError
                    ? "Could not load territories"
                    : mustPlace
                      ? "Select a territory…"
                      : "Place them later"}
              </option>
              {places.data?.territories.map((place) => (
                <option key={place.id} value={place.id}>
                  {`${place.name} (${KIND_LABEL[place.kind as TerritoryKind]})`}
                </option>
              ))}
            </select>
            {errors.territory && (
              <p id="app-invite-territory-error" className={pickerStyles.note} role="alert">
                {errors.territory.message}
              </p>
            )}
            <p className={pickerStyles.hint}>
              Where they will work, in every app they hold. They are placed there when they join.
            </p>
          </div>
        </div>

        <div className={dialogStyles.actions}>
          <Dialog.Close asChild>
            <Button type="button" variant="secondary">
              Cancel
            </Button>
          </Dialog.Close>
          <Button type="submit" isLoading={isPending}>
            {isPending ? "Adding…" : "Add user"}
          </Button>
        </div>
      </form>
    </>
  );
}

function PlusIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <path d="M8 3v10M3 8h10" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
    </svg>
  );
}
