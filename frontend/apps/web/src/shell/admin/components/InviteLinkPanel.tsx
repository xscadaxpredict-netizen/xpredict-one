/**
 * The Admin panel's invitation link box: `@xpredict/ui`'s, fetching through
 * the Admin panel's own door (`/admin/users/<id>/invite-link/`) and wording a
 * refusal the way the rest of the Admin panel does. Moved to `packages/ui` on
 * 2026-12-16 so an app's own Users page (DMS) can show it through its door.
 */

import { asProblem } from "@xpredict/api-client";
import { InviteLinkPanel as SharedInviteLinkPanel } from "@xpredict/ui";

import { useInviteLink } from "../hooks/useUsers";

interface InviteLinkPanelProps {
  userId: string;
  email: string;
  version: number;
  isFresh: boolean;
}

export function describeProblem(error: unknown): string {
  return asProblem(error).detail;
}

export function InviteLinkPanel(props: InviteLinkPanelProps) {
  const { mutateAsync: loadLink } = useInviteLink();
  return <SharedInviteLinkPanel {...props} loadLink={loadLink} describeError={describeProblem} />;
}
