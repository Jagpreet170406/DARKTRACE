from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path


class RegistryParseError(ValueError):
    """Raised when a Windows Registry export cannot be parsed."""


@dataclass
class RegistryValue:
    name: str | None
    value_type: str
    data: str | int | bytes | None
    raw_data: str
    line_number: int
    deleted: bool = False


@dataclass
class RegistryKey:
    path: str
    line_number: int
    deleted: bool = False
    values: list[RegistryValue] = field(default_factory=list)


@dataclass
class RegistryDocument:
    header: str
    encoding: str
    keys: list[RegistryKey] = field(default_factory=list)


_VALUE_PATTERN = re.compile(
    r'^(?P<name>@|"(?:\\.|[^"\\])*")=(?P<data>.*)$'
)

_DWORD_PATTERN = re.compile(r'^dword:([0-9a-fA-F]{8})$', re.IGNORECASE)

_HEX_PATTERN = re.compile(
    r'^hex(?:\(([0-9a-fA-F]+)\))?:(.*)$',
    re.IGNORECASE,
)

_TYPE_NAMES = {
    "0": "REG_NONE",
    "1": "REG_SZ",
    "2": "REG_EXPAND_SZ",
    "3": "REG_BINARY",
    "4": "REG_DWORD",
    "5": "REG_DWORD_BIG_ENDIAN",
    "6": "REG_LINK",
    "7": "REG_MULTI_SZ",
    "8": "REG_RESOURCE_LIST",
    "9": "REG_FULL_RESOURCE_DESCRIPTOR",
    "a": "REG_RESOURCE_REQUIREMENTS_LIST",
    "b": "REG_QWORD",
}


def _decode_file(raw: bytes) -> tuple[str, str]:
    """Decode a Registry export without silently replacing invalid bytes."""

    if raw.startswith(b"\xff\xfe"):
        return raw[2:].decode("utf-16-le"), "utf-16-le"

    if raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16"), "utf-16-be"

    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig"), "utf-8-sig"

    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        try:
            return raw.decode("cp1252"), "cp1252"
        except UnicodeDecodeError as exc:
            raise RegistryParseError(
                "Registry export has an unsupported text encoding."
            ) from exc


def _logical_lines(text: str):
    """Join continued hexadecimal value lines."""

    physical_lines = text.splitlines()
    index = 0

    while index < len(physical_lines):
        start_line = index + 1
        current = physical_lines[index].rstrip()
        index += 1

        is_hex_value = re.match(
            r'^(?:@|"(?:\\.|[^"\\])*")=hex(?:\([0-9a-fA-F]+\))?:',
            current.strip(),
            re.IGNORECASE,
        )

        while is_hex_value and current.endswith("\\"):
            current = current[:-1]

            if index >= len(physical_lines):
                raise RegistryParseError(
                    f"Line {start_line}: incomplete continued value."
                )

            current += physical_lines[index].strip()
            index += 1

        yield start_line, current.strip()


def _parse_value_data(
    raw_data: str,
    line_number: int,
) -> tuple[str, str | int | bytes | None, bool]:

    if raw_data == "-":
        return "DELETED", None, True

    if raw_data.startswith('"'):
        try:
            value = json.loads(raw_data)
        except (json.JSONDecodeError, TypeError) as exc:
            raise RegistryParseError(
                f"Line {line_number}: invalid quoted string value."
            ) from exc

        if not isinstance(value, str):
            raise RegistryParseError(
                f"Line {line_number}: expected a string value."
            )

        return "REG_SZ", value, False

    dword_match = _DWORD_PATTERN.fullmatch(raw_data)

    if dword_match:
        return "REG_DWORD", int(dword_match.group(1), 16), False

    hex_match = _HEX_PATTERN.fullmatch(raw_data)

    if hex_match:
        type_code = (hex_match.group(1) or "3").lower()
        type_name = _TYPE_NAMES.get(
            type_code,
            f"REG_TYPE_{type_code.upper()}",
        )

        payload = hex_match.group(2).strip()

        if not payload:
            return type_name, b"", False

        parts = [part.strip() for part in payload.split(",")]

        # A trailing comma is permitted in Registry exports.
        if parts and parts[-1] == "":
            parts.pop()

        if any(not re.fullmatch(r"[0-9a-fA-F]{2}", part) for part in parts):
            raise RegistryParseError(
                f"Line {line_number}: invalid hexadecimal byte sequence."
            )

        try:
            data = bytes(int(part, 16) for part in parts)
        except ValueError as exc:
            raise RegistryParseError(
                f"Line {line_number}: invalid hexadecimal data."
            ) from exc

        return type_name, data, False

    raise RegistryParseError(
        f"Line {line_number}: unsupported or malformed Registry value."
    )


def parse_reg_text(text: str, encoding: str = "text") -> RegistryDocument:
    """Parse Windows Registry Editor .reg export text."""

    if not isinstance(text, str):
        raise TypeError("Registry input must be text.")

    if not text.strip():
        raise RegistryParseError("Registry export is empty.")

    lines = list(_logical_lines(text))

    header = None

    for _, line in lines:
        if not line or line.startswith(";"):
            continue

        if line in (
            "Windows Registry Editor Version 5.00",
            "REGEDIT4",
        ):
            header = line
            break

        raise RegistryParseError(
            "Missing or unsupported Windows Registry export header."
        )

    if header is None:
        raise RegistryParseError(
            "Missing Windows Registry export header."
        )

    document = RegistryDocument(
        header=header,
        encoding=encoding,
    )

    current_key = None

    for line_number, line in lines:
        if not line or line.startswith(";") or line == header:
            continue

        if line.startswith("[") and line.endswith("]"):
            key_path = line[1:-1].strip()

            if not key_path:
                raise RegistryParseError(
                    f"Line {line_number}: empty Registry key path."
                )

            deleted = key_path.startswith("-")

            if deleted:
                key_path = key_path[1:].strip()

            if not key_path:
                raise RegistryParseError(
                    f"Line {line_number}: invalid deleted Registry key."
                )

            current_key = RegistryKey(
                path=key_path,
                line_number=line_number,
                deleted=deleted,
            )

            document.keys.append(current_key)
            continue

        if line.startswith("[") or line.endswith("]"):
            raise RegistryParseError(
                f"Line {line_number}: malformed Registry key declaration."
            )

        if current_key is None:
            raise RegistryParseError(
                f"Line {line_number}: Registry value appears before a key."
            )

        match = _VALUE_PATTERN.fullmatch(line)

        if not match:
            raise RegistryParseError(
                f"Line {line_number}: malformed Registry value declaration."
            )

        raw_name = match.group("name")
        raw_data = match.group("data").strip()

        if raw_name == "@":
            name = None
        else:
            try:
                name = json.loads(raw_name)
            except json.JSONDecodeError as exc:
                raise RegistryParseError(
                    f"Line {line_number}: invalid Registry value name."
                ) from exc

        value_type, data, deleted = _parse_value_data(
            raw_data,
            line_number,
        )

        current_key.values.append(
            RegistryValue(
                name=name,
                value_type=value_type,
                data=data,
                raw_data=raw_data,
                line_number=line_number,
                deleted=deleted,
            )
        )

    if not document.keys:
        raise RegistryParseError(
            "Registry export contains no Registry keys."
        )

    return document


def parse_reg_file(file_path: str | Path) -> RegistryDocument:
    """Read and parse a Windows .reg file."""

    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"Registry export not found: {path}")

    if not path.is_file():
        raise RegistryParseError("Registry input must be a file.")

    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise RegistryParseError(
            f"Unable to read Registry export: {exc}"
        ) from exc

    if not raw:
        raise RegistryParseError("Registry export is empty.")

    try:
        text, encoding = _decode_file(raw)
    except UnicodeDecodeError as exc:
        raise RegistryParseError(
            "Registry export contains invalid encoded text."
        ) from exc

    return parse_reg_text(text, encoding=encoding)

