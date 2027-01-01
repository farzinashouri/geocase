"""The raster coverage matrix counts dtypes and tags, not words (#213)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from geocase.catalog.registry import get_registry

_SCRIPT = (
    Path(__file__).resolve().parents[2]
    / "scripts"
    / "generate_raster_coverage_matrix.py"
)

PRESENT = "✅ present"
MISSING = "❌ missing"
REQUIRED = "✅ required"
WANTED = "wanted"

TAGGED_ROWS = [
    ("Alpha band", "transparency:alpha", REQUIRED),
    ("Mask band (internal or `.msk`)", "transparency:mask", REQUIRED),
    ("GCPs", "georef:gcps", WANTED),
    ("RPCs", "georef:rpcs", WANTED),
]


@pytest.fixture(scope="module")
def matrix() -> ModuleType:
    spec = importlib.util.spec_from_file_location("_raster_coverage_matrix", _SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _case(*tags: str, description: str = "", dtype: str | None = None):
    return SimpleNamespace(
        id="synthetic",
        title="",
        description=description,
        tags=list(tags),
        risk_types=[],
        assertions=SimpleNamespace(expected_dtype=dtype, expected_band_count=None),
    )


def _rows(markdown: str) -> dict[str, tuple[str, str]]:
    """Map each table row's label to its (current, target) cells."""
    rows: dict[str, tuple[str, str]] = {}
    for line in markdown.splitlines():
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if line.startswith("| ") and len(cells) == 3:
            rows[cells[0]] = (cells[1], cells[2])
    return rows


@pytest.mark.parametrize(
    ("label", "tags"),
    [
        ("Optical / RGB", ("optical", "rgb")),
        ("Multispectral", ("multispectral",)),
        ("Mask", ("mask", "water", "landcover")),
        ("DEM / Terrain", ("dem", "terrain")),
        ("Derived index (NDVI)", ("ndvi", "index")),
        ("SAR / Radar", ("sar",)),
        ("COG", ("cog",)),
    ],
)
def test_product_family_counts_each_matching_case_once(matrix, label, tags):
    mention = _case("transparency:mask", "radar", "elevation", "sentinel2")
    mention.title = " ".join(tags)
    mention.description = f"Compare {label} with {mention.title}"
    mention.id = f"geotiff_{tags[0]}_small"
    mention.risk_types = [f"raster/{tags[0]}"]
    assert _rows(matrix._build_markdown([mention]))[label] == (MISSING, REQUIRED)

    entries = [_case(tag) for tag in tags] + [_case(*tags)]
    assert _rows(matrix._build_markdown(entries))[label] == (
        f"✅ {len(entries)} case(s)",
        REQUIRED,
    )


@pytest.mark.parametrize(
    ("label", "tag"),
    [
        ("Single-file GeoTIFF", "delivery:single-file"),
        ("Internal overviews / COG", "cog"),
        ("External overviews", "delivery:external-overviews"),
    ],
)
def test_delivery_requires_an_exact_tag(matrix, label, tag):
    mention = _case(f"{tag}-other", description=f"Mentions {tag}")
    assert _rows(matrix._build_markdown([mention]))[label] == (MISSING, REQUIRED)
    assert _rows(matrix._build_markdown([_case(tag)]))[label] == (PRESENT, REQUIRED)


def test_section_d_follows_section_c(matrix):
    markdown = matrix._build_markdown([_case()])
    heading = "#### D) Transparency and georeferencing"
    assert heading in markdown
    assert markdown.index("#### C) Delivery styles") < markdown.index(heading)


@pytest.mark.parametrize(("label", "tag", "target"), TAGGED_ROWS)
def test_section_d_row_matches_its_exact_tag(matrix, label, tag, target):
    assert _rows(matrix._build_markdown([_case()]))[label] == (MISSING, target)

    rows = _rows(matrix._build_markdown([_case(tag)]))
    assert rows[label] == (PRESENT, target)
    for other, _tag, other_target in TAGGED_ROWS:
        if other != label:
            assert rows[other] == (MISSING, other_target)


@pytest.mark.parametrize(("label", "tag", "target"), TAGGED_ROWS)
def test_section_d_row_ignores_near_misses(matrix, label, tag, target):
    entries = [
        _case(description=f"mentions {tag}, alpha, mask, gcps and rpcs"),
        _case(f"{tag}-other", tag.split(":")[1]),
    ]
    assert _rows(matrix._build_markdown(entries))[label] == (MISSING, target)


def test_compression_matches_the_tag_prefix_only(matrix):
    label = "Compression variants"
    words = _case(
        "compression", "deflate", "lzw", description="compression:lzw deflate"
    )
    assert _rows(matrix._build_markdown([words]))[label] == (MISSING, REQUIRED)
    tagged = _case("compression:lzw")
    assert _rows(matrix._build_markdown([tagged]))[label] == (PRESENT, REQUIRED)


@pytest.mark.parametrize(
    ("dtype", "target"),
    [("int8", REQUIRED), ("uint32", WANTED), ("complex64", WANTED)],
)
def test_new_dtype_rows(matrix, dtype, target):
    assert _rows(matrix._build_markdown([_case()]))[dtype] == (MISSING, target)
    rows = _rows(matrix._build_markdown([_case(dtype=dtype)]))
    assert rows[dtype] == (PRESENT, target)


@pytest.mark.parametrize(
    ("case_id", "dtype"),
    [
        ("geotiff_int8_small", "int8"),
        ("geotiff_int32_small", "int32"),
        ("geotiff_float64_small", "float64"),
    ],
)
def test_bundled_dtype_cases_are_counted(matrix, case_id, dtype):
    assert get_registry().get(case_id).assertions.expected_dtype == dtype
    entries = matrix._load_raster_metadata(matrix.RASTER_ROOT)
    assert _rows(matrix._build_markdown(entries))[dtype] == (PRESENT, REQUIRED)
