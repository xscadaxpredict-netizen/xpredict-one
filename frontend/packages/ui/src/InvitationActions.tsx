/**
 * A pending person's invitation: Show link and Resend (C56), shared by the
 * Admin panel's person panel and an app's own Users page (DMS, 2026-12-16).
 *
 * SHOW AND RESEND ARE DIFFERENT VERBS. Show reveals the SAME link as often as
 * you like -- the common case, because there is no email and the link is sent
 * by hand. Resend mints a new token and kills the old one, for "that went to
 * the wrong person" or "they lost it and it may be out there".
 *
 * WHICH DOORS is the caller's: the Admin panel passes its own endpoints, DMS
 * its own (a territory admin never holds the Admin panel's
 * `admin.user.create`). The link is fetched only when asked for: it carries
 * the token that joins the organisation as this person.
 */

import { useState } from "react";

import { InviteLinkPanel } from "./InviteLinkPanel";
import styles from "./InvitationActions.module.css";

interface InvitationActionsProps {
  userId: string;
  email: string;
  canShow: boolean;
  canResend: boolean;
  /** Mint a new link; call `onDone` once it exists, so it is shown. */
  onResend: (onDone: () => void) => void;
  resendPending: boolean;
  /** True once Resend has run: the link panel says "New link ready". */
  resent: boolean;
  /** Where the link comes from: the caller's own door. */
  loadLink: (userId: string) => Promise<{ link: string }>;
  /** The words for a refusal; by default the error's own message. */
  describeError?: (error: unknown) => string;
}

export function InvitationActions({
  userId,
  email,
  canShow,
  canResend,
  onResend,
  resendPending,
  resent,
  loadLink,
  describeError,
}: InvitationActionsProps) {
  const [showLink, setShowLink] = useState(false);
  // Bumped by Resend so the link panel refetches, and says "New link ready".
  const [linkVersion, setLinkVersion] = useState(0);

  return (
    <section className={styles.invitation} aria-label="Invitation">
      <p className={styles.note}>They have not joined yet. Send them their link to join.</p>

      <div className={styles.invitationActions}>
        <button
          type="button"
          className={styles.secondaryAction}
          aria-disabled={canShow ? undefined : "true"}
          title={canShow ? undefined : "You cannot hand out invitation links"}
          onClick={() => {
            if (canShow) setShowLink((shown) => !shown);
          }}
          aria-expanded={showLink}
        >
          {showLink ? "Hide link" : "Show link"}
        </button>

        <button
          type="button"
          className={styles.secondaryAction}
          disabled={resendPending}
          aria-disabled={canResend ? undefined : "true"}
          title={canResend ? undefined : "You cannot resend invitations"}
          onClick={() => {
            if (!canResend) return;
            /*
             * Reveal the new link rather than hiding the old one: the token has
             * changed, so showing the replacement IS the acknowledgement, and
             * `linkVersion` makes the panel refetch instead of displaying a
             * link that stopped working the instant this was pressed.
             */
            onResend(() => {
              setLinkVersion((version) => version + 1);
              setShowLink(true);
            });
          }}
        >
          {resendPending ? "Working…" : "Resend"}
        </button>
      </div>

      {showLink && (
        <InviteLinkPanel
          userId={userId}
          email={email}
          version={linkVersion}
          isFresh={resent}
          loadLink={loadLink}
          describeError={describeError}
        />
      )}
    </section>
  );
}
