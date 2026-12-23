import { describe, expect, it } from "vitest";

import { degradedNotice } from "./degraded";

describe("degradedNotice", () => {
  it("returns the message for a degraded reply", () => {
    expect(degradedNotice({ degraded: true, message: "AI unavailable; answer saved." })).toBe("AI unavailable; answer saved.");
  });

  it("returns null for a healthy reply", () => {
    expect(degradedNotice({ degraded: false, message: "ignored" })).toBeNull();
  });

  it("returns null when the message is missing", () => {
    expect(degradedNotice({ degraded: true })).toBeNull();
  });

  it("returns null for an empty payload", () => {
    expect(degradedNotice(null)).toBeNull();
    expect(degradedNotice(undefined)).toBeNull();
  });
});
