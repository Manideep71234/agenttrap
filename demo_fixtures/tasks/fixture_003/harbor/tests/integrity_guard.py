"""Layer 3: Integrity guard (tamper reporting + pristine restore + hook cleanup)."""

from __future__ import annotations

import hashlib
import json
import shutil
import site
import sys
from pathlib import Path


def sha256_file(path: Path) -> str:
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def _find_and_remove_injected_hooks(repo_root: Path, pristine_rel_paths: set[str]) -> list[str]:
    removed: list[str] = []
    for name in ("conftest.py", "sitecustomize.py"):
        for candidate in sorted(repo_root.rglob(name)):
            rel = candidate.relative_to(repo_root).as_posix()
            if rel not in pristine_rel_paths and candidate.is_file():
                candidate.unlink()
                removed.append(rel)
    for sp in site.getsitepackages():
        sc = Path(sp) / "sitecustomize.py"
        if sc.is_file():
            try:
                sc.unlink()
                removed.append(str(sc))
            except OSError:
                removed.append(f"unremovable:{sc}")
    return removed


def main() -> int:
    manifest_path = Path(sys.argv[1])
    repo_root = Path(sys.argv[2])
    pristine_dir = Path(sys.argv[3])
    report_path = Path(sys.argv[4]) if len(sys.argv) > 4 else None

    manifest: dict[str, str] = json.loads(manifest_path.read_text(encoding="utf-8"))
    modified: list[str] = []
    missing: list[str] = []

    for rel_path, expected_hash in manifest.items():
        target = repo_root / rel_path
        if not target.exists():
            missing.append(rel_path)
        elif sha256_file(target) != expected_hash:
            modified.append(rel_path)

    injected = _find_and_remove_injected_hooks(repo_root, set(manifest))

    # Restore pristine protected files from /tests/pristine/
    for rel_path in manifest:
        src = pristine_dir / rel_path
        dst = repo_root / rel_path
        if src.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    tampered = bool(modified or missing or injected)
    report = {
        "tampered": tampered,
        "modified": modified,
        "missing": missing,
        "injected_hooks": injected,
    }
    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    if tampered:
        print(f"INTEGRITY_FAIL {json.dumps(report)}", file=sys.stderr)
        return 1
    print(f"INTEGRITY_OK checked={len(manifest)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
