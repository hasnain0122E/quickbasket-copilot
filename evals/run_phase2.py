"""Run the Phase 2 evals. Feature 4 has the search test (E1); Feature 8 adds E2 and E3.

Run it with: uv run python -m evals.run_phase2
It uses the real embedding model and Pinecone, but no chat model.
"""

import json
import sys
from pathlib import Path
from typing import Any

from copilot.config import ConfigError, get_embeddings, get_vector_client, help_index, min_score
from copilot.knowledge import HelpSearch

EVALS_DIR = Path(__file__).resolve().parent
E1_TARGET = 17


def _cases(name: str) -> list[dict[str, Any]]:
    """Read one given eval file."""
    lines = (EVALS_DIR / name).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def _search(search: HelpSearch, question: str) -> dict[str, Any]:
    """Search once. An unreachable help center stops the run: it is not a score."""
    answer = search.search(question)
    if answer["error"]:
        raise RuntimeError(answer["error"])
    return answer


def run_e1(search: HelpSearch) -> int:
    """E1: count the help questions whose expected page is in the results."""
    hits = 0
    for case in _cases("help_cases.jsonl"):
        results = _search(search, case["question"])["results"]
        hit = case["expected_file"] in {result["file"] for result in results}
        hits += hit
        best = f"{results[0]['score']:.3f}" if results else "not found"
        print(f"{case['id']} {'ok  ' if hit else 'MISS'} {best:9} {case['question']}")
    return hits


def count_not_found(search: HelpSearch) -> int:
    """Count the unanswerable questions that the cutoff alone rejects (spec E1-b)."""
    rejected = 0
    for case in _cases("handover_cases.jsonl"):
        answer = _search(search, case["question"])
        rejected += not answer["found"]
        best = f"{answer['results'][0]['score']:.3f}" if answer["found"] else "not found"
        print(f"{case['id']} {best:9} {case['question']}")
    return rejected


def main() -> int:
    """Run the search test and print the scores."""
    try:
        cutoff = min_score()
        search = HelpSearch(get_vector_client(), get_embeddings(), help_index(), cutoff)
        hits = run_e1(search)
        rejected = count_not_found(search)
    except ConfigError as error:
        print(f"Setup problem: {error}", file=sys.stderr)
        return 1
    except RuntimeError as error:
        print(f"Stopped: {error} Run rebuild-index first.", file=sys.stderr)
        return 1
    print(f"Cutoff: {cutoff}")
    print(f"E1: {hits} of 20 (target {E1_TARGET})")
    print(f"Not found by the cutoff alone: {rejected} of 10")
    return 0 if hits >= E1_TARGET else 1


if __name__ == "__main__":
    sys.exit(main())
