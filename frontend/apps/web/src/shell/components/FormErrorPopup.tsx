/**
 * THE FORM ERROR POPUP (the owner, 2026-12-22): "when we are at the end of the page and
 * click, the warning shows at the top and I don't know until I scroll up."
 *
 * Every form page shows its refusal in an alert box (`role="alert"`) at the top of the
 * form. This watches the page: when such a box appears -- or its message changes --
 * inside a form, the same message pops up at the top right of the screen, wherever the
 * person has scrolled to, with "Show on the form" to scroll to it. It closes by itself
 * after a while, with ×, or when the box goes away.
 *
 * ONE PLACE, EVERY FORM: no form has to opt in. Only the form's own error box counts --
 * an alert placed straight inside the <form>. A field's own message (deeper down) is
 * already beside the field; alerts in a dialog or outside a form are left alone.
 */

import { useEffect, useRef, useState } from "react";
import { AlertCircleIcon, XIcon } from "lucide-react";

import styles from "./FormErrorPopup.module.css";

const SHOW_FOR_MS = 9000;

interface Shown {
  text: string;
  target: Element;
  /** Changes for every new showing, so the same message twice re-opens it. */
  key: number;
}

function formAlertText(el: Element): string | null {
  if (el.getAttribute("role") !== "alert") return null;
  // The form's own error box sits straight inside the <form>; an alert deeper down
  // belongs to one field and is already shown beside it.
  if (el.parentElement?.tagName !== "FORM" || el.closest("dialog, [role='dialog']")) return null;
  const text = (el.textContent ?? "").trim();
  return text || null;
}

export function FormErrorPopup({ root }: { root: React.RefObject<HTMLElement | null> }) {
  const [shown, setShown] = useState<Shown | null>(null);
  const seen = useRef(new WeakMap<Element, string>());
  const counter = useRef(0);

  useEffect(() => {
    const host = root.current;
    if (!host) return;

    const check = () => {
      let latest: { el: Element; text: string } | null = null;
      for (const el of host.querySelectorAll("form [role='alert']")) {
        const text = formAlertText(el);
        if (!text) continue;
        if (seen.current.get(el) !== text) {
          seen.current.set(el, text);
          latest = { el, text };
        }
      }
      if (latest) {
        counter.current += 1;
        setShown({ text: latest.text, target: latest.el, key: counter.current });
      }
      // The box it points at is gone (fixed, or the page changed): close.
      setShown((current) =>
        current && !host.contains(current.target) ? null : current,
      );
    };

    const observer = new MutationObserver(check);
    observer.observe(host, { childList: true, subtree: true, characterData: true });
    return () => observer.disconnect();
  }, [root]);

  useEffect(() => {
    if (!shown) return;
    const timer = window.setTimeout(() => setShown(null), SHOW_FOR_MS);
    return () => window.clearTimeout(timer);
  }, [shown]);

  if (!shown) return null;
  return (
    <div key={shown.key} className={styles.popup} role="status" aria-live="assertive">
      <AlertCircleIcon className={styles.icon} size={18} aria-hidden="true" />
      <div className={styles.text}>
        <p className={styles.title}>Not saved</p>
        <p className={styles.message}>{shown.text}</p>
        <button
          type="button"
          className={styles.show}
          onClick={() => {
            shown.target.scrollIntoView({ block: "start", behavior: "smooth" });
            setShown(null);
          }}
        >
          Show on the form
        </button>
      </div>
      <button
        type="button"
        className={styles.close}
        aria-label="Close"
        onClick={() => setShown(null)}
      >
        <XIcon size={16} aria-hidden="true" />
      </button>
    </div>
  );
}
