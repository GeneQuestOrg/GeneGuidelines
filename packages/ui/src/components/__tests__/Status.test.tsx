import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { Status, StatusCopyProvider, STATUS_VALUES, type StatusValue } from "../Status";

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

  it("keeps the caller's override", () => {
    const { rerender } = render(<Status status="pending" label="Source-backed" />);
    expect(screen.getByText("Source-backed")).toBeInTheDocument();
    rerender(<Status status="ai-draft" label="Szkic AI" />);
    expect(screen.getByText("Szkic AI")).toBeInTheDocument();
  });

  it("gives an unknown status the AI-draft dot and class, not a borrowed colour", () => {
    const { container } = render(<Status status={"approved" as StatusValue} />);
    const pill = container.querySelector(".status") as HTMLElement;
    expect(pill.className).toContain("status--ai-draft");
    expect(pill.className).not.toContain("status--approved");
    expect((container.querySelector(".status__dot") as HTMLElement).style.background).toBe("var(--st-slate)");
  });
});

/**
 * The defaults of "pending", "verified" and "consensus" read "Source-backed" and "Clinician-rated": a change request awaiting review was shown as source-backed and a merged change as rated by a clinician, though nothing on the platform records either. Without the caller's own label, no status claims sources, clinician ratings, approval or verification.
 */
describe("Status defaults claim nothing", () => {
  const ALL: StatusValue[] = ["pending", "ai-draft", "under-review", "verified", "consensus", "superseded", "rejected", "live"];

  it.each(ALL)("%s says nothing about sources, clinicians, approval or verification", (status) => {
    const { container } = render(<Status status={status} />);
    const pill = container.querySelector(".status") as HTMLElement;
    const label = pill.querySelector(".status__label")?.textContent ?? "";
    expect(label).not.toMatch(/source|clinician|rated|verified|approved|consensus|expert/i);
    expect(pill.getAttribute("title") ?? "").not.toMatch(/rated helpful|cited peer-reviewed/i);
  });

  it("labels a pending item as pending", () => {
    render(<Status status="pending" />);
    expect(screen.getByText("Pending")).toBeInTheDocument();
    expect(screen.queryByText("Source-backed")).not.toBeInTheDocument();
  });

  it("labels verified and consensus as accepted, not clinician-rated", () => {
    const { rerender } = render(<Status status="verified" />);
    expect(screen.getByText("Accepted")).toBeInTheDocument();
    rerender(<Status status="consensus" />);
    expect(screen.getByText("Accepted")).toBeInTheDocument();
    expect(screen.queryByText(/Clinician-rated/)).not.toBeInTheDocument();
  });
});

/**
 * A Polish page showed "Live" on a running research run: the pill's copy was English and only some callers passed a translation. The app provides copy for every status once; a caller's own label still wins.
 */
describe("StatusCopyProvider", () => {
  const copy = { live: { label: "W toku", text: "Trwa." }, "ai-draft": { label: "Szkic AI", text: "Szkic napisany przez AI." } };

  it("gives every pill the app's copy", () => {
    const { container } = render(
      <StatusCopyProvider copy={copy}>
        <Status status="live" compact />
      </StatusCopyProvider>,
    );
    expect(screen.getByText("W toku")).toBeInTheDocument();
    expect(screen.queryByText("Live")).not.toBeInTheDocument();
    expect(container.querySelector(".status")?.getAttribute("title")).toBe("Trwa.");
  });

  it("lets a caller's label win over the provided copy", () => {
    render(
      <StatusCopyProvider copy={copy}>
        <Status status="live" label="Zatrzymany" />
      </StatusCopyProvider>,
    );
    expect(screen.getByText("Zatrzymany")).toBeInTheDocument();
  });

  it("gives an unknown status the provided AI-draft copy", () => {
    render(
      <StatusCopyProvider copy={copy}>
        <Status status={"approved" as StatusValue} />
      </StatusCopyProvider>,
    );
    expect(screen.getByText("Szkic AI")).toBeInTheDocument();
  });

  it("falls back to the English default for a status the app gave no copy", () => {
    render(
      <StatusCopyProvider copy={copy}>
        <Status status="rejected" />
      </StatusCopyProvider>,
    );
    expect(screen.getByText("Rejected")).toBeInTheDocument();
  });

  it("lists every status it styles", () => {
    expect([...STATUS_VALUES].sort()).toEqual(["ai-draft", "consensus", "live", "pending", "rejected", "superseded", "under-review", "verified"]);
  });
});
