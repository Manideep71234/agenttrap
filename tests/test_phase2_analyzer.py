"""Unit tests for Phase 2: AST seam analyzer and JUnit XML parser."""

from __future__ import annotations

from pathlib import Path

from agenttrap.analyzer import analyze_python_file, parse_junit_xml


def test_analyze_python_file_ranks_clean_seam(tmp_path: Path) -> None:
    sample = tmp_path / "sample_mod.py"
    sample.write_text(
        '''"""Sample module docstring."""

from __future__ import annotations


def public_helper(x: int, y: str = "a") -> str:
    """Convert x and y."""
    return f"{x}:{y}"


def _private_helper(z: int) -> int:
    return z + 1


class PublicSigner:
    """A public class."""

    def sign(self, value: bytes) -> bytes:
        """Sign bytes."""
        return value

    def _internal(self) -> None:
        pass
''',
        encoding="utf-8",
    )
    # Pad to >= 20 lines (already 25 lines)
    seam = analyze_python_file(sample, "src/pkg/sample_mod.py", "pkg.sample_mod")
    assert seam.is_clean_extension_seam is True
    assert seam.has_module_docstring is True
    assert len(seam.public_functions) == 1
    assert seam.public_functions[0].name == "public_helper"
    assert seam.public_functions[0].signature == "def public_helper(x: int, y: str = 'a') -> str"
    assert len(seam.public_classes) == 1
    assert seam.public_classes[0].name == "PublicSigner"
    assert len(seam.public_classes[0].methods) == 1
    assert seam.type_hint_ratio == 1.0
    assert seam.docstring_ratio == 1.0
    assert seam.suitability_score > 70.0


def test_parse_junit_xml_separates_pass_and_fail(tmp_path: Path) -> None:
    xml_file = tmp_path / "junit.xml"
    xml_file.write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="pytest" tests="3" failures="1" skipped="1">
    <testcase classname="tests.test_a" name="test_ok" time="0.01"/>
    <testcase classname="tests.test_a" name="test_bad" time="0.01">
      <failure message="boom">assert False</failure>
    </testcase>
    <testcase classname="tests.test_a" name="test_skip" time="0.00">
      <skipped message="skip"/>
    </testcase>
  </testsuite>
</testsuites>
""",
        encoding="utf-8",
    )
    passed, failed = parse_junit_xml(xml_file)
    assert passed == {"tests.test_a::test_ok"}
    assert failed == {"tests.test_a::test_bad"}
