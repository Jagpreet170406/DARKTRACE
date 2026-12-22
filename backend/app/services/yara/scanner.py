from pathlib import Path
from typing import Any

import yara

from app.services.yara.rule_manager import (
    YaraRuleError,
    compile_rules,
)


DEFAULT_SCAN_TIMEOUT_SECONDS = 30


def _serialise_match(match: Any) -> dict:
    """Convert a YARA match into a JSON-safe result."""

    matched_strings = []

    for string_match in match.strings:
        for instance in string_match.instances:
            matched_strings.append({
                "identifier": string_match.identifier,
                "offset": instance.offset,
                "length": instance.matched_length,
            })

    return {
        "rule": match.rule,
        "namespace": match.namespace,
        "tags": list(match.tags),
        "metadata": dict(match.meta),
        "matched_strings": matched_strings,
    }


def scan_file(
    file_path: str | Path,
    timeout: int = DEFAULT_SCAN_TIMEOUT_SECONDS,
) -> dict:
    """
    Scan one exported file against locally stored YARA rules.

    The file is opened read-only by the YARA engine.
    Matched evidence content is not returned.
    """

    path = Path(file_path)

    if not path.exists() or not path.is_file():
        return {
            "filename": path.name,
            "status": "error",
            "error": "File does not exist or is not a regular file.",
        }

    if path.is_symlink():
        return {
            "filename": path.name,
            "status": "error",
            "error": "Symbolic links are not supported.",
        }

    if timeout <= 0:
        raise ValueError("Scan timeout must be greater than zero.")

    try:
        rules = compile_rules()

        matches = rules.match(
            filepath=str(path),
            timeout=timeout,
        )

        serialised_matches = [
            _serialise_match(match)
            for match in matches
        ]

        return {
            "filename": path.name,
            "status": "success",
            "scan_result": (
                "match" if serialised_matches else "no_match"
            ),
            "match_count": len(serialised_matches),
            "matches": serialised_matches,
            "interpretation": (
                "YARA matches are investigative indicators, "
                "not proof that a file is malicious."
            ),
        }

    except YaraRuleError:
        return {
            "filename": path.name,
            "status": "error",
            "error": "Local YARA rules could not be compiled.",
        }

    except yara.TimeoutError:
        return {
            "filename": path.name,
            "status": "error",
            "error": "YARA scan exceeded the allowed time.",
        }

    except yara.Error:
        return {
            "filename": path.name,
            "status": "error",
            "error": "YARA could not scan this file.",
        }

    except OSError:
        return {
            "filename": path.name,
            "status": "error",
            "error": "Unable to access the file for scanning.",
        }
