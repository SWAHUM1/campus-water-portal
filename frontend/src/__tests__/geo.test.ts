import { describe, expect, it } from "vitest";

import { boundsToBbox, isValidCoordinate } from "../utils/geo";

describe("map geometry helpers", () => {
  it("serialises bounds in min_lon,min_lat,max_lon,max_lat order", () => {
    expect(
      boundsToBbox({ south: 12.1, west: 77.2, north: 12.3, east: 77.4 }),
    ).toBe("77.200000,12.100000,77.400000,12.300000");
  });

  it("rejects missing and out-of-range coordinates", () => {
    expect(isValidCoordinate(null)).toBe(false);
    expect(isValidCoordinate({ latitude: 91, longitude: 77 })).toBe(false);
    expect(isValidCoordinate({ latitude: 12.9, longitude: 77.5 })).toBe(true);
  });
});
