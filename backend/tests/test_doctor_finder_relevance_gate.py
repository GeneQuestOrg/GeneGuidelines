"""The doctor finder lists an author for a disease only if one of their papers names it.

The FOP run searched GNAS (the FD gene) and listed pancreatic-cancer pathologists as FOP specialists; a data migration removed 954 of 2157 such authors afterwards. This is the in-finder gate that makes the class impossible on the next run.
"""

from __future__ import annotations

from typing import Any

from backend.flows.doctor_finder.relevance_gate import gate_authors, paper_mentions_topic, split_genes, topic_terms
from backend.flows.doctor_finder.report_builder import run

FOP = "Fibrodysplasia Ossificans Progressiva"


def _author(last: str, titles: list[str], score: float = 50.0) -> dict[str, Any]:
    return {
        "author_key": f"{last.lower()}_x",
        "last_name": last,
        "fore_name": "Test",
        "country_primary": "US",
        "continent_primary": "North America",
        "role": {"role": "senior_investigator"},
        "score": score,
        "papers": [
            {"pmid": str(9000 + i), "title": t, "year": 2024, "publication_types": ["Journal Article"], "author_position": "last", "central": True, "mesh_major": True}
            for i, t in enumerate(titles)
        ],
    }


def _fop_run(authors: list[dict[str, Any]]) -> dict[str, Any]:
    ctx = {"aggregated_authors": authors, "initial": {"disease_name": FOP, "disease_aliases": ["FOP", "dysplasia"], "gene": "ACVR1"}}
    return run(ctx)["doctor_report"]


def test_gnas_and_pancreatic_cancer_authors_are_dropped_from_an_fop_run() -> None:
    report = _fop_run(
        [
            _author("Kaplan", ["The ACVR1 R206H mutation in fibrodysplasia ossificans progressiva"], 90),
            _author("Shore", ["Heterotopic ossification in FOP: a natural history study"], 80),
            _author("Pathologist", ["GNAS mutations in intraductal papillary mucinous neoplasms of the pancreas"], 95),
            _author("Endocrinologist", ["Fibrous dysplasia of bone and GNAS activating variants"], 85),
            _author("Mixed", ["Pancreatic cancer outcomes", "Palovarotene for fibrodysplasia ossificans progressiva"], 70),
        ]
    )
    names = [e["display_name"] for e in report["top_authors"]]
    assert names == ["Test Kaplan", "Test Shore", "Test Mixed"]
    assert report["relevance_dropped"] == 2
    assert report["total_authors_found"] == 5
    mixed = next(e for e in report["top_authors"] if e["display_name"] == "Test Mixed")
    assert [p["title"] for p in mixed["key_papers"]] == ["Palovarotene for fibrodysplasia ossificans progressiva"]
    assert "Relevance gate: 2 of 5" in report["markdown"]


def test_nobody_on_topic_lists_nobody() -> None:
    report = _fop_run([_author("Pathologist", ["GNAS in pancreatic neoplasms"])])
    assert report["top_authors"] == [] and report["relevance_dropped"] == 1


def test_terms_are_whole_words_and_generic_aliases_do_not_count() -> None:
    terms = topic_terms(FOP, ["FOP", "dysplasia", "FD"], split_genes("ACVR1, ACVR1"))
    assert terms == ["fibrodysplasia ossificans progressiva", "fop", "acvr1"]
    assert paper_mentions_topic({"title": "ACVR1-R206H knock-in mice"}, terms)
    assert not paper_mentions_topic({"title": "ACVR1B signalling in the pancreas"}, terms)
    assert not paper_mentions_topic({"title": "Craniofacial fibrous dysplasia"}, terms)
    assert paper_mentions_topic({"title": "Bone formation", "abstract": "Patients with FOP were enrolled."}, terms)


def test_gate_keeps_only_the_on_topic_papers() -> None:
    kept, dropped = gate_authors([_author("Mixed", ["GNAS and the pancreas", "FOP flare-ups"])], ["fop"])
    assert dropped == 0 and [p["title"] for p in kept[0]["papers"]] == ["FOP flare-ups"]


def test_split_genes_handles_lists_and_separators() -> None:
    assert split_genes("PTPN11, SOS1;RAF1") == ["PTPN11", "SOS1", "RAF1"]
    assert split_genes(["GNAS"]) == ["GNAS"]
    assert split_genes(None) == []
