"""The optional ``expectation`` block on a case (issue #182).

One block per case: where the expected values come from, how tightly they are
compared, and which tool versions move them. Optional, so no shipped
``case.yaml`` changes.
"""

import importlib.util
import sys
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from geocase.catalog.models import CaseMetadata, Expectation, Tolerance

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(
        f"{name}_expectation_under_test", _REPO_ROOT / "scripts" / f"{name}.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _payload(**overrides):
    payload = {
        "id": "expectation_case",
        "title": "Expectation case",
        "description": "d",
        "category": "vector",
        "format": "GeoJSON",
        "test_tier": "unit",
        "size_class": "tiny",
        "storage_class": "bundled",
        "redistributable": True,
        "loader_hint": "geopandas",
        "schema_version": "1.0",
        "status": "validated",
        "geometry_type": "Point",
        "crs": "EPSG:4326",
        "files": {"primary": "geometry.geojson"},
    }
    payload.update(overrides)
    return payload


def test_expectation_defaults_to_none():
    assert CaseMetadata(**_payload()).expectation is None


def test_expectation_parses_full_block():
    meta = CaseMetadata(
        **_payload(
            expectation={
                "basis": "invariant",
                "reference": "masked mean excludes NoData pixels",
                "tolerance": {"abs": 1.0e-6, "rel": 0},
                "version_dependence": None,
            }
        )
    )
    assert meta.expectation is not None
    assert meta.expectation.basis == "invariant"
    assert meta.expectation.tolerance == Tolerance(abs=1e-6, rel=0.0)
    assert meta.expectation.version_dependence is None


def test_expectation_tolerance_and_version_default():
    exp = Expectation(basis="standard", reference="OGC 06-103r4 section 6.1.2")
    assert exp.tolerance == Tolerance(abs=0.0, rel=0.0)
    assert exp.version_dependence is None


def test_unknown_basis_rejected():
    with pytest.raises(ValidationError):
        Expectation(basis="vibes", reference="x")  # type: ignore[arg-type]


@pytest.mark.parametrize("reference", ["", "   "])
def test_empty_reference_rejected(reference):
    with pytest.raises(ValidationError):
        Expectation(basis="reference", reference=reference)


@pytest.mark.parametrize("field", ["abs", "rel"])
def test_negative_tolerance_rejected(field):
    with pytest.raises(ValidationError):
        Tolerance(**{field: -1e-9})


def test_unknown_expectation_key_rejected():
    with pytest.raises(ValidationError):
        Expectation(basis="standard", reference="x", bogus=1)  # type: ignore[call-arg]


def _write_case(tmp_path: Path, expectation: dict) -> Path:
    case_dir = tmp_path / "expectation_case"
    case_dir.mkdir()
    (case_dir / "geometry.geojson").write_text("{}", encoding="utf-8")
    (case_dir / "case.yaml").write_text(
        yaml.safe_dump(_payload(expectation=expectation)), encoding="utf-8"
    )
    return case_dir / "case.yaml"


def test_validate_catalog_rejects_bad_blocks(tmp_path):
    validate_catalog = _load_script("validate_catalog")
    bad = {"basis": "nope", "reference": "", "tolerance": {"abs": -1}}
    path = _write_case(tmp_path, bad)
    index = tmp_path / "metadata" / "case-index.yaml"
    index.parent.mkdir()
    index.write_text(
        yaml.safe_dump(
            {
                "schema_version": "1.0",
                "cases": [{"path": "../expectation_case/case.yaml"}],
            }
        ),
        encoding="utf-8",
    )
    assert path.exists()
    with pytest.raises(validate_catalog.CatalogValidationError):
        validate_catalog._validate_cases(index)


def test_shipped_schema_documents_expectation():
    schema = yaml.safe_load(
        (_REPO_ROOT / "src/geocase/metadata/schemas/case.schema.yaml").read_text(
            encoding="utf-8"
        )
    )
    block = schema["properties"]["expectation"]
    assert block["required"] == ["basis", "reference"]
    assert block["properties"]["basis"]["enum"] == [
        "standard",
        "invariant",
        "reference",
        "convention",
    ]


def test_catalog_page_shows_block_only_when_present():
    pages = _load_script("generate_catalog_pages")
    without = CaseMetadata(**_payload())
    with_block = CaseMetadata(
        **_payload(
            expectation={
                "basis": "convention",
                "reference": "GDAL documented NoData handling",
                "tolerance": {"abs": 0.5},
                "version_dependence": "GDAL >= 3.9 writes it differently",
            }
        )
    )
    assert pages._expectation_section(without) == []
    text = "\n".join(pages._expectation_section(with_block))
    assert "Expected values come from" in text
    assert "convention" in text
    assert "GDAL documented NoData handling" in text
    assert "GDAL >= 3.9 writes it differently" in text
