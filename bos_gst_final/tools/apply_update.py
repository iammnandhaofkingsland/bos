#!/usr/bin/env python3
"""Copy a new BOS package over your existing BOS folder, safely.

Run it from the NEW package (the folder you just unzipped), pointing at your EXISTING folder:

    python C:\\bos-work\\update\\bos\\tools\\apply_update.py --to C:\\bos-work\\bos            (look only)
    python C:\\bos-work\\update\\bos\\tools\\apply_update.py --to C:\\bos-work\\bos --apply    (copy)

What it does
  * Compares every file of the new package with your folder: NEW (not in your folder), CHANGED, SAME.
  * Never touches your private or local files: backend/.env, env.local.sh, infra/gcp/env.sh, .venv, .git,
    database dumps, caches.
  * Before it overwrites a CHANGED file, it copies your version to _update_backup_<date>/ inside your folder,
    keeping its path. Nothing is deleted.
  * Writes UPDATE_REPORT.txt in your folder with every file it added or replaced.
Uses only Python's standard library, so it runs before setup.
"""
from __future__ import annotations

import argparse
import filecmp
import hashlib
import shutil
import sys
from datetime import datetime
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
NEVER = {"backend/.env", "env.local.sh", "infra/gcp/env.sh", "sentence_results.json", "backend/sentence_results.json"}
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", ".ruff_cache", "node_modules", ".dart_tool", "build"}


def files(root: Path):
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if any(part in SKIP_DIRS or part.startswith("_update_backup_") for part in rel.parts):
            continue
        if p.is_file() and rel.as_posix() not in NEVER and not p.name.endswith((".pyc", ".pyo")):
            yield rel


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:12]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--to", required=True, help="your existing BOS folder (the one with bos.py and backend/.env)")
    ap.add_argument("--apply", action="store_true", help="copy the files (without it, only show what would change)")
    a = ap.parse_args()
    dst = Path(a.to).resolve()
    if not (dst / "bos.py").exists() or not (dst / "backend").is_dir():
        print(f"FAIL  {dst} does not look like a BOS folder (no bos.py or backend folder).")
        print("      How to fix: pass the folder that holds bos.py, for example --to C:\\bos-work\\bos")
        return 1
    if dst == SRC:
        print("FAIL  --to points at the new package itself. Point it at your existing BOS folder.")
        return 1
    new, changed, same = [], [], 0
    for rel in files(SRC):
        t = dst / rel
        if not t.exists():
            new.append(rel)
        elif filecmp.cmp(SRC / rel, t, shallow=False):
            same += 1
        else:
            changed.append(rel)
    print(f"New package:  {SRC}\nYour folder:  {dst}\n")
    print(f"{len(new)} new file(s), {len(changed)} changed file(s), {same} already the same.\n")
    for tag, group in (("NEW    ", new), ("CHANGED", changed)):
        for rel in group:
            print(f"  {tag}  {rel.as_posix()}")
    kept = [r for r in sorted(NEVER) if (dst / r).exists()]
    if kept:
        print("\nKept as they are (yours, never copied): " + ", ".join(kept))
    if not a.apply:
        print("\nNothing was changed. Run again with --apply to copy these files.")
        return 0
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    backup = dst / f"_update_backup_{stamp}"
    lines = [f"BOS update applied {datetime.now():%Y-%m-%d %H:%M} from {SRC}", ""]
    for rel in changed:
        b = backup / rel
        b.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(dst / rel, b)
        lines.append(f"CHANGED  {rel.as_posix()}  (yours {sha(dst / rel)} kept in {backup.name})")
    for rel in new + changed:
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SRC / rel, dst / rel)
    lines += [f"NEW      {rel.as_posix()}" for rel in new]
    (dst / "UPDATE_REPORT.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nPASS  Copied {len(new)} new and {len(changed)} changed file(s).")
    if changed:
        print(f"      Your previous versions are in {backup}")
    print("      The list is in UPDATE_REPORT.txt. Next: python bos.py setup, then python bos.py test")
    return 0


if __name__ == "__main__":
    sys.exit(main())
