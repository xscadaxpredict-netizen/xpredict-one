/**
 * A territory's APPS tab (T3, the owner 2026-12-12/14): the apps that run
 * here, each territory on its own -- nothing passes down by itself.
 *
 *   + Assign app -- one of its parent's apps that is not on here yet (the owner,
 *                   2026-12-14: "Assign app", not "Switch on")
 *   each row's ⋮ -- Remove app, asked first (the owner, 2026-12-14: "Remove app",
 *                   not "Switch off")
 *
 * The organisation's own box runs every app it subscribes to, by rule: it is
 * listed, with nothing to switch. Switching is part of a territory's setup,
 * `admin.territory.update`; greyed without it.
 *
 * THE SERVER DECIDES (C19): removing an app is refused while a territory below
 * still runs the app, or people or records are here in it -- the dialog shows
 * the server's own words, with the names and counts.
 */

import { useState, type ReactNode } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import {
  asProblem,
  hasLocation,
  useSwitchOffApp,
  useSwitchOnApp,
  type TerritoryApp,
  type TreeNode,
} from "@xpredict/api-client";
import { RowMenu } from "@xpredict/ui";

import { useAccess } from "../../../access";
import { useShellContext } from "../../../context";
import { Button } from "../../../components/Button";
import { FormBanner } from "../../../components/FormBanner";
import confirm from "../../components/RemoveUserDialog.module.css";
import pickerStyles from "../../components/RolePicker.module.css";
import styles from "./TerritoryPeople.module.css";

interface TerritoryAppsTabProps {
  node: TreeNode;
}

export function TerritoryAppsTab({ node }: TerritoryAppsTabProps) {
  const { territory, parent } = node;
  const { membership } = useShellContext();
  // A territory admin's own territory is changed by somebody above (TB1).
  const isOwn = membership.territory_admin && membership.territory?.id === territory.id;
  const canChange = useAccess().can("admin.territory.update") && !isOwn;
  const [switchingOn, setSwitchingOn] = useState(false);

  if (territory.is_root) {
    return (
      <div className={styles.tab}>
        <p className={styles.caption}>
          The organisation runs every app it subscribes to. Each territory under it runs only the
          apps assigned to it.
        </p>
        <AppList apps={territory.apps} label={`Apps at ${territory.name}`} />
      </div>
    );
  }

  // Only the parent's apps, and only those not on here yet.
  const offered = (parent?.territory.apps ?? []).filter(
    (app) => !territory.apps.some((running) => running.code === app.code),
  );
  const parentName = parent?.territory.name ?? "its parent";
  const whyNotOn = isOwn
    ? "Your own territory is changed by somebody above you"
    : !hasLocation(territory)
    ? `${territory.name} has no location yet. Assign it to one in Geography first`
    : !canChange
    ? "Your role lets you see the apps, not change them"
    : offered.length === 0
      ? `Every app ${parentName} runs already runs here`
      : undefined;

  return (
    <div className={styles.tab}>
      <div className={styles.toolbar}>
        <p className={styles.caption}>
          Assigned here, one by one: {territory.name} runs only apps {parentName} runs.
        </p>
        <button
          type="button"
          className={styles.assign}
          aria-disabled={whyNotOn ? "true" : undefined}
          title={whyNotOn}
          onClick={() => !whyNotOn && setSwitchingOn(true)}
        >
          + Assign app
        </button>
      </div>

      {territory.apps.length === 0 ? (
        <p className={styles.empty}>
          No app runs at {territory.name} yet: nobody can be placed here and no record filed here
          until an app is assigned.
        </p>
      ) : (
        <AppList
          apps={territory.apps}
          label={`Apps at ${territory.name}`}
          menu={(app) => <SwitchOffMenu node={node} app={app} canChange={canChange} />}
        />
      )}

      {switchingOn && (
        <SwitchOnDialog
          node={node}
          offered={offered}
          open
          onOpenChange={(open) => !open && setSwitchingOn(false)}
        />
      )}
    </div>
  );
}

function AppList({
  apps,
  label,
  menu,
}: {
  apps: TerritoryApp[];
  label: string;
  menu?: (app: TerritoryApp) => ReactNode;
}) {
  if (apps.length === 0) {
    return <p className={styles.empty}>The organisation subscribes to no app yet.</p>;
  }
  return (
    <ul className={styles.list} aria-label={label}>
      {apps.map((app) => (
        <li key={app.code} className={styles.row}>
          <span className={styles.badge} aria-hidden="true">
            {app.name.slice(0, 2).toUpperCase()}
          </span>
          <span className={styles.text}>
            <span className={styles.name}>{app.name}</span>
          </span>
          {menu?.(app)}
        </li>
      ))}
    </ul>
  );
}

function SwitchOffMenu({
  node,
  app,
  canChange,
}: {
  node: TreeNode;
  app: TerritoryApp;
  canChange: boolean;
}) {
  const [asking, setAsking] = useState(false);

  return (
    <>
      <RowMenu
        label={`More actions for ${app.name}`}
        items={[
          {
            label: "Remove app",
            danger: true,
            disabled: !canChange,
            onSelect: () => setAsking(true),
          },
        ]}
        note={canChange ? undefined : "Your role lets you see the apps, not change them."}
      />
      {asking && (
        <SwitchOffDialog
          node={node}
          app={app}
          open
          onOpenChange={(open) => !open && setAsking(false)}
        />
      )}
    </>
  );
}

interface SwitchDialogProps {
  node: TreeNode;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

function SwitchOffDialog({ node, app, open, onOpenChange }: SwitchDialogProps & { app: TerritoryApp }) {
  const { territory } = node;
  const [error, setError] = useState<string | null>(null);
  const { mutateAsync: switchOff, isPending } = useSwitchOffApp();

  async function onConfirm() {
    setError(null);
    try {
      await switchOff({ territoryId: territory.id, app: app.code });
      onOpenChange(false);
    } catch (failure) {
      setError(asProblem(failure).detail);
    }
  }

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className={confirm.overlay} />
        <Dialog.Content className={confirm.dialog}>
          <Dialog.Title className={confirm.title}>
            Remove {app.name} from {territory.name}?
          </Dialog.Title>
          <Dialog.Description className={confirm.description}>
            {app.name} stops running at {territory.name}. Nobody can be placed here in it and no{" "}
            {app.name} record filed here. It is refused while a territory under {territory.name}{" "}
            still runs it, or people or records are here in it — move them first. You can assign
            it again at any time.
          </Dialog.Description>

          {error && <FormBanner>{error}</FormBanner>}

          <div className={confirm.actions}>
            <Dialog.Close asChild>
              <Button type="button" variant="secondary">
                Keep it
              </Button>
            </Dialog.Close>
            <button
              type="button"
              className={confirm.confirm}
              disabled={isPending}
              onClick={() => void onConfirm()}
            >
              {isPending ? "Removing…" : "Remove"}
            </button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function SwitchOnDialog({
  node,
  offered,
  open,
  onOpenChange,
}: SwitchDialogProps & { offered: TerritoryApp[] }) {
  const { territory } = node;
  const [app, setApp] = useState(offered[0]?.code ?? "");
  const [error, setError] = useState<string | null>(null);
  const { mutateAsync: switchOn, isPending } = useSwitchOnApp();

  async function onConfirm() {
    setError(null);
    try {
      await switchOn({ territoryId: territory.id, app });
      onOpenChange(false);
    } catch (failure) {
      setError(asProblem(failure).detail);
    }
  }

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className={confirm.overlay} />
        <Dialog.Content className={confirm.dialog}>
          <Dialog.Title className={confirm.title}>Assign an app to {territory.name}</Dialog.Title>
          <Dialog.Description className={confirm.description}>
            People can then be placed here in it, and its records filed here. It does not reach
            the territories under {territory.name}: assign it to each.
          </Dialog.Description>

          <div className={pickerStyles.field}>
            <label className={pickerStyles.label} htmlFor="switch-on-app">
              App
            </label>
            <select
              id="switch-on-app"
              className={pickerStyles.select}
              value={app}
              onChange={(event) => setApp(event.target.value)}
            >
              {offered.map((option) => (
                <option key={option.code} value={option.code}>
                  {option.name}
                </option>
              ))}
            </select>
            <p className={pickerStyles.hint}>
              Only apps {node.parent?.territory.name ?? "its parent"} runs.
            </p>
          </div>

          {error && <FormBanner>{error}</FormBanner>}

          <div className={confirm.actions}>
            <Dialog.Close asChild>
              <Button type="button" variant="secondary">
                Cancel
              </Button>
            </Dialog.Close>
            <Button
              type="button"
              isLoading={isPending}
              disabled={!app || isPending}
              onClick={() => void onConfirm()}
            >
              {isPending ? "Assigning…" : "Assign"}
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
