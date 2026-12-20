#!/usr/bin/env python3
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "content" / "docs"


def main() -> int:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "yazi"
    docs = source / "docs"
    if not docs.is_dir():
        print(f"no docs directory at {docs}", file=sys.stderr)
        return 1
    commit = sys.argv[2] if len(sys.argv) > 2 else ""
    if not commit:
        try:
            commit = subprocess.run(
                ["git", "-C", str(source), "rev-parse", "HEAD"],
                check=True, capture_output=True, text=True,
            ).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            print("pass the source commit as the second argument", file=sys.stderr)
            return 1
    if DEST.exists():
        shutil.rmtree(DEST)
    DEST.mkdir(parents=True)
    count = 0
    for path in sorted(docs.glob("*.md")):
        shutil.copyfile(path, DEST / path.name)
        count += 1
    (DEST / "SOURCE").write_text(commit + "\n")
    print(f"copied {count} docs from {source} at {commit[:8]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
