/**
 * What ONE app needs to be given: its role, and its position (every app but
 * the Admin panel). The second page of a territory's Assign users (the owner,
 * 2026-12-22: placing somebody gives them apps); it was Assign applications'
 * until that dialog went.
 *
 * THE ONE PLACE AN APP'S ASSIGNMENT FIELDS LIVE (`AppDetailsFields`): an app
 * that later needs more (a department, an approver) renders it there alone.
 */

import { useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";

import { Button } from "../../components/Button";
import { FormBanner } from "../../components/FormBanner";
import type { Role } from "../api/roles";
import { PositionPicker, takesPosition } from "./PositionPicker";
import { RolePicker } from "./RolePicker";
import dialog from "./InviteUserDialog.module.css";
import styles from "./AssignAppsDialog.module.css";

/** What one app needs to be given: its role, and its position. */
export interface AppDetails {
  role: string;
  position: string;
}

/** The app being given, as the dialog names and badges it. */
export interface DetailsApp {
  key: string;
  name: string;
  initials: string;
}

interface AppDetailsStepProps {
  app: DetailsApp;
  /** The dialog's title and the line under it ("to North"). */
  title: string;
  subtitle: string;
  options: Role[];
  /** Which roles are offered, and why (R2). */
  roleNote: string;
  initial: AppDetails | undefined;
  onBack: () => void;
  onDone: (details: AppDetails) => void;
}

export function AppDetailsStep({
  app,
  title,
  subtitle,
  options,
  roleNote,
  initial,
  onBack,
  onDone,
}: AppDetailsStepProps) {
  // One role preselects itself (`RolePicker`'s rule); several start unchosen.
  const [details, setDetails] = useState<AppDetails>(
    initial ?? {
      role: options.length === 1 ? (options[0]?.code ?? "") : "",
      position: "",
    },
  );
  const [problem, setProblem] = useState<string | null>(null);

  return (
    <>
      <div className={styles.header}>
        {/* "Back", not "Back to applications": that is the footer's button,
            and two controls with one name are ambiguous to a screen reader. */}
        <button type="button" className={styles.iconButton} aria-label="Back" onClick={onBack}>
          <BackIcon />
        </button>
        <div className={styles.heading}>
          <Dialog.Title className={dialog.title}>{title}</Dialog.Title>
          <p className={dialog.description}>{subtitle}</p>
        </div>
      </div>

      <div className={dialog.body}>
        <div className={styles.appHeader}>
          <span className={styles.bigBadge} aria-hidden="true">
            {app.initials}
          </span>
          <span className={styles.rowText}>
            <span className={styles.appName}>{app.name}</span>
            <span className={styles.rowSub}>Information needed to assign this app.</span>
          </span>
        </div>

        {problem && <FormBanner>{problem}</FormBanner>}

        <AppDetailsFields app={app} options={options} details={details} onChange={setDetails} />

        <p className={styles.notice}>{roleNote}</p>
      </div>

      <div className={dialog.actions}>
        <Button type="button" variant="secondary" onClick={onBack}>
          Back to applications
        </Button>
        <Button
          type="button"
          onClick={() => {
            if (!details.role) {
              setProblem(`Choose a role for ${app.name}.`);
              return;
            }
            if (takesPosition(app.key) && !details.position) {
              setProblem(`Choose a position for ${app.name}.`);
              return;
            }
            onDone(details);
          }}
        >
          Done
        </Button>
      </div>
    </>
  );
}

interface AppDetailsFieldsProps {
  app: DetailsApp;
  options: Role[];
  details: AppDetails;
  onChange: (details: AppDetails) => void;
}

function AppDetailsFields({ app, options, details, onChange }: AppDetailsFieldsProps) {
  return (
    <div className={styles.roleRow}>
      <RolePicker
        appName={app.name}
        appKey={app.key}
        options={options}
        value={details.role}
        onChange={(role) => onChange({ ...details, role })}
      />
      <button type="button" className={styles.later} aria-disabled="true" title="Coming later">
        Create a new role
      </button>
      <PositionPicker
        appName={app.name}
        appKey={app.key}
        value={details.position}
        onChange={(position) => onChange({ ...details, position })}
      />
    </div>
  );
}

function BackIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <path
        d="M10 3.5L5.5 8 10 12.5"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
