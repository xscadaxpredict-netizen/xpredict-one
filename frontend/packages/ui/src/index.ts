/**
 * Shared component library (C8: Radix primitives + CSS Modules).
 *
 * Everything used by more than one product lives here. Products import from
 * this package and never from each other.
 *
 * THE RULE OF TWO governs what arrives: a component that one module needs is
 * built inside that module. It moves here when a SECOND module needs it, and
 * not before — promoting early gives you a component designed from one use
 * case, which then grows a prop for every later caller and becomes
 * unmaintainable. Two real callers is the smallest number that shows you the
 * shape it actually has to have.
 */

export { TableSkeleton, EmptyState, ErrorState } from "./states";
export { DetailPanel } from "./DetailPanel";
// Three callers on arrival — Users, Dealers and Roles all explain themselves
// the same way — so it starts here rather than in one screen (the rule of two).
export { InfoHint } from "./InfoHint";
export type { InfoHintProps } from "./InfoHint";
export { ConfirmDialog } from "./ConfirmDialog";
export type { ConfirmDialogProps } from "./ConfirmDialog";

// A pending person's invitation link and its Show / Resend (C56): the Admin
// panel's and an app's own Users page's (DMS), each through its own door.
export { InviteLinkPanel } from "./InviteLinkPanel";
export { InvitationActions } from "./InvitationActions";

// THE LIST-PAGE FORMAT (C78): every list page and side panel looks the same.
// Born in the Admin panel; moved here when DMS settings became its second
// user (2026-11-25), so a product can use it without crossing the shell's
// boundary (Q81). The two style sheets are exported as objects: a page
// composes its own markup from their classes.
export { ListFilter } from "./ListFilter";
export { RowMenu } from "./RowMenu";
export type { RowMenuItem } from "./RowMenu";
export { default as listPageStyles } from "./ListPage.module.css";
export { default as recordPanelStyles } from "./RecordPanel.module.css";
// The two form formats (the owner, 2026-11-26): a small form is a white
// dialog, a big one its own page with white cards.
export { default as formDialogStyles } from "./FormDialog.module.css";
export { default as formPageStyles } from "./FormPage.module.css";
// THE ROLE BUILDER'S GRID AND A ROLE'S PERMISSIONS (C72 piece 5): born in the
// Admin panel's New Role and role panel; moved here when DMS settings -> Roles
// became their second user (2026-11-28).
export { RolePermissionGrid, rolePermissionCount } from "./RolePermissionGrid";
export type { RoleGridAction, RoleGridModule, RoleGridRow } from "./RolePermissionGrid";
export { RolePermissionsList } from "./RolePermissionsList";
// "CAN SEE RECORDS OF" (T4b): the territories somebody sees beside their
// places. Two callers on arrival -- the Admin panel's People tab and DMS
// settings -> Users -> Edit.
export { TerritoryTickList } from "./TerritoryTickList";
export type { TerritoryTickListProps, TerritoryTickRow } from "./TerritoryTickList";

