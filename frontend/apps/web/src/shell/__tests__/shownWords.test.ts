/**
 * A TERRITORY IS A "BUSINESS" ON EVERY SCREEN (the owner, 2026-12-26), while
 * the server, the API, addresses and this code go on saying territory.
 *
 * Two nets: the source is read for a text a person would see that says
 * territory, and what the SERVER says is reworded where it arrives
 * (`packages/api-client/src/shownWords.ts`).
 */

import ts from "typescript";
import { describe, expect, it } from "vitest";
import { ApiError, TERRITORIES_PAGE, asProblem, asShown, type Problem } from "@xpredict/api-client";

import { apiErrorMessage } from "../../shared/api/errorMessage";

const SOURCES = import.meta.glob<string>(
  [
    "../../**/*.{ts,tsx}",
    "../../../../../packages/{ui,api-client}/src/**/*.{ts,tsx}",
    "!../../**/*.test.{ts,tsx}",
    "!../../**/__tests__/**",
    // Names the server's own word, to change it.
    "!**/shownWords.ts",
  ],
  { query: "?raw", import: "default", eager: true },
);

/**
 * Every text in a file that says territory and is not code. CODE is one word
 * with no space in it: an address, an id, a cache key, a permission.
 */
function shownTerritories(path: string, text: string): string[] {
  if (!/territor/i.test(text)) return [];
  const kind = path.endsWith("x") ? ts.ScriptKind.TSX : ts.ScriptKind.TS;
  const file = ts.createSourceFile(path, text, ts.ScriptTarget.Latest, true, kind);
  const found: string[] = [];
  const read = (node: ts.Node) => {
    const jsx = ts.isJsxText(node);
    if (jsx || ts.isStringLiteralLike(node) || ts.isTemplateHead(node) || ts.isTemplateMiddle(node) || ts.isTemplateTail(node)) {
      const words = node.text.trim();
      const isCode = !jsx && !/\s/.test(words) && !/^Territor(y|ies)$/.test(words);
      if (/territor/i.test(words) && !isCode && !ts.isImportDeclaration(node.parent)) {
        const line = file.getLineAndCharacterOfPosition(node.getStart()).line + 1;
        found.push(`${path}:${String(line)} ${words.replace(/\s+/g, " ")}`);
      }
    }
    ts.forEachChild(node, read);
  };
  read(file);
  return found;
}

describe("the screens' own texts", () => {
  it("are all here", () => {
    expect(Object.keys(SOURCES).length).toBeGreaterThan(400);
    expect(Object.keys(SOURCES).some((path) => path.includes("/packages/ui/"))).toBe(true);
  });

  it("never say territory: a person reads business", () => {
    expect(Object.entries(SOURCES).flatMap(([path, text]) => shownTerritories(path, text))).toEqual(
      [],
    );
  });

  it("would be caught, while code words are left alone", () => {
    const screen = `
      const key = "territory"; const to = "/admin/territories"; const label = "Territory";
      const note = <p title="Your territory">In {n} territories</p>;
    `;
    expect(shownTerritories("x.tsx", screen)).toEqual([
      "x.tsx:2 Territory",
      "x.tsx:3 Your territory",
      "x.tsx:3 territories",
    ]);
  });
});

const refused = (over: Partial<Problem>) =>
  new ApiError({ status: 409, title: "Conflict", code: "x", detail: "", ...over } as Problem);

describe("what the server says", () => {
  it.each([
    ["That territory is already closed.", "That business is already closed."],
    ["Territory not found.", "Business not found."],
    [
      "Move or delete the territories under it first (Edit -> Parent territory).",
      "Move or delete the businesses under it first (Edit -> Parent business).",
    ],
    [
      "Give it one in DMS settings → Territory Management, then try again.",
      "Give it one in DMS settings → Business Management, then try again.",
    ],
    ["Territories still run this app.", "Businesses still run this app."],
  ])("%s", (said, shown) => {
    const problem = asProblem(refused({ detail: said, errors: [{ field: "f", code: "c", detail: said }] }));
    expect(problem.detail).toBe(shown);
    expect(problem.errors?.[0]?.detail).toBe(shown);
    expect(refused({ detail: said }).message).toBe(shown);
  });

  it("keeps the names people typed", () => {
    for (const said of [
      "“North territory” has no code yet.",
      "Territory Admin cannot be given to them.",
      "That name is taken by “Territory Management”.",
    ]) {
      expect(asShown(said)).toBe(said);
    }
  });

  it("keeps the codes a screen switches on", () => {
    const problem = refused({
      code: "territory_code_taken",
      errors: [{ field: "territory_id", code: "territory_closed", detail: "x" }],
    }).problem;
    expect(problem.code).toBe("territory_code_taken");
    expect(problem.errors?.[0]).toMatchObject({ field: "territory_id", code: "territory_closed" });
    expect(asShown("territory_code")).toBe("territory_code");
  });

  it("names a refused field in the screens' word too", () => {
    const errors = [{ field: "territory", code: "required", detail: "Choose a territory." }];
    expect(apiErrorMessage(refused({ errors }), "")).toBe("Business: Choose a business.");
  });

  it("calls the page Business Management", () => {
    expect(TERRITORIES_PAGE).toBe("Business Management");
  });
});
