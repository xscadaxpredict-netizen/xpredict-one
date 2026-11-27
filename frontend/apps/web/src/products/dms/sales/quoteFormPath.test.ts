import { describe, expect, it } from "vitest";

import { quoteFormPath, readQuoteTypes, safeBack } from "./quoteFormPath";

describe("the quote form page's address", () => {
  it("names a new quote's enquiry, site, types and where to go back to", () => {
    const path = quoteFormPath({
      orgSlug: "acme",
      enquiryId: "e1",
      siteId: "s1",
      types: ["AMC"],
      back: "/acme/dms/site-services/amc",
    });
    const url = new URL(path, "http://x");
    expect(url.pathname).toBe("/acme/dms/sales/quotations/new");
    expect(url.searchParams.get("enquiry")).toBe("e1");
    expect(url.searchParams.get("site")).toBe("s1");
    expect(url.searchParams.get("types")).toBe("AMC");
    expect(url.searchParams.get("back")).toBe("/acme/dms/site-services/amc");
  });

  it("edits a quote at its own address", () => {
    const path = quoteFormPath({ orgSlug: "acme", quoteId: "q1", back: "/acme/dms/sales/quotations" });
    expect(new URL(path, "http://x").pathname).toBe("/acme/dms/sales/quotations/q1/edit");
  });

  it("keeps only real quote types", () => {
    expect(readQuoteTypes("STANDARD,BOGUS")).toEqual(["STANDARD"]);
    // The old names are not quote types any more (2026-11-27).
    expect(readQuoteTypes("NORMAL,SPARES")).toBeUndefined();
    expect(readQuoteTypes(null)).toBeUndefined();
  });

  it("goes back only inside this organisation's DMS, never where a crafted link says", () => {
    expect(safeBack("/acme/dms/sales/enquiries/e1", "acme")).toBe("/acme/dms/sales/enquiries/e1");
    expect(safeBack("https://evil.example", "acme")).toBe("/acme/dms/sales/quotations");
    expect(safeBack("//evil.example/acme/dms/", "acme")).toBe("/acme/dms/sales/quotations");
    expect(safeBack("/other-org/dms/sales/quotations", "acme")).toBe("/acme/dms/sales/quotations");
    expect(safeBack(null, "acme")).toBe("/acme/dms/sales/quotations");
  });
});
