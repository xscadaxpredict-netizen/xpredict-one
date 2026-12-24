/**
 * NO TERRITORY, NO RECORDS (the owner, 2026-11-24): somebody who holds an app but
 * has not been assigned a territory can open it, and every list is empty -- the
 * server answers an empty set, never everything. This says why, on every page
 * of the app, instead of leaving them to think it is broken. DMS, and SMS since
 * it follows the person's own SMS place (2026-12-24).
 *
 * Never the owner: everywhere by rule, placed nowhere.
 */

import { useShellContext } from "../../shell/context";
import styles from "./UnplacedNotice.module.css";

export function UnplacedNotice({ app, name }: { app: "dms" | "sms"; name: string }) {
  const { membership } = useShellContext();
  const held = membership.apps.find((option) => option.key === app);

  if (membership.role === "owner" || !held?.accessible || held.places.length > 0) {
    return null;
  }

  return (
    <p className={styles.notice} role="status">
      <strong>You have not been placed in a territory yet</strong>, so there are no {name} records
      to show. Ask your administrator to assign you to one.
    </p>
  );
}
