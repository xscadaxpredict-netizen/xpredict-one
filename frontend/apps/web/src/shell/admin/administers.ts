/**
 * The words for what somebody administers. No React in this file.
 *
 * THESE TWO STRINGS USED TO COME FROM THE SERVER, as if they were role names
 * sitting in `apps` beside "Sales representative". They are not names of
 * anything: there is no Role row for Administration and the schema refuses to
 * create one (C40, C44), so "Organisation admin" describes a state the server
 * DERIVES rather than a record it holds.
 *
 * C53 moved the wording here. The server sends which kind — "organisation" or
 * "dealer" — and the browser picks the words, which is the same split
 * `selectors._summary()` already makes on the backend: Django sends a dealer
 * count, the frontend writes the sentence around it. The practical difference
 * is that fixing a typo in either of these is a frontend change.
 *
 * WHY IT IS A MODULE AND NOT A CONSTANT IN ONE COMPONENT: both the list and
 * the detail panel show it, and two copies of a label drift the moment one of
 * them is edited.
 */

import type { WhyNot } from "@xpredict/api-client";

import type { OrgUser } from "./api/users";

/**
 * What to show next to somebody's apps, or null if they administer nothing.
 *
 * `null` is a real and common answer — a salesperson administers nothing —
 * and callers must render nothing rather than an empty badge.
 */
export function administersLabel(administers: OrgUser["administers"]): string | null {
  // The Admin panel role's own name, as the Admins and Roles tabs show it.
  if (administers === "organisation") return "Organization Admin";
  if (administers === "dealer") return "Dealer admin";
  // An Admin panel role below the organisation (TB1): their territory and what
  // is ticked for them. Named by the role they hold where that is known.
  if (administers === "territory") return "Territory admin";
  return null;
}

/**
 * Their role in the Admin panel, as the Admins and Roles tabs name it, or null
 * if they administer nothing.
 *
 * THE ROLE THEY HOLD, BY NAME (C89): Organization Owner, Organization Admin,
 * or the organisation's own role ("Application Admin") -- never "Organization
 * Admin" for anybody who merely holds SOME Admin panel role. A dealer admin
 * holds none; they are named from `administers`.
 */
export function adminRoleLabel(user: Pick<OrgUser, "admin_role" | "administers">): string | null {
  if (user.admin_role) return user.admin_role.name;
  return administersLabel(user.administers);
}

const WHY_NOT: Record<WhyNot, string> = {
  self: "You cannot change your own access. Ask somebody above you.",
  peer: "Only somebody above you can change another admin at your territory.",
  not_below: "Their role is not below your role.",
  more_than_you: "Their role is more than you hold.",
};

/**
 * Why the viewer may not act on this person, in the words the Admins tab uses,
 * or null if they may (the owner, 2026-12-23) -- for the Users page's ⋮, their
 * Applications tab and a territory's People, so all say the same.
 */
export function whyNotActOn(user: { why_not: WhyNot | null }): string | null {
  return user.why_not && WHY_NOT[user.why_not];
}
