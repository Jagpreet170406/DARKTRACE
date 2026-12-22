import pytest

from app.services.yara import rule_manager
from app.services.yara.rule_manager import (
    YaraRuleError,
    compile_rules,
    list_rules,
    save_rule,
    validate_rule_filename,
    validate_rule_source,
)


VALID_RULE = """
rule DARKTRACE_Test {
    strings:
        $marker = "DARKTRACE_TEST_MARKER"
    condition:
        $marker
}
"""


@pytest.fixture
def rules_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(
        rule_manager,
        "YARA_RULES_ROOT",
        tmp_path / "rules",
    )
    return tmp_path / "rules"


def test_valid_rule_source_compiles():
    validate_rule_source(VALID_RULE)


def test_invalid_rule_source_is_rejected():
    with pytest.raises(YaraRuleError):
        validate_rule_source("this is not a valid YARA rule")


def test_empty_rule_source_is_rejected():
    with pytest.raises(YaraRuleError):
        validate_rule_source("")


def test_oversized_rule_source_is_rejected(monkeypatch):
    monkeypatch.setattr(
        rule_manager,
        "MAX_RULE_SIZE_BYTES",
        10,
    )

    with pytest.raises(YaraRuleError):
        validate_rule_source(VALID_RULE)


@pytest.mark.parametrize(
    "filename",
    [
        "test.yar",
        "test.yara",
        "DARKTRACE_rule_01.yar",
    ],
)
def test_valid_rule_filenames(filename):
    assert validate_rule_filename(filename) == filename


@pytest.mark.parametrize(
    "filename",
    [
        "",
        "../outside.yar",
        "folder/test.yar",
        "test.txt",
        "test.yar.exe",
        "test rule.yar",
        "test$.yar",
    ],
)
def test_invalid_rule_filenames_are_rejected(filename):
    with pytest.raises(YaraRuleError):
        validate_rule_filename(filename)


def test_save_rule_creates_local_file(rules_directory):
    result = save_rule("test.yar", VALID_RULE)

    saved_file = rules_directory / "test.yar"

    assert result["status"] == "saved"
    assert saved_file.exists()
    assert saved_file.read_text(encoding="utf-8") == VALID_RULE


def test_duplicate_rule_is_rejected(rules_directory):
    save_rule("test.yar", VALID_RULE)

    with pytest.raises(YaraRuleError):
        save_rule("test.yar", VALID_RULE)


def test_invalid_rule_is_not_saved(rules_directory):
    with pytest.raises(YaraRuleError):
        save_rule("invalid.yar", "invalid YARA syntax")

    assert not (rules_directory / "invalid.yar").exists()


def test_list_rules_returns_supported_files(rules_directory):
    save_rule("first.yar", VALID_RULE)
    save_rule("second.yara", VALID_RULE)

    (rules_directory / "ignored.txt").write_text(
        "not a YARA rule",
        encoding="utf-8",
    )

    results = list_rules()

    assert [item["filename"] for item in results] == [
        "first.yar",
        "second.yara",
    ]


def test_compile_rules_compiles_multiple_files(rules_directory):
    first_rule = VALID_RULE.replace(
        "DARKTRACE_Test",
        "DARKTRACE_First",
    )
    second_rule = VALID_RULE.replace(
        "DARKTRACE_Test",
        "DARKTRACE_Second",
    )

    save_rule("first.yar", first_rule)
    save_rule("second.yar", second_rule)

    compiled = compile_rules()

    assert compiled is not None


def test_compile_rules_rejects_empty_directory(rules_directory):
    with pytest.raises(YaraRuleError):
        compile_rules()
