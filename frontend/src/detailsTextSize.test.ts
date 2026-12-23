import { describe, expect, it } from "vitest";
import {
  DETAILS_TEXT_SIZE_DEFAULT,
  clampDetailsTextSize,
  collapsedDetailsMaxHeight,
  stepDetailsTextSize,
} from "./detailsTextSize";

describe("execution details text size", () => {
  it("defaults to a readable size and snaps unknown values to the nearest option", () => {
    expect(DETAILS_TEXT_SIZE_DEFAULT).toBe(14);
    expect(clampDetailsTextSize(Number.NaN)).toBe(14);
    expect(clampDetailsTextSize(12)).toBe(12);
    expect(clampDetailsTextSize(15)).toBe(14);
    expect(clampDetailsTextSize(21)).toBe(20);
    expect(clampDetailsTextSize(40)).toBe(24);
    expect(clampDetailsTextSize(4)).toBe(12);
  });

  it("steps through the available sizes and stops at the ends", () => {
    expect(stepDetailsTextSize(14, 1)).toBe(16);
    expect(stepDetailsTextSize(14, -1)).toBe(12);
    expect(stepDetailsTextSize(12, -1)).toBe(12);
    expect(stepDetailsTextSize(24, 1)).toBe(24);
  });

  it("grows the collapsed reading area with the chosen text size", () => {
    expect(collapsedDetailsMaxHeight(14)).toBeGreaterThan(collapsedDetailsMaxHeight(12));
    expect(collapsedDetailsMaxHeight(24)).toBeGreaterThan(collapsedDetailsMaxHeight(18));
  });
});
