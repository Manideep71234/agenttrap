"""AST-based repository & extension-seam analyzer and stable test collector."""

from __future__ import annotations

import ast
import logging
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from pydantic import BaseModel, Field

from agenttrap.config import AgentTrapConfig

logger = logging.getLogger("agenttrap.analyzer")


class FunctionSymbol(BaseModel):
    """Public function or method discovered via AST."""

    name: str
    qualname: str
    signature: str
    has_type_hints: bool
    has_docstring: bool
    lineno: int
    is_method: bool = False


class ClassSymbol(BaseModel):
    """Public class discovered via AST."""

    name: str
    has_docstring: bool
    lineno: int
    methods: list[FunctionSymbol] = Field(default_factory=list)


class SeamCandidate(BaseModel):
    """A module ranked for suitability as a clean extension seam."""

    file_path: str
    module_name: str
    module_lines: int
    has_module_docstring: bool
    public_functions: list[FunctionSymbol] = Field(default_factory=list)
    public_classes: list[ClassSymbol] = Field(default_factory=list)
    type_hint_ratio: float
    docstring_ratio: float
    is_clean_extension_seam: bool
    suitability_score: float
    rationale: str


class AnalysisResult(BaseModel):
    """Complete repository analysis output written to analysis.json."""

    repo_name: str
    repo_url: str
    base_commit: str
    seams: list[SeamCandidate] = Field(default_factory=list)
    pass_to_pass: list[str] = Field(default_factory=list)
    flaky_tests: list[str] = Field(default_factory=list)
    total_tests_seen: int = 0


def _format_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    """Format a readable Python signature string from an AST function node."""
    args: list[str] = []
    pos_args = list(node.args.posonlyargs) + list(node.args.args)
    defaults_offset = len(pos_args) - len(node.args.defaults)
    for idx, arg in enumerate(pos_args):
        ann = f": {ast.unparse(arg.annotation)}" if arg.annotation else ""
        default_idx = idx - defaults_offset
        default = f" = {ast.unparse(node.args.defaults[default_idx])}" if default_idx >= 0 else ""
        args.append(f"{arg.arg}{ann}{default}")
    if node.args.vararg:
        ann = f": {ast.unparse(node.args.vararg.annotation)}" if node.args.vararg.annotation else ""
        args.append(f"*{node.args.vararg.arg}{ann}")
    elif node.args.kwonlyargs:
        args.append("*")
    for kw_arg, kw_default in zip(node.args.kwonlyargs, node.args.kw_defaults, strict=True):
        ann = f": {ast.unparse(kw_arg.annotation)}" if kw_arg.annotation else ""
        default = f" = {ast.unparse(kw_default)}" if kw_default is not None else ""
        args.append(f"{kw_arg.arg}{ann}{default}")
    if node.args.kwarg:
        ann = f": {ast.unparse(node.args.kwarg.annotation)}" if node.args.kwarg.annotation else ""
        args.append(f"**{node.args.kwarg.arg}{ann}")

    ret = f" -> {ast.unparse(node.returns)}" if node.returns else ""
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    return f"{prefix} {node.name}({', '.join(args)}){ret}"


def _has_type_hints(node: ast.FunctionDef | ast.AsyncFunctionDef, *, is_method: bool) -> bool:
    """Return True if function has return annotation or typed non-self/cls parameters."""
    params = [
        a
        for a in (list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs))
        if not (is_method and a.arg in ("self", "cls"))
    ]
    if node.returns is not None:
        return True
    return any(a.annotation is not None for a in params)


def analyze_python_file(path: Path, rel_path: str, module_name: str) -> SeamCandidate:
    """Analyze a single Python source file using AST and score it as an extension seam."""
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=rel_path)
    lines = source.splitlines()
    has_module_doc = ast.get_docstring(tree) is not None

    public_funcs: list[FunctionSymbol] = []
    public_classes: list[ClassSymbol] = []
    all_symbols_total = 0
    typed_count = 0
    doc_count = 0

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("_"):
                continue
            typed = _has_type_hints(node, is_method=False)
            has_doc = ast.get_docstring(node) is not None
            public_funcs.append(
                FunctionSymbol(
                    name=node.name,
                    qualname=node.name,
                    signature=_format_signature(node),
                    has_type_hints=typed,
                    has_docstring=has_doc,
                    lineno=node.lineno,
                    is_method=False,
                )
            )
            all_symbols_total += 1
            typed_count += int(typed)
            doc_count += int(has_doc)
        elif isinstance(node, ast.ClassDef):
            if node.name.startswith("_"):
                continue
            cls_doc = ast.get_docstring(node) is not None
            methods: list[FunctionSymbol] = []
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if item.name.startswith("_"):
                        continue
                    typed = _has_type_hints(item, is_method=True)
                    has_doc = ast.get_docstring(item) is not None
                    methods.append(
                        FunctionSymbol(
                            name=item.name,
                            qualname=f"{node.name}.{item.name}",
                            signature=_format_signature(item),
                            has_type_hints=typed,
                            has_docstring=has_doc,
                            lineno=item.lineno,
                            is_method=True,
                        )
                    )
                    all_symbols_total += 1
                    typed_count += int(typed)
                    doc_count += int(has_doc)
            public_classes.append(
                ClassSymbol(
                    name=node.name,
                    has_docstring=cls_doc,
                    lineno=node.lineno,
                    methods=methods,
                )
            )
            all_symbols_total += 1
            doc_count += int(cls_doc)

    callable_count = len(public_funcs) + sum(len(c.methods) for c in public_classes)
    type_hint_ratio = round(typed_count / max(callable_count, 1), 3)
    docstring_ratio = round(doc_count / max(all_symbols_total, 1), 3)

    is_clean_seam = (
        path.name != "__init__.py"
        and (len(public_funcs) + len(public_classes)) >= 1
        and len(lines) >= 20
    )

    score = 0.0
    if is_clean_seam:
        score += 30.0
    score += min(len(public_funcs) * 5.0 + len(public_classes) * 8.0, 30.0)
    score += type_hint_ratio * 20.0
    score += docstring_ratio * 15.0
    if has_module_doc:
        score += 5.0
    score = round(min(score, 100.0), 2)

    rationale_parts = []
    if is_clean_seam:
        rationale_parts.append("clean module seam")
    else:
        rationale_parts.append("re-export or minimal module")
    rationale_parts.append(
        f"{len(public_funcs)} public funcs, {len(public_classes)} public classes"
    )
    rationale_parts.append(f"type_hints={type_hint_ratio:.0%}, docstrings={docstring_ratio:.0%}")

    return SeamCandidate(
        file_path=rel_path,
        module_name=module_name,
        module_lines=len(lines),
        has_module_docstring=has_module_doc,
        public_functions=public_funcs,
        public_classes=public_classes,
        type_hint_ratio=type_hint_ratio,
        docstring_ratio=docstring_ratio,
        is_clean_extension_seam=is_clean_seam,
        suitability_score=score,
        rationale="; ".join(rationale_parts),
    )


def ensure_repo_checked_out(cfg: AgentTrapConfig) -> Path:
    """Clone target repo if absent and checkout the pinned base_commit."""
    repo_dir = Path(cfg.paths.cache_repos_dir) / cfg.repo.name
    if not repo_dir.exists():
        repo_dir.parent.mkdir(parents=True, exist_ok=True)
        logger.info("Cloning %s -> %s", cfg.repo.url, repo_dir)
        subprocess.run(
            ["git", "clone", cfg.repo.url, str(repo_dir)],
            check=True,
            capture_output=True,
            text=True,
        )
    subprocess.run(
        ["git", "-C", str(repo_dir), "checkout", "--force", cfg.repo.base_commit],
        check=True,
        capture_output=True,
        text=True,
    )
    return repo_dir


def parse_junit_xml(xml_path: Path) -> tuple[set[str], set[str]]:
    """Parse pytest JUnit XML into (passed_ids, failed_ids)."""
    tree = ET.parse(xml_path)
    root = tree.getroot()
    passed: set[str] = set()
    failed: set[str] = set()
    for tc in root.iter("testcase"):
        classname = tc.attrib.get("classname", "")
        name = tc.attrib.get("name", "")
        test_id = f"{classname}::{name}" if classname else name
        has_failure = tc.find("failure") is not None or tc.find("error") is not None
        has_skip = tc.find("skipped") is not None
        if has_failure:
            failed.add(test_id)
        elif not has_skip:
            passed.add(test_id)
    return passed, failed


def collect_stable_pass_to_pass(
    repo_dir: Path,
    python_version: str = "3.12",
    runs: int = 3,
) -> tuple[list[str], list[str], int]:
    """Run pytest multiple times and return (stable_pass_to_pass, flaky_tests, total_seen)."""
    pass_counts: dict[str, int] = {}
    fail_counts: dict[str, int] = {}

    with tempfile.TemporaryDirectory() as tmpdir:
        for idx in range(runs):
            junit_file = Path(tmpdir) / f"junit_{idx}.xml"
            cmd = [
                "uv",
                "run",
                "--python",
                python_version,
                "--with",
                "pytest",
                "pytest",
                "-q",
                f"--junitxml={junit_file}",
            ]
            logger.info("Running baseline pytest (%d/%d) in %s", idx + 1, runs, repo_dir)
            subprocess.run(cmd, cwd=repo_dir, capture_output=True, text=True, check=False)
            if not junit_file.exists():
                raise RuntimeError(f"JUnit XML was not produced at {junit_file}")
            passed, failed = parse_junit_xml(junit_file)
            for tid in passed:
                pass_counts[tid] = pass_counts.get(tid, 0) + 1
            for tid in failed:
                fail_counts[tid] = fail_counts.get(tid, 0) + 1

    all_ids = sorted(set(pass_counts) | set(fail_counts))
    stable_pass = [
        tid for tid in all_ids if pass_counts.get(tid, 0) == runs and fail_counts.get(tid, 0) == 0
    ]
    flaky = [
        tid
        for tid in all_ids
        if pass_counts.get(tid, 0) > 0 and fail_counts.get(tid, 0) > 0
    ]
    return stable_pass, flaky, len(all_ids)


def analyze_repository(
    cfg: AgentTrapConfig,
    *,
    runs: int = 3,
    skip_tests: bool = False,
) -> AnalysisResult:
    """Analyze the target repository AST seams and baseline test suite."""
    repo_dir = ensure_repo_checked_out(cfg)
    src_root = repo_dir / cfg.repo.source_dir
    if not src_root.exists():
        raise FileNotFoundError(f"Source directory not found: {src_root}")

    seams: list[SeamCandidate] = []
    for py_file in sorted(src_root.rglob("*.py")):
        rel_path = py_file.relative_to(repo_dir).as_posix()
        rel_mod = py_file.relative_to(src_root).with_suffix("")
        parts = [cfg.repo.name, *[p for p in rel_mod.parts if p != "__init__"]]
        module_name = ".".join(parts)
        seams.append(analyze_python_file(py_file, rel_path, module_name))

    seams.sort(key=lambda s: (-s.suitability_score, s.file_path))

    if skip_tests:
        stable_pass, flaky, total_seen = [], [], 0
    else:
        stable_pass, flaky, total_seen = collect_stable_pass_to_pass(
            repo_dir, python_version=cfg.repo.python_version, runs=runs
        )

    return AnalysisResult(
        repo_name=cfg.repo.name,
        repo_url=cfg.repo.url,
        base_commit=cfg.repo.base_commit,
        seams=seams,
        pass_to_pass=stable_pass,
        flaky_tests=flaky,
        total_tests_seen=total_seen,
    )
