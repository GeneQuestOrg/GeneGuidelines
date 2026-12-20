import { describe, expect, it } from "vitest";
import { canonicalizePath } from "./useHistoryRouter";

describe("canonicalizePath", () => {
  it("sends the legacy add-disease path to start research", () => {
    expect(canonicalizePath("/add-disease")).toBe("/start-research");
  });

  it("sends a switched-off flowchart page to its disease page", () => {
    expect(canonicalizePath("/diseases/fd/flowchart")).toBe("/diseases/fd");
    expect(canonicalizePath("/diseases/fd/flowchart/")).toBe("/diseases/fd");
  });

  it("keeps the locale prefix when it redirects a flowchart page", () => {
    expect(canonicalizePath("/pl/diseases/fd/flowchart")).toBe("/pl/diseases/fd");
  });

  it("leaves every other path alone", () => {
    expect(canonicalizePath("/diseases/fd")).toBe("/diseases/fd");
    expect(canonicalizePath("/diseases/fd/guidelines")).toBe("/diseases/fd/guidelines");
    expect(canonicalizePath("/pl/diseases/fd/map")).toBe("/pl/diseases/fd/map");
  });
});
