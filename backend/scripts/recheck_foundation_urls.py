"""Re-check the URL of every stored foundation and report the ones that do not answer.

The finder now refuses a foundation whose URL does not resolve (services/foundations_finder.py); this finds the rows stored before that, or links that died since. Read-only: it prints and exits non-zero, it does not change the database — unlinking or fixing a row is a decision for a person.

    DB_URL=... python3 -m backend.scripts.recheck_foundation_urls [--json]

Same rule as the finder and scripts/audit_live.py (backend/shared/url_check.py): HEAD, then GET, redirects followed, 2xx/3xx accepted, 8 s timeout.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from backend.content.foundations import Foundation, SqlaFoundationRepo
from backend.shared.url_check import url_resolves


def dead_foundations(foundations: list[Foundation], check: Callable[[str], bool] = url_resolves) -> list[Foundation]:
    with ThreadPoolExecutor(max_workers=8) as pool:
        alive = list(pool.map(lambda f: check(f.url), foundations))
    return [f for f, ok in zip(foundations, alive) if not ok]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="print the dead rows as JSON")
    args = parser.parse_args(argv)

    foundations = SqlaFoundationRepo().list_all()
    dead = dead_foundations(foundations)
    if args.json:
        print(json.dumps([{"id": f.id, "name": f.name, "url": f.url, "diseases": list(f.diseases), "source": f.source} for f in dead], indent=2))
    else:
        for f in dead:
            print(f"  DEAD  #{f.id} {f.name} — {f.url or '(no URL)'} — diseases: {', '.join(f.diseases) or '-'} — source: {f.source}")
        print(f"{len(dead)} of {len(foundations)} stored foundation URL(s) do not answer.")
    return 1 if dead else 0


if __name__ == "__main__":
    sys.exit(main())
