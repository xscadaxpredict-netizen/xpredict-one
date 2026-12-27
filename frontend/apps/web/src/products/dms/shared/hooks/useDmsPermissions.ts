import { accessFor } from "../../../../shell/access";
import { useShellContext } from "../../../../shell/context";

export function useDmsPermissions() {
  const { membership } = useShellContext();
  const access = accessFor(membership, "dms");

  const isOwnerOrAdmin = membership.role === "owner" || membership.role === "admin";
  const isSystemAdmin = membership.apps.some((a) => a.permissions.includes("admin.user.create"));
  const isManager = access.can("dms.enquiry.close") && access.can("dms.order.confirm");
  const isManagerOrAdmin = isOwnerOrAdmin || isManager || isSystemAdmin;

  return {
    isOwnerOrAdmin,
    isSystemAdmin,
    isManager,
    isManagerOrAdmin,

    // General capabilities
    can: access.can,
    hasModule: access.hasModule,
    canViewTools: access.hasModule("tools"),

    // Sales: Enquiries
    canCreateEnquiry: isManagerOrAdmin || access.can("dms.enquiry.create"),
    canEditEnquiry: isManagerOrAdmin || access.can("dms.enquiry.update"),
    canDeleteEnquiry: isManagerOrAdmin,
    canAssignEnquiry: isManagerOrAdmin || access.can("dms.enquiry.assign"),
    canCloseEnquiry: isManagerOrAdmin || access.can("dms.enquiry.close"),

    // Sales: Quotations
    canCreateQuote: isManagerOrAdmin || access.can("dms.quotation.create"),
    canEditQuote: isManagerOrAdmin || access.can("dms.quotation.update"),
    canDeleteQuote: isManagerOrAdmin,

    // Tech Support: Call Requests
    canCreateCallRequest: isManagerOrAdmin || access.can("dms.ticket.create"),
    canEditCallRequest: isManagerOrAdmin || access.can("dms.ticket.update"),
    canResolveCallRequest: isManagerOrAdmin || access.can("dms.ticket.close"),
    canDeleteCallRequest: isManagerOrAdmin,

    // Tech Support / Settings: Uploads & Master Data
    //
    // THESE FOUR ASK THE BACKEND'S OWN QUESTION, not `isManagerOrAdmin`.
    // Manuals, videos and marketing material are organisation-wide rows
    // (`BaseModel`, no unit_id), so the API grants them at organisation level
    // only -- DMS Owner and DMS Admin since 2026-12-17. Keying these off `isManagerOrAdmin` showed a dealership
    // Manager an Upload button that answered 403, which is C55's lesson
    // pointing the other way: the UI must not be more generous than the API
    // either.
    canUploadManual: access.can("dms.manual.manage"),
    canDeleteManual: access.can("dms.manual.manage"),
    canUploadVideo: access.can("dms.video.manage"),
    canDeleteVideo: access.can("dms.video.manage"),
    canManageMarketing: access.can("dms.marketing_asset.manage"),
    // Bank accounts, which this change did not touch -- their endpoint still
    // authorises on membership, so the old rule stands here rather than being
    // tightened on a guess.
    canManageSettings: isManagerOrAdmin,

    // Tools
    canUseCalculator: access.hasModule("tools"),
    canAccessMarketingKit: access.hasModule("tools"),
    canAccessFeasibility: access.hasModule("tools"),
    // The constants every capacity calculation in the organisation is sized
    // from. Organisation-level, same as the library above.
    canConfigureCalculator: access.can("dms.calculator.manage"),

    // DMS's E-commerce module and its store-order flags went (session 43;
    // `dms.store_order.*` deleted 2026-12-17).
  };
}
