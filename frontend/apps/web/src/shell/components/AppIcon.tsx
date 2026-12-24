/**
 * One line drawing per app.
 *
 * Inline SVG rather than an icon library: four icons do not justify a
 * dependency, and every one of them draws in `currentColor`, so the app's own
 * colour and dark mode both come from CSS with no second set of assets.
 *
 * They replaced two-letter initials. "DM" and "CR" told a first-time user
 * nothing, and on the launcher — the one screen whose entire job is telling
 * four apps apart — a shape is read faster than a word.
 *
 * `aria-hidden` on all of them. Each sits next to the app's name in text, so
 * announcing the icon as well would read the app out twice.
 */

import type { AppKey } from "../api/auth";

interface AppIconProps {
  app: AppKey;
  size?: number;
}

export function AppIcon({ app, size = 26 }: AppIconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {glyph(app)}
    </svg>
  );
}

function glyph(app: AppKey) {
  switch (app) {
    // Dealer network hub: connected HQ and dealer nodes.
    case "dms":
      return (
        <>
          <circle cx="12" cy="6" r="2.5" />
          <circle cx="5.5" cy="18" r="2.5" />
          <circle cx="18.5" cy="18" r="2.5" />
          <path d="M10.4 8 7 15.8" />
          <path d="M13.6 8 17 15.8" />
          <path d="M8 18h8" />
        </>
      );

    // Two people: customer relationships.
    case "crm":
      return (
        <>
          <circle cx="9.2" cy="8.4" r="3.1" />
          <path d="M3.6 19.4a5.6 5.6 0 0 1 11.2 0" />
          <path d="M16.4 5.8a3.1 3.1 0 0 1 0 5.6" />
          <path d="M17.8 14.4a5.6 5.6 0 0 1 2.8 5" />
        </>
      );

    // A shopping bag: the storefront.
    case "ecommerce":
      return (
        <>
          <path d="M5.4 8h13.2l-1 11.2a1 1 0 0 1-1 .9H7.4a1 1 0 0 1-1-.9z" />
          <path d="M9.2 8V6.2a2.8 2.8 0 0 1 5.6 0V8" />
        </>
      );

    // A ledger / invoice sheet: accounts & billing.
    case "accounts":
      return (
        <>
          <path d="M6 3.5h12a1.5 1.5 0 0 1 1.5 1.5v15.5l-2.5-1.6-2.5 1.6-2.5-1.6-2.5 1.6-2.5-1.6L4.5 20.5V5A1.5 1.5 0 0 1 6 3.5Z" />
          <path d="M8.5 8.5h7" />
          <path d="M8.5 12h7" />
          <path d="M8.5 15.5h4.2" />
        </>
      );

    // A 3D package cube: stock, warehouses & fulfillment.
    case "inventory":
      return (
        <>
          <path d="M12 3.2 19.5 7.4v9.2L12 20.8l-7.5-4.2V7.4z" />
          <path d="M4.5 7.4 12 11.6l7.5-4.2" />
          <path d="M12 11.6v9.2" />
          <path d="M8.3 5.3 15.8 9.5" />
        </>
      );

    // A clipboard with order lines: vendors & purchasing.
    case "procurement":
      return (
        <>
          <rect x="5" y="4.8" width="14" height="15.7" rx="1.8" />
          <path d="M9 4.8V3.8a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v1" />
          <path d="M8.5 10.2h7" />
          <path d="M8.5 14h7" />
          <path d="M8.5 17.5h4" />
        </>
      );

    // A wrench: service management system.
    case "sms":
      return (
        <>
          <path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z" />
        </>
      );

    // Two people: HR.
    case "hr":
      return (
        <>
          <circle cx="9" cy="8" r="3.2" />
          <path d="M3.2 19.5a5.8 5.8 0 0 1 11.6 0" />
          <circle cx="17" cy="9.2" r="2.4" />
          <path d="M15.6 14.2a4.6 4.6 0 0 1 5.2 4.6" />
        </>
      );

    // An office building: the business's day-to-day administration.
    case "administration":
      return (
        <>
          <rect x="5" y="3.5" width="14" height="17" rx="1.5" />
          <path d="M9 7.5h1.5M13.5 7.5H15M9 11h1.5M13.5 11H15M9 14.5h1.5M13.5 14.5H15" />
          <path d="M10.5 20.5v-3h3v3" />
        </>
      );

    // A bar chart: management information.
    case "mis":
      return (
        <>
          <path d="M4 20h16" />
          <rect x="6" y="11" width="3" height="7" rx="0.6" />
          <rect x="10.5" y="6" width="3" height="12" rx="0.6" />
          <rect x="15" y="13.5" width="3" height="4.5" rx="0.6" />
        </>
      );

    // A flask: research & development.
    case "rnd":
      return (
        <>
          <path d="M9.5 3.5h5" />
          <path d="M10.5 3.5v5.2L5.2 18a1.6 1.6 0 0 0 1.4 2.4h10.8a1.6 1.6 0 0 0 1.4-2.4l-5.3-9.3V3.5" />
          <path d="M7.6 14.5h8.8" />
        </>
      );

    // A shield: administration is the thing that decides who gets in.
    case "admin":
      return (
        <>
          <path d="M12 3.2 19 6v5.4c0 4.2-2.8 7.4-7 9.4-4.2-2-7-5.2-7-9.4V6z" />
          <path d="m9.2 11.9 2 2 3.6-3.8" />
        </>
      );
  }
}
