import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import type { PublicDoctor } from "../types/doctor";
import { PUBLIC_DOCTORS } from "./publicDoctors";

/**
 * The fixture copy of backend/content_doctors.json is held to the same rules as the API (backend/tests/test_doctor_directory_invariants.py): the old fixture carried hand-typed scores, invented endorsements and a parent recommendation nobody sent, and fixture mode renders it as real profiles.
 */
const ADDED_VIA = new Set(["pubmed", "parent", "curated", "nil"]);

function violations(d: PublicDoctor): string[] {
  const out: string[] = [];
  if (d.score != null && (d.publications ?? []).length === 0 && !d.evidence) out.push("score without evidence");
  for (const e of d.endorsements) if (!/^https?:\/\//.test(e.sourceUrl ?? "")) out.push("endorsement without a source URL");
  if ((d.rodo?.emailSent || d.rodo?.status === "informed") && !d.rodo?.emailRef) out.push("mail claim without emailRef");
  if (d.addedVia && !ADDED_VIA.has(d.addedVia)) out.push(`addedVia ${d.addedVia}`);
  for (const r of d.parentRecs ?? []) if (!r.submissionId) out.push("parent recommendation without submissionId");
  return out;
}

interface SeedRow {
  readonly slug: string;
  readonly score?: number | null;
  readonly addedVia?: string;
  readonly publications?: readonly { readonly pmid: string }[];
}

const seed = JSON.parse(
  readFileSync(fileURLToPath(new URL("../../../backend/content_doctors.json", import.meta.url)), "utf-8"),
) as { doctors: SeedRow[] };

describe("fixture doctors", () => {
  it.each(PUBLIC_DOCTORS.map((d) => [d.slug, d] as const))("%s carries no unsupported claim", (_slug, doctor) => {
    expect(violations(doctor)).toEqual([]);
  });

  it("stays in step with backend/content_doctors.json", () => {
    const bySlug = new Map(seed.doctors.map((r) => [r.slug, r]));
    expect(PUBLIC_DOCTORS.map((d) => d.slug).sort()).toEqual([...bySlug.keys()].sort());
    for (const d of PUBLIC_DOCTORS) {
      const row = bySlug.get(d.slug)!;
      expect(d.score ?? null).toBe(row.score ?? null);
      expect(d.addedVia).toBe(row.addedVia);
      expect((d.publications ?? []).map((p) => p.pmid)).toEqual((row.publications ?? []).map((p) => p.pmid));
    }
  });
});
