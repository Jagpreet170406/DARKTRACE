from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from app.services.macb.csv_parser import MACBCSVRow


FindingSeverity = Literal["info", "review"]


@dataclass(frozen=True)
class MACBFinding:
    """An explainable MACB investigation finding."""

    category: str
    severity: FindingSeverity
    title: str
    description: str
    source_row_number: int
    affected_fields: tuple[str, ...]
    time_difference_seconds: float | None = None


TIMESTAMP_FIELDS = (
    ("modified_time", "Modified Time"),
    ("change_time", "Change Time"),
    ("access_time", "Access Time"),
    ("created_time", "Created Time"),
)


def _seconds_between(first: datetime, second: datetime) -> float:
    """Return the absolute difference between two timestamps."""

    return abs((first - second).total_seconds())


def analyze_macb_row(
    row: MACBCSVRow,
    divergence_threshold_seconds: int = 86400,
    consistency_tolerance_seconds: int = 2,
) -> list[MACBFinding]:
    """
    Identify explainable MACB timestamp irregularities.

    Review severity is reserved for a specific pattern:
    Change Time differs significantly from Modified, Access,
    and Created Time, while those three timestamps agree
    within the configured consistency tolerance.

    Other timestamp differences remain informational.

    Findings are investigative leads, not proof of timestomping.
    Missing timestamps and locations are informational only.
    """

    if (
        isinstance(divergence_threshold_seconds, bool)
        or not isinstance(divergence_threshold_seconds, int)
        or divergence_threshold_seconds < 0
    ):
        raise ValueError(
            "Divergence threshold must be a non-negative integer."
        )

    if (
        isinstance(consistency_tolerance_seconds, bool)
        or not isinstance(consistency_tolerance_seconds, int)
        or consistency_tolerance_seconds < 0
    ):
        raise ValueError(
            "Consistency tolerance must be a non-negative integer."
        )

    findings: list[MACBFinding] = []

    timestamps = {
        attribute: getattr(row, attribute)
        for attribute, _ in TIMESTAMP_FIELDS
    }

    labels = {
        attribute: label
        for attribute, label in TIMESTAMP_FIELDS
    }

    missing_fields = tuple(
        labels[attribute]
        for attribute, timestamp in timestamps.items()
        if timestamp is None
    )

    if missing_fields:
        findings.append(
            MACBFinding(
                category="missing_timestamps",
                severity="info",
                title="Timestamp data unavailable",
                description=(
                    "The following timestamp fields are unavailable "
                    "in the source export: "
                    f"{', '.join(missing_fields)}. "
                    "Unavailable timestamps are not evidence of "
                    "tampering or malicious activity."
                ),
                source_row_number=row.row_number,
                affected_fields=missing_fields,
            )
        )

    available = {
        attribute: timestamp
        for attribute, timestamp in timestamps.items()
        if timestamp is not None
    }

    if len(available) >= 2:
        values = list(available.values())
        total_difference = (
            max(values) - min(values)
        ).total_seconds()

        if total_difference > 0:
            affected_fields = tuple(
                labels[attribute]
                for attribute in available
            )

            # Review only when Change Time is significantly
            # different from M/A/B, while M/A/B agree closely.
            supporting_fields = (
                "modified_time",
                "access_time",
                "created_time",
            )

            review_pattern = False
            change_difference: float | None = None

            if all(
                timestamps[field] is not None
                for field in (
                    "change_time",
                    *supporting_fields,
                )
            ):
                supporting_timestamps = [
                    timestamps[field]
                    for field in supporting_fields
                ]

                supporting_span = (
                    max(supporting_timestamps)
                    - min(supporting_timestamps)
                ).total_seconds()

                change_timestamp = timestamps["change_time"]

                change_differences = [
                    _seconds_between(
                        change_timestamp,
                        timestamp,
                    )
                    for timestamp in supporting_timestamps
                ]

                change_difference = max(change_differences)

                review_pattern = (
                    supporting_span <= consistency_tolerance_seconds
                    and change_difference >= divergence_threshold_seconds
                )

            if review_pattern:
                severity: FindingSeverity = "review"

                description = (
                    "Change Time differs from Modified, Access, "
                    "and Created Time by at least the configured "
                    f"threshold of {divergence_threshold_seconds} "
                    "seconds, while those three timestamps agree "
                    f"within {consistency_tolerance_seconds} seconds. "
                    "This pattern warrants investigation, but may "
                    "also have legitimate filesystem explanations. "
                    "It does not establish timestomping."
                )

                finding_difference = change_difference

                title = "Change Time divergence requires review"

            else:
                severity = "info"

                description = (
                    "Available MACB timestamps are not identical. "
                    f"The total difference is {total_difference:.0f} "
                    "seconds. Timestamp differences can result from "
                    "ordinary filesystem operations and metadata "
                    "updates. This observation alone does not "
                    "establish manipulation."
                )

                finding_difference = total_difference

                title = "Timestamp divergence detected"

            findings.append(
                MACBFinding(
                    category="timestamp_divergence",
                    severity=severity,
                    title=title,
                    description=description,
                    source_row_number=row.row_number,
                    affected_fields=affected_fields,
                    time_difference_seconds=finding_difference,
                )
            )

    if not row.location:
        findings.append(
            MACBFinding(
                category="missing_location",
                severity="info",
                title="Source location unavailable",
                description=(
                    "The Autopsy export does not contain a location "
                    "for this record. The original record is preserved, "
                    "but path-based correlation may not be possible."
                ),
                source_row_number=row.row_number,
                affected_fields=("Location",),
            )
        )

    return findings


def analyze_macb_records(
    rows: list[MACBCSVRow],
    divergence_threshold_seconds: int = 86400,
    consistency_tolerance_seconds: int = 2,
) -> list[MACBFinding]:
    """
    Analyze multiple Autopsy records without modifying source data.
    """

    if not isinstance(rows, list):
        raise ValueError("Rows must be supplied as a list.")

    findings: list[MACBFinding] = []

    for row in rows:
        findings.extend(
            analyze_macb_row(
                row,
                divergence_threshold_seconds=divergence_threshold_seconds,
                consistency_tolerance_seconds=consistency_tolerance_seconds,
            )
        )

    return findings

