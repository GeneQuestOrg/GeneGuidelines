"""The enum values the public site renders, as committed for the frontend's label test, match the backend.

Raw codes reached the live page on 2026-12-18 ("active_contributor" on doctor profiles, "country" on foundation cards) because the frontend had no label for a value the backend returned. The frontend test checks that every exported value has an English and a Polish label; this test makes sure the export is current, so a value added to the backend fails here until it is exported and labelled.
"""

from __future__ import annotations

import json

from backend.scripts.export_ui_enums import OUT_PATH, build_enum_export, render


def test_committed_export_matches_the_backend() -> None:
    committed = json.loads(OUT_PATH.read_text(encoding="utf-8"))
    current = build_enum_export()
    stale = {
        name: {"backend": values, "committed": committed["fields"].get(name)}
        for name, values in current["fields"].items()
        if committed["fields"].get(name) != values
    }
    removed = sorted(set(committed["fields"]) - set(current["fields"]))
    assert not stale and not removed, (
        "frontend-public/src/generated/backendEnums.json is out of date; run "
        "`python3 -m backend.scripts.export_ui_enums`, then give every new value an English and a Polish label. "
        f"Changed: {stale}; no longer exported: {removed}"
    )
    assert OUT_PATH.read_text(encoding="utf-8") == render(current), "rerun the export script: the file differs in formatting"


def test_the_finder_role_codes_that_reached_the_page_are_exported() -> None:
    codes = build_enum_export()["fields"]["doctor.role.finderCode"]
    assert {"active_contributor", "case_reporter", "guideline_author", "senior_investigator", "peripheral"} <= set(codes)


def test_every_exported_field_has_values() -> None:
    fields = build_enum_export()["fields"]
    assert fields and all(values for values in fields.values())
    assert all(isinstance(value, str) and value for values in fields.values() for value in values)
