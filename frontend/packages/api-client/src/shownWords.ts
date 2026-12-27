/**
 * WHAT THE SCREENS CALL THINGS WHEN THE SERVER CALLS THEM SOMETHING ELSE (the
 * owner, 2026-12-26).
 *
 * A TERRITORY IS A "BUSINESS" ON EVERY SCREEN, and the page that manages them
 * is "Business Management". Only the words a person reads: addresses, the API,
 * permissions, saved records and this code go on saying territory.
 *
 * So a screen writes "business" itself, and what the SERVER wrote is reworded
 * here: every refusal, in `ApiError`, so no screen has to remember; and the
 * role builder's sections and actions, in `useRoleBuilder`.
 */
export const TERRITORIES_PAGE = "Business Management";

const WORDS: Record<string, string> = {
  territory: "business",
  territories: "businesses",
  Territory: "Business",
  Territories: "Businesses",
};

/**
 * NAMES PEOPLE TYPED STAY AS THEY TYPED THEM: anything in “quotation marks”,
 * and "Territory" before another capital letter, as in a role somebody called
 * "Territory Admin". The page's own name is the one exception. Only whole words:
 * `territory_code` is a code, not a word.
 */
const SERVERS_WORD =
  /“[^”]*”|\bTerritory Management\b|\bTerritor(?:y|ies)(?= [A-Z])|\b[Tt]erritor(?:y|ies)\b/g;

export function asShown(text: string): string {
  return text.replace(SERVERS_WORD, (found: string, at: number) => {
    if (found === "Territory Management") return TERRITORIES_PAGE;
    if (found.startsWith("“") || /^ [A-Z]/.test(text.slice(at + found.length))) return found;
    return WORDS[found] ?? found;
  });
}
