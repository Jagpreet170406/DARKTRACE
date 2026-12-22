
import re
from pathlib import Path

import yara

from app.core.config import DATA_ROOT


YARA_RULES_ROOT = DATA_ROOT / "yara" / "rules"

ALLOWED_RULE_EXTENSIONS = {".yar", ".yara"}
MAX_RULE_SIZE_BYTES = 1024 * 1024  # 1 MiB

FILENAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


class YaraRuleError(ValueError):
    """Raised when a YARA rule cannot be accepted or compiled."""


def ensure_rules_directory() -> Path:
    """Create and return the local YARA rules directory."""

    YARA_RULES_ROOT.mkdir(parents=True, exist_ok=True)
    return YARA_RULES_ROOT


def validate_rule_filename(filename: str) -> str:
    """Validate a rule filename and return its safe filename."""

    if not filename or Path(filename).name != filename:
        raise YaraRuleError("Invalid rule filename.")

    if not FILENAME_PATTERN.fullmatch(filename):
        raise YaraRuleError("Rule filename contains unsupported characters.")

    if Path(filename).suffix.lower() not in ALLOWED_RULE_EXTENSIONS:
        raise YaraRuleError("Only .yar and .yara rule files are supported.")

    return filename


def validate_rule_source(source: str) -> None:
    """Compile rule source to check its syntax without saving it."""

    if not isinstance(source, str) or not source.strip():
        raise YaraRuleError("YARA rule content cannot be empty.")

    encoded = source.encode("utf-8")

    if len(encoded) > MAX_RULE_SIZE_BYTES:
        raise YaraRuleError("YARA rule exceeds the maximum size of 1 MiB.")

    try:
        yara.compile(
            source=source,
            error_on_warning=True,
        )
    except yara.Error as exc:
        raise YaraRuleError(f"Invalid YARA rule: {exc}") from exc


def save_rule(filename: str, source: str) -> dict:
    """Validate and save a YARA rule locally."""

    safe_filename = validate_rule_filename(filename)
    validate_rule_source(source)

    rules_directory = ensure_rules_directory()
    destination = rules_directory / safe_filename

    if destination.exists():
        raise YaraRuleError("A rule with this filename already exists.")

    temporary_path = destination.with_name(
        f".{destination.name}.tmp"
    )

    try:
        with temporary_path.open("x", encoding="utf-8", newline="\n") as rule_file:
            rule_file.write(source)

        temporary_path.replace(destination)

    except FileExistsError as exc:
        raise YaraRuleError("A temporary rule file already exists.") from exc

    except OSError as exc:
        raise YaraRuleError("Unable to save the YARA rule.") from exc

    finally:
        if temporary_path.exists():
            temporary_path.unlink()

    return {
        "filename": safe_filename,
        "size_bytes": destination.stat().st_size,
        "status": "saved",
    }


def list_rules() -> list[dict]:
    """List supported local YARA rule files."""

    rules_directory = ensure_rules_directory()
    results = []

    for path in sorted(rules_directory.iterdir()):
        if (
            path.is_file()
            and path.suffix.lower() in ALLOWED_RULE_EXTENSIONS
            and not path.is_symlink()
        ):
            results.append({
                "filename": path.name,
                "size_bytes": path.stat().st_size,
            })

    return results


def compile_rules():
    """Compile all supported local rule files."""

    rules_directory = ensure_rules_directory()

    rule_paths = [
        path
        for path in sorted(rules_directory.iterdir())
        if (
            path.is_file()
            and not path.is_symlink()
            and path.suffix.lower() in ALLOWED_RULE_EXTENSIONS
        )
    ]

    if not rule_paths:
        raise YaraRuleError("No YARA rules are currently available.")

    filepaths = {
        path.name: str(path)
        for path in rule_paths
    }

    try:
        return yara.compile(
            filepaths=filepaths,
            error_on_warning=True,
        )
    except yara.Error as exc:
        raise YaraRuleError(f"Unable to compile local YARA rules: {exc}") from exc
