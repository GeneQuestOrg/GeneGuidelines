import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { Status, type StatusValue } from "../Status";

/**
 * Every disease on the homepage showed "Source-backed", including one whose page had no sources: bootstrap writes status "ai-draft", which had no entry, and the fallback for an unknown status was the "Source-backed" pill.
 */
describe("Status", () => {
  it("labels an AI draft as such, with the neutral dot", () => {
    const { container } = render(<Status status="ai-draft" compact />);
    expect(screen.getByText("AI draft")).toBeInTheDocument();
    expect(screen.queryByText("Source-backed")).not.toBeInTheDocument();
    const dot = container.querySelector(".status__dot") as HTMLElement;
    expect(dot.style.background).toBe("var(--st-slate)");
    expect(container.querySelector(".status")?.getAttribute("title")).toMatch(/nobody has approved it/);
  });

  it("never falls back to Source-backed for a status it does not know", () => {
    render(<Status status={"something-new" as StatusValue} />);
    expect(screen.getByText("AI draft")).toBeInTheDocument();
    expect(screen.queryByText("Source-backed")).not.toBeInTheDocument();
  });

  it("does not read a status named like an object property", () => {
    render(<Status status={"constructor" as StatusValue} />);
    expect(screen.getByText("AI draft")).toBeInTheDocument();
  });

  it("keeps the labels of known statuses and the caller's override", () => {
    const { rerender } = render(<Status status="pending" />);
    expect(screen.getByText("Source-backed")).toBeInTheDocument();
    rerender(<Status status="ai-draft" label="Szkic AI" />);
    expect(screen.getByText("Szkic AI")).toBeInTheDocument();
  });
});
