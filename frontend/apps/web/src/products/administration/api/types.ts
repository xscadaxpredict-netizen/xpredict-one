/** Administration's API shapes (2026-12-21). */

/** GET `/administration/dashboard/` -- empty for now: it proves the app is wired. */
export interface AdministrationDashboard {
  app: "administration";
  organisation_name: string;
}
