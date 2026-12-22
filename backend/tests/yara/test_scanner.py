import pytest

from app.services.yara import scanner
from app.services.yara.rule_manager import YaraRuleError


class FakeInstance:
    offset = 10
    matched_length = 8


class FakeStringMatch:
    identifier = "$marker"
    instances = [FakeInstance()]


class FakeMatch:
    rule = "DARKTRACE_Test"
    namespace = "default"
    tags = ["test"]
    meta = {"severity": "low"}
    strings = [FakeStringMatch()]


class FakeRules:
    def __init__(self, matches=None, error=None):
        self.matches = matches if matches is not None else []
        self.error = error

    def match(self, **kwargs):
        if self.error:
            raise self.error
        return self.matches


@pytest.fixture
def test_file(tmp_path):
    path = tmp_path / "synthetic.txt"
    path.write_bytes(b"Synthetic DARKTRACE test content")
    return path


def test_scan_returns_match_details(test_file, monkeypatch):
    monkeypatch.setattr(
        scanner,
        "compile_rules",
        lambda: FakeRules([FakeMatch()]),
    )

    result = scanner.scan_file(test_file)

    assert result["status"] == "success"
    assert result["scan_result"] == "match"
    assert result["match_count"] == 1

    match = result["matches"][0]

    assert match["rule"] == "DARKTRACE_Test"
    assert match["namespace"] == "default"
    assert match["tags"] == ["test"]
    assert match["metadata"]["severity"] == "low"
    assert match["matched_strings"] == [
        {
            "identifier": "$marker",
            "offset": 10,
            "length": 8,
        }
    ]


def test_scan_without_matches_returns_no_match(test_file, monkeypatch):
    monkeypatch.setattr(
        scanner,
        "compile_rules",
        lambda: FakeRules([]),
    )

    result = scanner.scan_file(test_file)

    assert result["status"] == "success"
    assert result["scan_result"] == "no_match"
    assert result["match_count"] == 0
    assert result["matches"] == []


def test_missing_file_returns_error(tmp_path):
    result = scanner.scan_file(tmp_path / "missing.txt")

    assert result["status"] == "error"
    assert result["error"] == "File does not exist or is not a regular file."


def test_invalid_timeout_is_rejected(test_file):
    with pytest.raises(ValueError):
        scanner.scan_file(test_file, timeout=0)


def test_rule_compilation_failure_returns_error(test_file, monkeypatch):
    def fail_compile():
        raise YaraRuleError("Synthetic compilation failure")

    monkeypatch.setattr(
        scanner,
        "compile_rules",
        fail_compile,
    )

    result = scanner.scan_file(test_file)

    assert result["status"] == "error"
    assert result["error"] == "Local YARA rules could not be compiled."


def test_yara_timeout_returns_error(test_file, monkeypatch):
    def timeout_match(**kwargs):
        raise scanner.yara.TimeoutError("Synthetic timeout")

    monkeypatch.setattr(
        scanner,
        "compile_rules",
        lambda: FakeRules(error=scanner.yara.TimeoutError("Synthetic timeout")),
    )

    result = scanner.scan_file(test_file)

    assert result["status"] == "error"
    assert result["error"] == "YARA scan exceeded the allowed time."


def test_scan_result_does_not_include_file_content(test_file, monkeypatch):
    monkeypatch.setattr(
        scanner,
        "compile_rules",
        lambda: FakeRules([FakeMatch()]),
    )

    result = scanner.scan_file(test_file)

    assert "Synthetic DARKTRACE test content" not in str(result)
