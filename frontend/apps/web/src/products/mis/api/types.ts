/** MIS's API shapes (2026-12-21). */

/** GET `/mis/dashboard/` -- empty for now: it proves the app is wired. */
export interface MisDashboard {
  app: "mis";
  organisation_name: string;
}
