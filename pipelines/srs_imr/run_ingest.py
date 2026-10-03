from __future__ import annotations

import argparse
from pathlib import Path

from backend.app.modules.srs_imr.normalizer import normalize_observation
from backend.app.modules.srs_imr.pdf_extractor import PdfExtractor
from backend.app.modules.srs_imr.parser import SrsImrParser
from backend.app.modules.srs_imr.repository import ObservationRepository
from backend.app.modules.srs_imr.schemas import SourceDocument
from backend.app.modules.srs_imr.service import SrsImrIngestionService
from backend.app.modules.srs_imr.validator import validate_observations


METRIC_NAME = "Infant Mortality Rate"
SOURCE_RELEASE_VERSION = "SRS_STAT_2024"
SOURCE_URL = "https://censusindia.gov.in/nada/index.php/catalog/47152"
SOURCE_TITLE = "SAMPLE REGISTRATION SYSTEM (SRS)-STATISTICAL REPORT 2024"


def main(argv: list[str] | None = None) -> int:
    """Run the SRS IMR pipeline through validation and read-only DB checks."""
    argument_parser = argparse.ArgumentParser(description=__doc__)
    argument_parser.add_argument(
        "--persist",
        action="store_true",
        help="Persist observations after all dry-run checks pass.",
    )
    args = argument_parser.parse_args(argv)

    project_root = Path(__file__).resolve().parents[2]
    pdf_path = project_root / "data" / "raw" / "srs_imr" / "SRS_STAT_2024.pdf"
    source = SourceDocument(
        document_title=SOURCE_TITLE,
        source_url=SOURCE_URL,
        release_version=SOURCE_RELEASE_VERSION,
        fetch_status="local",
    )
    extracted = PdfExtractor().extract(source, str(pdf_path))
    parsed = SrsImrParser().parse(extracted)
    normalized = [normalize_observation(candidate) for candidate in parsed.observations]
    validations = validate_observations(normalized)
    validation_error_count = sum(len(validation.errors) for validation in validations)
    valid_observations = [
        observation
        for observation, validation in zip(normalized, validations, strict=True)
        if validation.is_valid
    ]
    database = ObservationRepository().inspect_dry_run(
        normalized,
        metric_name=METRIC_NAME,
        source_release_version=SOURCE_RELEASE_VERSION,
    )

    ready = (
        not parsed.parse_errors
        and len(parsed.observations) == 37
        and len(valid_observations) == 37
        and validation_error_count == 0
        and database.metric_match_count == 1
        and database.source_match_count == 1
        and len(normalized) == 37
        and database.resolved_geography_count == 37
        and not database.unresolved_geographies
        and database.duplicate_count == 0
    )

    print(f"Candidates: {len(parsed.observations)}")
    print(f"Valid: {len(valid_observations)}")
    print(f"Validation errors: {validation_error_count}")
    print(
        f"Metric resolution: {METRIC_NAME} -> {database.metric_id} "
        f"(matches: {database.metric_match_count})"
    )
    print(
        f"Source resolution: {SOURCE_RELEASE_VERSION} -> {database.source_id} "
        f"(matches: {database.source_match_count})"
    )
    print(
        "Geography resolution: "
        f"{database.resolved_geography_count}/{len(normalized)} observations"
    )
    print(
        "Unresolved geographies: "
        + (", ".join(database.unresolved_geographies) or "none")
    )
    print(f"Duplicate count: {database.duplicate_count}")
    if parsed.parse_errors:
        print("Parse errors: " + "; ".join(error.message for error in parsed.parse_errors))
    if len(valid_observations) != len(parsed.observations):
        print(f"Invalid count: {len(parsed.observations) - len(valid_observations)}")
    print(f"Final status: {'READY' if ready else 'NOT READY'}")
    if not ready:
        return 1
    if not args.persist:
        return 0

    persisted = SrsImrIngestionService(repository=ObservationRepository()).persist_validated(
        normalized,
        validations,
        source,
    )
    print(f"Persisted: {len(persisted)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
