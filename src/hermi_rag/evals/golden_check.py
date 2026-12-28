"""Check the hand-written questions, and freeze the held-out split.

python -m hermi_rag.evals.golden_check            # validate and show progress
python -m hermi_rag.evals.golden_check --freeze   # record the held-out split's hash
"""

from __future__ import annotations

import argparse
import hashlib
from collections import Counter
from pathlib import Path

from ..config import Settings
from ..sql.executor import DuckDBExecutor
from ..sql.generate import ensure_database
from .golden import GoldenItem, load_golden

GOLDEN = Path("evals/golden")
DOCS = Path("data/docs")
TARGET = 100
MIN_HELDOUT = 30


def digest(golden: Path = GOLDEN) -> str:
    return hashlib.sha256((golden / "heldout.yaml").read_bytes()).hexdigest()


def frozen_digest(golden: Path = GOLDEN) -> str | None:
    path = golden / "heldout.sha256"
    return path.read_text(encoding="utf-8").strip() if path.exists() else None


def problems(items: list[GoldenItem], database: Path, docs: Path = DOCS) -> list[str]:
    """Mistakes the schema cannot catch: repeats, unknown documents and reference SQL that does not run."""
    known = {path.stem for path in docs.glob("*.md")} - {"README"}
    sql = DuckDBExecutor(database)
    found = []
    for field in ("id", "question"):
        counts = Counter(str(getattr(item, field)).strip().lower() for item in items)
        found += [f"duplicate {field}: {value}" for value, n in counts.items() if n > 1]
    for item in items:
        unknown = set(item.relevant_docs or []) - known
        found += [f"{item.id}: unknown document {doc}" for doc in sorted(unknown)]
        if item.reference_sql:
            result = sql.execute_sync(item.reference_sql)
            if result.error or result.truncated or not result.rows:
                reason = result.error or "no rows, or too many rows"
                found.append(f"{item.id}: reference SQL failed: {reason}")
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    splits = {split: load_golden(GOLDEN, split) for split in ("dev", "heldout")}
    items = [item for split in splits.values() for item in split]
    if found := problems(items, ensure_database(Settings().db_path)):
        raise SystemExit("\n".join(found))
    for split, questions in splits.items():
        routes = Counter(str(item.expected_route) for item in questions)
        print(f"{split}: {len(questions)} questions {dict(routes)}")
    print(f"total: {len(items)} of {TARGET}, {sum(i.origin == 'colleague' for i in items)} from colleagues")
    frozen = frozen_digest()
    if args.freeze:
        if frozen:
            raise SystemExit("held-out split is already frozen")
        if len(items) < TARGET or len(splits["heldout"]) < MIN_HELDOUT:
            raise SystemExit(f"write {TARGET} questions first, at least {MIN_HELDOUT} held out")
        (GOLDEN / "heldout.sha256").write_text(digest() + "\n", encoding="utf-8")
        print("held-out split frozen")
    elif frozen and frozen != digest():
        raise SystemExit("held-out split changed after it was frozen")


if __name__ == "__main__":
    main()
