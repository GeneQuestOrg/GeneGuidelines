"""Export the enum values the public site renders, so every one of them has a label.

On 2026-12-18 an outside audit of the live site found raw codes on screen: finder role codes such as ``active_contributor`` on doctor profiles and the word ``country`` on foundation cards. Each came from a backend value the frontend had no label for. This script reads the value sets from the backend's own definitions (``Literal`` types read with ``typing.get_args``, constants, the finder's role cascade, the vocabularies the finder prompts name, the committed seeds) and writes them to ``frontend-public/src/generated/backendEnums.json``. A vitest test checks that every value has an English and a Polish label, and ``backend/tests/test_ui_enum_export.py`` fails when the committed file no longer matches the backend, so a new backend value cannot reach the page without a label.

    python3 -m backend.scripts.export_ui_enums           # rewrite the JSON
    python3 -m backend.scripts.export_ui_enums --check   # exit 1 when it is out of date

Only fields the public UI renders are listed. Free text (a curated role such as "National Consultant in maxillofacial surgery", a shelf document's role, a foundation's services) is not an enum and is not exported. The one exception is the specialty line: the curated seed's specialty text and the default a family's submission gets are exported with the NUCC codes and groups the finder can attach, because Polish pages showed them in English.
"""

from __future__ import annotations

import argparse
import ast
import inspect
import json
import pathlib
import re
import sys
import textwrap
from typing import Any, Literal, get_args, get_origin

_REPO = pathlib.Path(__file__).resolve().parents[2]
OUT_PATH = _REPO / "frontend-public" / "src" / "generated" / "backendEnums.json"

# What the bootstrap and the pipeline write into ``diseases.status`` (the INSERT in backend/routers/pipeline.py and the document in backend/content/guideline_publishing.py). The column is free text; the seeded rows add theirs below.
_DISEASE_STATUS_WRITTEN_BY_CODE = ("ai-draft",)

_ONE_OF_RE = re.compile(r"One of:\s*(?P<values>[^.]+)\.")


def _literal_values(annotation: Any) -> list[str]:
    """String members of every ``Literal`` inside an annotation (through ``Optional``, unions and ``dict[str, Literal[...]]``)."""
    if get_origin(annotation) is Literal:
        return [arg for arg in get_args(annotation) if isinstance(arg, str)]
    values: list[str] = []
    for arg in get_args(annotation):
        values.extend(_literal_values(arg))
    return values


def _field_literal(model: Any, field: str) -> list[str]:
    values = _literal_values(model.model_fields[field].annotation)
    if not values:
        raise ValueError(f"{model.__name__}.{field} has no Literal values to export")
    return values


def _one_of(model: Any, field: str) -> list[str]:
    """The vocabulary a finder prompt names in a field description ("One of: a, b, c.")."""
    description = model.model_fields[field].description or ""
    match = _ONE_OF_RE.search(description)
    if match is None:
        raise ValueError(f"{model.__name__}.{field} description names no 'One of:' vocabulary")
    return [value.strip() for value in match.group("values").split(",") if value.strip()]


def _returned_strings(func: Any) -> set[str]:
    """String constants a function returns, read from its source."""
    tree = ast.parse(textwrap.dedent(inspect.getsource(func)))
    return {
        node.value.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Return) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
    }


def _seed(name: str, key: str) -> list[dict[str, Any]]:
    data = json.loads((_REPO / "backend" / name).read_text(encoding="utf-8"))
    rows = data.get(key, []) if isinstance(data, dict) else data
    return [row for row in rows if isinstance(row, dict)]


def _seed_values(name: str, key: str, field: str) -> set[str]:
    return {str(row[field]) for row in _seed(name, key) if row.get(field)}


def build_enum_export() -> dict[str, Any]:
    """The exported value sets, keyed by ``<entity>.<field>``; each list is sorted."""
    from backend.content_models import (
        ClinicalSpecialtyResponse,
        DoctorScopeResponse,
        PracticeResponse,
        PrStatus,
        PublicDoctorResponse,
    )
    from backend.contracts.guidelines_v1 import SHELF_DOC_KINDS
    from backend.doctor_catalog import SUBMISSION_DEFAULT_SPECIALTY
    from backend.facility_capability import _PATTERNS, capabilities_for
    from backend.flows.doctor_finder import nppes, role_classifier
    from backend.flows.doctor_finder.scoring import POSITION_MULTIPLIERS, ROLE_BASE_SCORES
    from backend.services.foundations_finder import _Foundation
    from backend.services.trials_finder import _ExtractedTrial

    practice_types = {str(PracticeResponse.model_fields["type"].default)}
    for doctor in _seed("content_doctors.json", "doctors"):
        practice_types.update(str(p["type"]) for p in doctor.get("practices") or [] if isinstance(p, dict) and p.get("type"))

    specialties = nppes.attachable_specialties()
    if not specialties:
        raise ValueError("the NUCC specialty table is missing or empty (backend/data/specialty_taxonomy)")

    fields: dict[str, set[str]] = {
        "bibliography.shelfKind": set(SHELF_DOC_KINDS),
        "disease.status": set(_DISEASE_STATUS_WRITTEN_BY_CODE) | _seed_values("content_seed.json", "diseases", "status"),
        "doctor.addedVia": set(_field_literal(PublicDoctorResponse, "addedVia")),
        # The NUCC codes the NPPES step can attach, and the classification each one carries as its filter group.
        "doctor.clinicalSpecialty.code": {entry.code for entry in specialties},
        "doctor.clinicalSpecialty.group": {entry.classification for entry in specialties if entry.classification},
        "doctor.clinicalSpecialty.source": set(_field_literal(ClinicalSpecialtyResponse, "source")),
        "doctor.experienceByDisease": set(_field_literal(PublicDoctorResponse, "experienceByDisease")),
        "doctor.facility.paediatricCapability": set(_PATTERNS) | capabilities_for(["paediatric"]),
        "doctor.identityConfidence": set(_field_literal(PublicDoctorResponse, "identityConfidence")),
        "doctor.listedAs": set(_field_literal(PublicDoctorResponse, "listedAs")),
        "doctor.practice.type": practice_types,
        "doctor.publication.position": set(POSITION_MULTIPLIERS),
        "doctor.pubmedRole": set(_field_literal(PublicDoctorResponse, "pubmedRole")),
        "doctor.reachability": set(_field_literal(PublicDoctorResponse, "reachability")),
        "doctor.recencyBand": set(_field_literal(PublicDoctorResponse, "recencyBand")),
        "doctor.role.finderCode": _returned_strings(role_classifier._assign_role) | set(ROLE_BASE_SCORES),
        "doctor.scope.key": set(_field_literal(DoctorScopeResponse, "key")),
        # The free-text specialty a human wrote: the curated seed's, and the default a family's submission gets. A finder row's specialty repeats its NUCC label and is translated through the code.
        "doctor.specialty.text": _seed_values("content_doctors.json", "doctors", "specialty") | {SUBMISSION_DEFAULT_SPECIALTY},
        "foundation.scope": set(_field_literal(_Foundation, "scope"))
        | _seed_values("content_foundations_seed.json", "foundations", "scope"),
        "guidelinePr.status": set(get_args(PrStatus)),
        "trial.phase": set(_one_of(_ExtractedTrial, "phase")) | _seed_values("content_trials_seed.json", "trials", "phase"),
        "trial.status": set(_one_of(_ExtractedTrial, "status")) | _seed_values("content_trials_seed.json", "trials", "status"),
    }
    return {
        "$comment": "Generated by backend/scripts/export_ui_enums.py; do not edit by hand. Every value needs an English and a Polish label (frontend-public/src/utils/enumLabels.test.ts).",
        "fields": {name: sorted(values) for name, values in sorted(fields.items())},
    }


def render(export: dict[str, Any]) -> str:
    return json.dumps(export, indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 when the committed JSON is out of date")
    args = parser.parse_args(argv)
    text = render(build_enum_export())
    if args.check:
        current = OUT_PATH.read_text(encoding="utf-8") if OUT_PATH.exists() else ""
        if current != text:
            print(f"{OUT_PATH.relative_to(_REPO)} is out of date; run: python3 -m backend.scripts.export_ui_enums", file=sys.stderr)
            return 1
        return 0
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(text, encoding="utf-8")
    print(f"wrote {OUT_PATH.relative_to(_REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
