/**
 * A PHOTO OR SIGNATURE THAT HAS NO ADDRESS OF ITS OWN (Q48, 2026-12-08). The
 * API checks who asks, so the picture is fetched WITH the person's sign-in
 * (`requestBlob`) and shown through a short-lived object URL that only this
 * page can use -- never an `<img src>` pointing at a file anybody could open.
 */

import { useEffect, useState } from "react";

import { requestBlob } from "../../../../shared/api/request";

interface PrivateImageProps {
  /** The API's checked download for this file. */
  src: string;
  alt: string;
  className?: string;
}

export function PrivateImage({ src, alt, className }: PrivateImageProps) {
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let alive = true;
    let made: string | null = null;
    setFailed(false);
    requestBlob(src)
      .then((blob) => {
        if (!alive) return;
        made = URL.createObjectURL(blob);
        setObjectUrl(made);
      })
      .catch(() => {
        if (alive) setFailed(true);
      });
    return () => {
      alive = false;
      if (made) URL.revokeObjectURL(made);
    };
  }, [src]);

  if (failed) return <span role="img" aria-label={`${alt} (could not be loaded)`}>—</span>;
  if (!objectUrl) return <span aria-busy="true">Loading…</span>;
  return <img src={objectUrl} alt={alt} className={className} />;
}
