# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.
"""Time local ticket indexing against disposable synthetic working copies."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from changelogmanager.workspace import ScanStats, rebuild, search


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repos", type=int, default=250)
    parser.add_argument("--tickets", type=int, default=200)
    args = parser.parse_args()
    if min(args.repos, args.tickets) < 1:
        parser.error("both counts must be positive")
    with TemporaryDirectory(prefix="katl-benchmark-") as temp:
        root = Path(temp) / "sources"
        db = Path(temp) / "index.sqlite3"
        for repo in range(args.repos):
            folder = root / f"repo-{repo:04d}"
            (folder / ".git").mkdir(parents=True)
            (folder / ".git/HEAD").write_text(
                "ref: refs/heads/main\n", encoding="utf-8"
            )
            (folder / "tickets").mkdir()
            for i in range(args.tickets):
                ticket = folder / "tickets" / f"{i:04d}-example.md"
                ticket.write_text(
                    f"# {ticket.stem} - Example {i}\n\n- **Category:** fixed\n- **Status:** accepted\n"
                    f"\n---\n\nAcceptance criteria for item {i} in repo {repo}.\n",
                    encoding="utf-8",
                )
        for stage in ("cold", "warm", "one-edit"):
            if stage == "one-edit":
                with (root / "repo-0000/tickets/0000-example.md").open(
                    "a", encoding="utf-8"
                ) as stream:
                    stream.write("Changed\n")
            stats = ScanStats()
            start = perf_counter()
            count, warnings = rebuild(db, [root], stats=stats)
            elapsed = perf_counter() - start
            expected = {"cold": args.repos * args.tickets, "warm": 0, "one-edit": 1}[
                stage
            ]
            if (
                warnings
                or count != args.repos * args.tickets
                or stats.parsed != expected
            ):
                raise RuntimeError((count, stats, warnings[:3]))
            print(
                f"{stage}: {elapsed:.3f}s, {stats.parsed} parsed, {stats.reused} reused",
                flush=True,
            )
        start = perf_counter()
        matches = search(db, "item 0 in repo", "accepted")
        elapsed = perf_counter() - start
        if len(matches) != args.repos:
            raise RuntimeError("Incorrect result count")
        print(
            f"search: {elapsed:.3f}s for {len(matches)} results, {db.stat().st_size / 1e6:.1f} MB",
            flush=True,
        )


if __name__ == "__main__":
    main()
