/**
 * SMS's SIGNATURE PAD (the owner, 2026-12-16: a new one for SMS; the old Site
 * Services' pad went with it).
 *
 * Somebody signs with a finger, a stylus or the mouse (pointer events, so all
 * three are one code path). Each finished stroke hands the drawing up as a PNG
 * data URL -- the shape the sign endpoints take -- and Clear hands up "".
 *
 * Drawn at the screen's pixel density, so a signature is not blurry on a phone,
 * and the canvas keeps its drawing when the page resizes. `value` is the
 * source of truth for "is there a signature": when the parent clears it (after
 * saving, or on Clear), the canvas is wiped too.
 *
 * MEASURED WHEN SOMEBODY STARTS TO SIGN, not only when it is mounted: inside the
 * sign pop-up it is mounted while the pop-up is closed and has no size, and it
 * kept the browser's default 300 x 150 drawing -- the rest of the signature was
 * lost (found 2026-12-26).
 */

import { useCallback, useEffect, useId, useRef, useState } from "react";
import type { PointerEvent as ReactPointerEvent } from "react";

import styles from "./SignaturePad.module.css";

export interface SignaturePadProps {
  /** What is being signed, shown above the pad ("Customer's signature"). */
  label: string;
  /** The current signature as a PNG data URL, or "" for none. */
  value: string;
  /** Called with a PNG data URL after each stroke, and "" on Clear. */
  onChange: (value: string) => void;
  /** Greyed and not drawable (while saving). */
  disabled?: boolean;
}

const INK = "#111827";
const LINE_WIDTH = 2.2;

export function SignaturePad({ label, value, onChange, disabled = false }: SignaturePadProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const drawing = useRef(false);
  const last = useRef<{ x: number; y: number } | null>(null);
  const [hasInk, setHasInk] = useState(false);
  const labelId = useId();
  // `fit` reads this rather than state, so it need not change identity.
  const hasInkRef = useRef(false);
  hasInkRef.current = hasInk;

  const context = useCallback((): CanvasRenderingContext2D | null => {
    return canvasRef.current?.getContext("2d") ?? null;
  }, []);

  // Size the drawing surface to the element at the screen's density, keeping
  // whatever was already drawn. Nothing to do when it is that size already:
  // giving a canvas a size empties it.
  const fit = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ratio = window.devicePixelRatio || 1;
    const { width, height } = canvas.getBoundingClientRect();
    if (!width || !height) return;
    const wide = Math.round(width * ratio);
    const high = Math.round(height * ratio);
    if (canvas.width === wide && canvas.height === high) return;
    const kept = canvas.width && canvas.height ? canvas.toDataURL("image/png") : null;
    canvas.width = wide;
    canvas.height = high;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.lineWidth = LINE_WIDTH;
    ctx.strokeStyle = INK;
    if (kept && hasInkRef.current) {
      const image = new Image();
      image.onload = () => ctx.drawImage(image, 0, 0, width, height);
      image.src = kept;
    }
  }, []);

  useEffect(() => {
    fit();
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, [fit]);

  // Cleared by the parent: wipe the drawing too.
  useEffect(() => {
    if (value) return;
    const canvas = canvasRef.current;
    const ctx = context();
    if (canvas && ctx) {
      ctx.save();
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.restore();
    }
    setHasInk(false);
  }, [value, context]);

  function point(event: ReactPointerEvent<HTMLCanvasElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    return { x: event.clientX - rect.left, y: event.clientY - rect.top };
  }

  function start(event: ReactPointerEvent<HTMLCanvasElement>) {
    if (disabled) return;
    event.preventDefault();
    fit(); // On screen now for certain, whatever it was when it was mounted.
    event.currentTarget.setPointerCapture?.(event.pointerId);
    drawing.current = true;
    const at = point(event);
    last.current = at;
    const ctx = context();
    if (ctx) {
      // A tap is a dot.
      ctx.beginPath();
      ctx.arc(at.x, at.y, LINE_WIDTH / 2, 0, Math.PI * 2);
      ctx.fillStyle = INK;
      ctx.fill();
    }
  }

  function move(event: ReactPointerEvent<HTMLCanvasElement>) {
    if (!drawing.current || disabled) return;
    event.preventDefault();
    const at = point(event);
    const ctx = context();
    if (ctx && last.current) {
      ctx.beginPath();
      ctx.moveTo(last.current.x, last.current.y);
      ctx.lineTo(at.x, at.y);
      ctx.stroke();
    }
    last.current = at;
  }

  function end() {
    if (!drawing.current) return;
    drawing.current = false;
    last.current = null;
    const canvas = canvasRef.current;
    if (!canvas) return;
    setHasInk(true);
    onChange(canvas.toDataURL("image/png"));
  }

  function clear() {
    onChange("");
  }

  return (
    <div className={styles.pad} data-disabled={disabled || undefined}>
      <div className={styles.head}>
        <span id={labelId} className={styles.label}>
          {label}
        </span>
        <button
          type="button"
          className={styles.clear}
          onClick={clear}
          disabled={disabled || (!hasInk && !value)}
        >
          Clear
        </button>
      </div>
      <canvas
        ref={canvasRef}
        className={styles.canvas}
        role="img"
        aria-labelledby={labelId}
        aria-describedby={`${labelId}-hint`}
        onPointerDown={start}
        onPointerMove={move}
        onPointerUp={end}
        onPointerLeave={end}
        onPointerCancel={end}
      />
      <p id={`${labelId}-hint`} className={styles.hint}>
        {hasInk || value ? "Signed. Clear to sign again." : "Sign inside the box."}
      </p>
    </div>
  );
}
