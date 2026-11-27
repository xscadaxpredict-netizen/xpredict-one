import { Outlet } from "react-router-dom";
import styles from "../../shared/components/ModuleLayout.module.css";

/**
 * Sales's pages. NO TAB BAR (the owner, 2026-11-26): it listed Enquiries,
 * Confirmed Orders, Quotations, Techno-Commercial and Commissions -- the same
 * five pages the sidebar's Sales module already lists, so it was a second menu
 * for the same thing. The sidebar is the one way between Sales's pages.
 */
export function SalesLayout() {
  return (
    <div className={styles.moduleLayoutContainer}>
      <div className={styles.outletContainer}>
        <Outlet />
      </div>
    </div>
  );
}
