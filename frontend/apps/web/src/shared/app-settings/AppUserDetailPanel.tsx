/**
 * A person on an app's Users page, opened beside the list (the owner,
 * 2026-11-24): the Admin panel's person panel, with ONE tab, Basic Info.
 *
 * The same shape as every side panel (`RecordPanel.module.css`): header with
 * the badge, name, email and the row's own ⋮ (`AppUserActions`), the tab row,
 * then the facts, which are the app's: status, role in it and territory, then
 * first name, last name and email.
 */

import { useState, type ReactNode } from "react";
import { DetailPanel, InvitationActions } from "@xpredict/ui";
import { asProblem } from "@xpredict/api-client";
import {
  ChevronDownIcon,
  CircleCheckIcon,
  MailIcon,
  MapPinIcon,
  ShieldIcon,
  UserRoundIcon,
} from "lucide-react";

import { recordPanelStyles as panel } from "@xpredict/ui";
import styles from "../../shell/admin/components/UserDetailPanel.module.css";
import type { AppUser } from "./api";
import { useSettingsApp } from "./settingsApp";
import { useAppInviteLink, useResendAppInvitation } from "./useAppUsers";
import { AppUserActions, displayName } from "./AppUserActions";

interface AppUserDetailPanelProps {
  user: AppUser;
  onClose: () => void;
}

/** The Admin panel's status words and colours, for an app's three states. */
const STATUS: Record<AppUser["status"], { label: string; look: string }> = {
  active: { label: "Active", look: "active" },
  pending: { label: "Invitation sent", look: "invited" },
  inactive: { label: "Inactive", look: "disabled" },
};

export function AppUserDetailPanel({ user, onClose }: AppUserDetailPanelProps) {
  const [statusError, setStatusError] = useState<string | null>(null);
  const name = displayName(user);

  return (
    <DetailPanel
      label={name}
      onClose={onClose}
      header={
        <>
          <span className={panel.badge} aria-hidden="true">
            {initials(user)}
          </span>
          <div className={panel.heading}>
            <h2 className={panel.name}>{name}</h2>
            <p className={panel.description}>{user.email}</p>
          </div>
          <AppUserActions user={user} onRemoved={onClose} onStatusError={setStatusError} />
        </>
      }
    >
      {/* ONE TAB, Basic Info (the owner's choice); more arrive as the apps need them. */}
      <div className={panel.tabs} role="tablist" aria-label={`${name} details`}>
        <button
          type="button"
          role="tab"
          id="app-user-tab-info"
          aria-selected="true"
          aria-controls="app-user-panel-info"
          className={panel.tab}
        >
          Basic Info
        </button>
      </div>

      <div
        role="tabpanel"
        id="app-user-panel-info"
        aria-labelledby="app-user-tab-info"
        className={panel.panel}
      >
        <div className={panel.scroll}>
          {statusError && (
            <p className={styles.error} role="alert">
              {statusError}
            </p>
          )}
          <BasicInfo user={user} />
          {user.status === "pending" && <PendingInvitation user={user} />}
        </div>
      </div>
    </DetailPanel>
  );
}

/**
 * A pending person's Show link and Resend (the owner, 2026-12-16), from the app's
 * own doors: whoever may add its users may hand out their link, within their
 * reach -- the Admin panel's need `admin.user.create`, which a territory admin
 * never holds.
 */
function PendingInvitation({ user }: { user: AppUser }) {
  // Whoever holds the link joins as them: not for a role not below yours (2026-12-23).
  const may = useSettingsApp().can("user.create") && user.below_yours;
  const { mutateAsync: loadLink } = useAppInviteLink();
  const { mutate: resend, isPending, isSuccess } = useResendAppInvitation();

  return (
    <InvitationActions
      userId={user.id}
      email={user.email}
      canShow={may}
      canResend={may}
      onResend={(onDone) => resend(user.id, { onSuccess: onDone })}
      resendPending={isPending}
      resent={isSuccess}
      loadLink={loadLink}
      describeError={(error) => asProblem(error).detail}
    />
  );
}

function BasicInfo({ user }: { user: AppUser }) {
  const app = useSettingsApp();
  const [open, setOpen] = useState(true);
  const status = STATUS[user.status];

  return (
    <section className={styles.section}>
      <h3 className={styles.sectionHeading}>
        <button
          type="button"
          className={styles.sectionToggle}
          aria-expanded={open}
          aria-controls="app-user-basic-info"
          onClick={() => setOpen((shown) => !shown)}
        >
          <ChevronDownIcon size={16} aria-hidden="true" className={styles.chevron} />
          Basic Information
        </button>
      </h3>

      {open && (
        <dl id="app-user-basic-info" className={styles.facts}>
          <Fact icon={<CircleCheckIcon size={18} />} label="Status">
            <span className={styles.status} data-status={status.look}>
              {status.label}
            </span>
            {user.status === "inactive" && user.access_status === "active" && (
              // The app is on, but their whole account is off -- the Admin panel's
              // Deactivate, which this page's Activate cannot undo.
              <span className={styles.note}>Their account is deactivated in the Admin panel.</span>
            )}
          </Fact>

          <Fact icon={<ShieldIcon size={18} />} label={`Role in ${app.name}`}>
            <span className={styles.role}>{user.is_owner ? "Owner" : (user.role?.name ?? "—")}</span>
          </Fact>

          <Fact icon={<MapPinIcon size={18} />} label="Territory">
            {user.is_owner ? (
              <span>All</span>
            ) : user.territories.length > 0 ? (
              <span>{user.territories.join(", ")}</span>
            ) : (
              <>
                <span className={styles.unset}>—</span>
                {user.status === "pending" && (
                  <span className={styles.note}>Placed when they join.</span>
                )}
              </>
            )}
          </Fact>

          <Fact icon={<UserRoundIcon size={18} />} label="First name">
            <Value text={user.first_name} />
          </Fact>

          <Fact icon={<UserRoundIcon size={18} />} label="Last name">
            <Value text={user.last_name} />
          </Fact>

          <Fact icon={<MailIcon size={18} />} label="Email">
            <Value text={user.email} />
          </Fact>
        </dl>
      )}
    </section>
  );
}

interface FactProps {
  icon: ReactNode;
  label: string;
  children: ReactNode;
}

function Fact({ icon, label, children }: FactProps) {
  return (
    <div className={styles.fact}>
      <dt className={styles.factLabel}>
        <span className={styles.factIcon} aria-hidden="true">
          {icon}
        </span>
        {label}
      </dt>
      <dd className={styles.factValue}>{children}</dd>
    </div>
  );
}

function Value({ text }: { text: string | null | undefined }) {
  return text ? <span>{text}</span> : <span className={styles.unset}>—</span>;
}

export function initials(user: Pick<AppUser, "first_name" | "last_name" | "email">): string {
  const letters = [user.first_name, user.last_name]
    .map((part) => part.trim()[0])
    .filter((letter): letter is string => Boolean(letter));
  return (letters.length > 0 ? letters.join("") : user.email.slice(0, 2)).toUpperCase();
}
