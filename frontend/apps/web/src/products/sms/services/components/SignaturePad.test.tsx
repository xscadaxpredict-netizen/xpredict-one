/**
 * The signature box itself (2026-12-26). Every other test puts a button in its
 * place, so nobody noticed that a signature made in the sign pop-up was cut off:
 * the box was measured while the pop-up was still closed, and kept the browser's
 * default 300 x 150 drawing whatever its real size.
 *
 * jsdom draws and lays out nothing, so the box's size and the canvas are played
 * here: what is checked is HOW BIG the saved picture is, and that it is not wiped.
 */

import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SignaturePad } from "./SignaturePad";

/** The box on screen; nothing while the pop-up around it is closed. */
let box = { width: 0, height: 0 };
const pen = {
  setTransform: vi.fn(),
  beginPath: vi.fn(),
  arc: vi.fn(),
  fill: vi.fn(),
  moveTo: vi.fn(),
  lineTo: vi.fn(),
  stroke: vi.fn(),
  save: vi.fn(),
  restore: vi.fn(),
  clearRect: vi.fn(),
  drawImage: vi.fn(),
};

beforeEach(() => {
  vi.clearAllMocks();
  box = { width: 0, height: 0 };
  vi.stubGlobal("devicePixelRatio", 1.5);
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(pen as never);
  // The picture says its own size, which is what these tests are about.
  vi.spyOn(HTMLCanvasElement.prototype, "toDataURL").mockImplementation(function (
    this: HTMLCanvasElement,
  ) {
    return `data:image/png;${this.width}x${this.height}`;
  });
  vi.spyOn(HTMLCanvasElement.prototype, "getBoundingClientRect").mockImplementation(
    () => ({ left: 0, top: 0, ...box }) as DOMRect,
  );
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const saved = vi.fn();

function Pad() {
  const [value, setValue] = useState("");
  return (
    <SignaturePad
      label="Technician's signature"
      value={value}
      onChange={(next) => {
        saved(next);
        setValue(next);
      }}
    />
  );
}

function drawAStroke() {
  const canvas = screen.getByRole("img", { name: "Technician's signature" });
  fireEvent.pointerDown(canvas, { clientX: 20, clientY: 20 });
  fireEvent.pointerMove(canvas, { clientX: 580, clientY: 160 });
  fireEvent.pointerUp(canvas);
}

describe("the signature box", () => {
  it("saves the whole box when it was drawn in a pop-up that opened later", () => {
    render(<Pad />); // closed: nothing is laid out
    box = { width: 600, height: 180 }; // opened

    drawAStroke();

    // The box at the screen's density, not the browser's default 300 x 150.
    expect(saved).toHaveBeenLastCalledWith("data:image/png;900x270");
    expect(pen.setTransform).toHaveBeenLastCalledWith(1.5, 0, 0, 1.5, 0, 0);
  });

  it("saves the whole box on a page where it shows from the start", () => {
    box = { width: 400, height: 180 };
    render(<Pad />);

    drawAStroke();

    expect(saved).toHaveBeenLastCalledWith("data:image/png;600x270");
  });

  it("does not wipe the first stroke when a second is drawn", () => {
    render(<Pad />);
    box = { width: 600, height: 180 };

    drawAStroke();
    const sized = pen.setTransform.mock.calls.length; // giving a canvas a size empties it
    drawAStroke();

    expect(pen.setTransform).toHaveBeenCalledTimes(sized);
    expect(saved).toHaveBeenLastCalledWith("data:image/png;900x270");
  });

  it("is measured again when the pop-up comes back another size", () => {
    render(<Pad />);
    box = { width: 600, height: 180 };
    drawAStroke();
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    box = { width: 300, height: 180 };

    drawAStroke();

    expect(saved).toHaveBeenLastCalledWith("data:image/png;450x270");
  });
});
