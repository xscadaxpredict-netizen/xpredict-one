/**
 * APPS PER TERRITORY (T3): small helpers the territory screens share.
 *
 * The organisation's box lists every app it subscribes to, by name, so it is
 * where an app's name is looked up. A territory "lacks" an app when it is not
 * among the apps running there.
 */

import { namesOf, type Territory, type Tree } from "@xpredict/api-client";

/** An app's name, by code -- from the organisation's own list. */
export function appName(tree: Tree, code: string): string {
  if (code === "admin") return "the Admin panel";
  return tree.root?.territory.apps.find((app) => app.code === code)?.name ?? code.toUpperCase();
}

/** Which of `codes` do not run at `target`. */
export function lacking(target: Territory, codes: string[]): string[] {
  return codes.filter((code) => !target.apps.some((app) => app.code === code));
}

/**
 * Said beside a choice a picker greys (the owner, 2026-12-14: grey it and say
 * why, rather than let the save fail): "doesn't run CRM", or null when it runs
 * them all.
 */
export function lackingNote(tree: Tree, target: Territory, codes: string[]): string | null {
  const missing = lacking(target, codes);
  return missing.length === 0
    ? null
    : `doesn't run ${namesOf(missing.map((code) => appName(tree, code)))}`;
}
