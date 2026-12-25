import { describe, expect, it } from "vitest";
import {
  displayToImagePoint,
  imageToDisplayPoint,
} from "./regionCoordinates.js";

describe("region coordinate scaling", () => {
  it("stores canvas points in source image pixels", () => {
    expect(
      displayToImagePoint(
        { x: 250, y: 125 },
        { width: 500, height: 250 },
        { width: 1600, height: 800 },
      ),
    ).toEqual({ x: 800, y: 400 });
  });

  it("maps saved image pixels back to the responsive canvas", () => {
    expect(
      imageToDisplayPoint(
        { x: 800, y: 400 },
        { width: 500, height: 250 },
        { width: 1600, height: 800 },
      ),
    ).toEqual({ x: 250, y: 125 });
  });
});
