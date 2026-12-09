/**
 * THE SERVICE REPORT PDF ON SCREEN (the owner, 2026-12-09): ⋮ View PDF shows
 * its pages, ⋮ Download PDF saves it. Both start from the SAME bytes the
 * server builds on each request (never saved there), fetched with the
 * person's sign-in -- so what is previewed is exactly what is downloaded.
 *
 * Pages are drawn with pdf.js (already in the project for printing
 * attachments), because a browser's own PDF viewer does not show inside a
 * page on phones.
 */

/** Save bytes as a file the browser downloads, under `name`. */
export function saveBlob(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  // After the click has been handled: revoking at once can cancel the download.
  window.setTimeout(() => URL.revokeObjectURL(url), 0);
}

/** Each page of a PDF as a picture, in order. */
export async function renderPdfPages(blob: Blob, scale = 1.6): Promise<string[]> {
  const [pdfjs, worker] = await Promise.all([
    import("pdfjs-dist"),
    import("pdfjs-dist/build/pdf.worker.min.mjs?url"),
  ]);
  pdfjs.GlobalWorkerOptions.workerSrc = worker.default;
  const task = pdfjs.getDocument({ data: new Uint8Array(await blob.arrayBuffer()) });
  const doc = await task.promise;
  const pages: string[] = [];
  try {
    for (let n = 1; n <= doc.numPages; n++) {
      const page = await doc.getPage(n);
      const viewport = page.getViewport({ scale });
      const canvas = document.createElement("canvas");
      canvas.width = Math.ceil(viewport.width);
      canvas.height = Math.ceil(viewport.height);
      await page.render({ canvas, viewport }).promise;
      pages.push(canvas.toDataURL("image/png"));
      page.cleanup();
    }
    return pages;
  } finally {
    await task.destroy();
  }
}
