/**
 * R2 (the owner, 2026-12-18): who may hold which DMS role -- the server's
 * `role_fits_territory()`, mirrored for the pickers -- and `rolesFor()`
 * narrowing a territory app's roles to where the person works.
 */

import { describe, expect, it } from "vitest";
import { roleFitsTerritory } from "@xpredict/api-client";

import { rolesFor, type Role } from "../admin/api/roles";

const BUILT_IN = { territory_id: null, shared: false };
const ORG_SHARED = { territory_id: "root", shared: true };
const ORG_OWN = { territory_id: "root", shared: false };
const NORTH = { territory_id: "north", shared: false };

describe("roleFitsTerritory", () => {
  it("lets anybody hold a built-in or a shared role, placed nowhere included", () => {
    for (const where of [null, "root", "north", "south"]) {
      expect(roleFitsTerritory(BUILT_IN, where)).toBe(true);
      expect(roleFitsTerritory(ORG_SHARED, where)).toBe(true);
    }
  });

  it("keeps the organisation's unshared role at the organisation", () => {
    expect(roleFitsTerritory(ORG_OWN, "root")).toBe(true);
    expect(roleFitsTerritory(ORG_OWN, "north")).toBe(false);
    expect(roleFitsTerritory(ORG_OWN, null)).toBe(false);
  });

  it("keeps a territory's role at that territory", () => {
    expect(roleFitsTerritory(NORTH, "north")).toBe(true);
    expect(roleFitsTerritory(NORTH, "south")).toBe(false);
    expect(roleFitsTerritory(NORTH, "root")).toBe(false);
    expect(roleFitsTerritory(NORTH, null)).toBe(false);
  });
});

function role(code: string, scope: { territory_id: string | null; shared: boolean }, app = "dms"): Role {
  return { code, name: code, app, level: "org", summary: "", administers: false, ...scope };
}

describe("rolesFor", () => {
  const roles = [
    role("built", BUILT_IN),
    role("shared", ORG_SHARED),
    role("own", ORG_OWN),
    role("north", NORTH),
    role("crm.member", BUILT_IN, "crm"),
  ];
  const codes = (list: Role[]) => list.map((r) => r.code);

  it("narrows a territory app's roles to where the person works", () => {
    expect(codes(rolesFor(roles, "dms", false, "north"))).toEqual(["built", "shared", "north"]);
    expect(codes(rolesFor(roles, "dms", false, "root"))).toEqual(["built", "shared", "own"]);
    expect(codes(rolesFor(roles, "dms", false, null))).toEqual(["built", "shared"]);
  });

  it("narrows every app the same way, the Admin panel apart (the owner, 2026-12-18)", () => {
    const crm = [role("crm.member", BUILT_IN, "crm"), role("crm.north", NORTH, "crm")];
    expect(codes(rolesFor(crm, "crm", false, null))).toEqual(["crm.member"]);
    expect(codes(rolesFor(crm, "crm", false, "north"))).toEqual(["crm.member", "crm.north"]);
  });

  it("narrows nothing when no place is given", () => {
    expect(codes(rolesFor(roles, "dms", false))).toEqual(["built", "shared", "own", "north"]);
  });
});
