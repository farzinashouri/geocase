"""Content gate — declared assertions must agree with the actual bytes.

``validate_catalog.py`` checks schema, file existence and byte size; it opens
no data file. These tests cover :mod:`geocase.catalog.content`, which is the
gate that compares every declared assertion against real pixels and features.

See docs/plans/28-validate-geocase.md, Phase 1.
"""

from __future__ import annotations

import json

import pytest

from geocase.catalog.models import (
    AssertionHints,
    CaseMetadata,
    FileMap,
    SpatialExtent,
)

rasterio = pytest.importorskip("rasterio")


def _raster_metadata(case_id: str, primary: str, **hints) -> CaseMetadata:
    return CaseMetadata(
        id=case_id,
        title=case_id,
        category="raster",
        format="GeoTIFF",
        test_tier="unit",
        size_class="tiny",
        storage_class="bundled",
        redistributable=True,
        schema_version="1.0",
        loader_hint="rasterio",
        files=FileMap(primary=primary),
        assertions=AssertionHints(**hints),
    )


def _vector_metadata(case_id: str, primary: str, **hints) -> CaseMetadata:
    return CaseMetadata(
        id=case_id,
        title=case_id,
        category="vector",
        format="GeoJSON",
        test_tier="unit",
        size_class="tiny",
        storage_class="bundled",
        redistributable=True,
        schema_version="1.0",
        loader_hint="geopandas",
        files=FileMap(primary=primary),
        assertions=AssertionHints(**hints),
    )


def _write_geojson(path, features):
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}))


def _point(x, y):
    return {
        "type": "Feature",
        "properties": {},
        "geometry": {"type": "Point", "coordinates": [x, y]},
    }


def _unclosed_ring():
    """A polygon whose exterior ring's last position is not its first.

    Shapely raises ``GEOSException`` building the ring, before any validity
    question arises -- the shape ``unclosed_ring_polygon`` ships.
    """
    return {
        "type": "Feature",
        "properties": {},
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1]]],
        },
    }


# --- 1.1 / 1.2.1: phantom nodata ------------------------------------------


def test_expect_nodata_true_with_zero_matching_pixels_is_an_error(tmp_path):
    """The defect behind all 6 phantom-nodata cases.

    A tag alone is not nodata. Declaring ``expect_nodata`` on a raster whose
    pixels never take the sentinel makes the case inert: a consumer testing
    nodata handling gets a green light from data that cannot test it.
    """
    from geocase.catalog.content import check_case_content
    from geocase.raster import raster_fixture

    spec = raster_fixture(
        dtype="float32", nodata=-9999, nodata_border=0, fill="constant", constant=1.0
    )
    spec.write(tmp_path / "phantom.tif")

    meta = _raster_metadata("phantom_nodata", "phantom.tif", expect_nodata=True)
    errors = check_case_content(tmp_path, meta)

    assert len(errors) == 1
    assert "phantom_nodata" in errors[0]
    assert "expect_nodata" in errors[0]


def test_expect_nodata_true_with_real_nodata_pixels_passes(tmp_path):
    from geocase.catalog.content import check_case_content
    from geocase.raster import raster_fixture

    spec = raster_fixture(dtype="float32", nodata=-9999, nodata_border=1)
    spec.write(tmp_path / "real.tif")

    meta = _raster_metadata("real_nodata", "real.tif", expect_nodata=True)
    assert check_case_content(tmp_path, meta) == []


# --- 1.2.2: expected_nodata_value -----------------------------------------


def test_expected_nodata_value_mismatch_is_an_error(tmp_path):
    from geocase.catalog.content import check_case_content
    from geocase.raster import raster_fixture

    spec = raster_fixture(dtype="float32", nodata=-9999, nodata_border=1)
    spec.write(tmp_path / "r.tif")

    meta = _raster_metadata("wrong_value", "r.tif", expected_nodata_value=0)
    errors = check_case_content(tmp_path, meta)

    assert errors
    assert any("expected_nodata_value" in e for e in errors)


@pytest.mark.parametrize("border", [0, 1])
def test_expected_nan_requires_matching_pixels(tmp_path, border):
    from geocase.catalog.content import check_case_content
    from geocase.raster import raster_fixture

    spec = raster_fixture(dtype="float32", nodata=float("nan"), nodata_border=border)
    spec.write(tmp_path / "nan.tif")
    meta = _raster_metadata("nan_value", "nan.tif", expected_nodata_value=float("nan"))
    errors = check_case_content(tmp_path, meta)

    if border:
        assert errors == []
    else:
        assert len(errors) == 1
        assert "no pixel takes that value" in errors[0]


def test_nan_nodata_convention_is_detected(tmp_path):
    """NaN never equals itself, so ``== nodata`` counting must be NaN-aware."""
    from geocase.catalog.content import check_case_content
    from geocase.raster import raster_fixture

    spec = raster_fixture(dtype="float32", nodata=float("nan"), nodata_border=1)
    spec.write(tmp_path / "nan.tif")

    meta = _raster_metadata(
        "nan_nodata", "nan.tif", expect_nodata=True, nodata_convention="nan"
    )
    assert check_case_content(tmp_path, meta) == []


# --- 1.2.3: typed raster expectations -------------------------------------


def test_dtype_shape_and_band_count_mismatches_are_errors(tmp_path):
    from geocase.catalog.content import check_case_content
    from geocase.raster import raster_fixture

    spec = raster_fixture(bands=2, dtype="uint16", size=(8, 8))
    spec.write(tmp_path / "r.tif")

    meta = _raster_metadata(
        "typed",
        "r.tif",
        expected_dtype="float32",
        expected_shape=[16, 16],
        expected_band_count=3,
    )
    errors = check_case_content(tmp_path, meta)

    joined = " ".join(errors)
    assert "expected_dtype" in joined
    assert "expected_shape" in joined
    assert "expected_band_count" in joined


def test_expected_epsg_mismatch_is_an_error(tmp_path):
    from geocase.catalog.content import check_case_content
    from geocase.raster import raster_fixture

    spec = raster_fixture(crs="EPSG:32633")
    spec.write(tmp_path / "r.tif")

    meta = _raster_metadata("epsg", "r.tif", expected_epsg=4326)
    errors = check_case_content(tmp_path, meta)

    assert any("expected_epsg" in e for e in errors)


def test_matching_typed_expectations_pass(tmp_path):
    from geocase.catalog.content import check_case_content
    from geocase.raster import raster_fixture

    spec = raster_fixture(bands=2, dtype="uint16", size=(8, 8), crs="EPSG:32633")
    spec.write(tmp_path / "r.tif")

    meta = _raster_metadata(
        "typed_ok",
        "r.tif",
        expected_dtype="uint16",
        expected_shape=[8, 8],
        expected_band_count=2,
        expected_epsg=32633,
        expect_crs=True,
    )
    assert check_case_content(tmp_path, meta) == []


# --- plan 40 phase 2: ground truth ----------------------------------------
#
# The declared *answer*, not just the declared shape. A consumer can be graded
# against these without re-deriving them, which only works if the gate proves
# them against the pixels.


def _truth_fixture(tmp_path):
    """A float32 raster with a real nodata border, plus its computed truth."""
    import numpy as np

    from geocase.raster import raster_fixture

    spec = raster_fixture(
        dtype="float32", size=(8, 8), nodata=-9999, nodata_border=1, crs="EPSG:32633"
    )
    spec.write(tmp_path / "truth.tif")

    array = np.asarray(spec.array, dtype="float64")
    nodata_count = int((array == -9999).sum())
    masked = array[array != -9999]
    return {
        "mean_masked": float(masked.mean()),
        "mean_naive": float(array.mean()),
        "nodata_pixel_count": nodata_count,
        # origin (500000, 4500000), 10 m pixels, 8x8, north-up
        "bounds": [500_000.0, 4_500_000.0 - 80.0, 500_000.0 + 80.0, 4_500_000.0],
    }


def test_correct_ground_truth_passes(tmp_path):
    """Declared masked/naive means, nodata count and bounds match the pixels."""
    from geocase.catalog.content import check_case_content

    truth = _truth_fixture(tmp_path)
    meta = _raster_metadata(
        "truth_ok",
        "truth.tif",
        expected_mean_masked=truth["mean_masked"],
        expected_mean_naive=truth["mean_naive"],
        nodata_pixel_count=truth["nodata_pixel_count"],
        expected_bounds=truth["bounds"],
    )
    assert check_case_content(tmp_path, meta) == []


def test_wrong_expected_mean_masked_is_an_error(tmp_path):
    """A wrong answer must be a finding — the whole point of shipping one."""
    from geocase.catalog.content import check_case_content

    truth = _truth_fixture(tmp_path)
    meta = _raster_metadata(
        "truth_bad_mean",
        "truth.tif",
        expected_mean_masked=truth["mean_masked"] + 100.0,
    )
    errors = check_case_content(tmp_path, meta)

    assert any("expected_mean_masked" in e for e in errors), errors


def test_naive_mean_declared_as_the_masked_one_is_an_error(tmp_path):
    """The two means differ on any raster with nodata; conflating them is the bug."""
    from geocase.catalog.content import check_case_content

    truth = _truth_fixture(tmp_path)
    meta = _raster_metadata(
        "truth_swapped",
        "truth.tif",
        expected_mean_naive=truth["mean_masked"],
    )
    errors = check_case_content(tmp_path, meta)

    assert any("expected_mean_naive" in e for e in errors), errors


def test_wrong_nodata_pixel_count_is_an_error(tmp_path):
    from geocase.catalog.content import check_case_content

    truth = _truth_fixture(tmp_path)
    meta = _raster_metadata(
        "truth_bad_count",
        "truth.tif",
        nodata_pixel_count=truth["nodata_pixel_count"] + 1,
    )
    errors = check_case_content(tmp_path, meta)

    assert any("nodata_pixel_count" in e for e in errors), errors


def test_wrong_expected_bounds_is_an_error(tmp_path):
    """expected_bounds is in the *case CRS*, not 4326 like ``extent``."""
    from geocase.catalog.content import check_case_content

    truth = _truth_fixture(tmp_path)
    shifted = list(truth["bounds"])
    shifted[0] += 500.0
    meta = _raster_metadata("truth_bad_bounds", "truth.tif", expected_bounds=shifted)
    errors = check_case_content(tmp_path, meta)

    assert any("expected_bounds" in e for e in errors), errors


# --- plan 41 phase 3.3: the pixel<->world round trip ----------------------
#
# ``rotated_two_islands`` produced the only irreducible finding of round 4, and
# it did so because the reporter hand-rolled the inverse affine to check where
# a pixel actually landed. A fixture that ships the answer removes that step:
# the consumer asserts against a declared pair instead of writing their own
# oracle, which is the difference between a stimulus and an oracle.


def _pairs_for(path):
    """Return two real ``(row, col, x, y)`` quadruples read from the file."""
    import rasterio

    with rasterio.open(path) as src:
        out = []
        for row, col in ((0, 0), (3, 5)):
            x, y = src.xy(row, col)
            out.append([row, col, x, y])
    return out


def test_correct_pixel_world_pairs_pass(tmp_path):
    """A declared round trip that matches the file's own affine is silent."""
    from geocase.catalog.content import check_case_content

    _truth_fixture(tmp_path)
    meta = _raster_metadata(
        "pairs_ok",
        "truth.tif",
        expected_pixel_world_pairs=_pairs_for(tmp_path / "truth.tif"),
    )
    assert check_case_content(tmp_path, meta) == []


def test_wrong_pixel_world_pair_is_an_error(tmp_path):
    """The whole value of shipping the answer is that a wrong one is a finding."""
    from geocase.catalog.content import check_case_content

    _truth_fixture(tmp_path)
    pairs = _pairs_for(tmp_path / "truth.tif")
    pairs[1][2] += 500.0  # move the world x, keep the pixel
    meta = _raster_metadata("pairs_bad", "truth.tif", expected_pixel_world_pairs=pairs)
    errors = check_case_content(tmp_path, meta)

    assert any("expected_pixel_world_pairs" in e for e in errors), errors


def test_malformed_pixel_world_pair_is_an_error(tmp_path):
    """A quadruple that is not four numbers cannot be checked, so it must fail."""
    from geocase.catalog.content import check_case_content

    _truth_fixture(tmp_path)
    meta = _raster_metadata(
        "pairs_malformed", "truth.tif", expected_pixel_world_pairs=[[0, 0, 1.0]]
    )
    errors = check_case_content(tmp_path, meta)

    assert any("expected_pixel_world_pairs" in e for e in errors), errors


# --- 1.2.4: vector (the validated surface) --------------------------------


def test_vector_geometry_type_mismatch_is_an_error(tmp_path):
    pytest.importorskip("geopandas")
    from geocase.catalog.content import check_case_content

    _write_geojson(tmp_path / "v.geojson", [_point(0, 0)])
    meta = _vector_metadata(
        "geom_type", "v.geojson", expected_geometry_types=["Polygon"]
    )
    errors = check_case_content(tmp_path, meta)

    assert any("expected_geometry_types" in e for e in errors)


def test_vector_invalid_geometry_declared_valid_is_an_error(tmp_path):
    pytest.importorskip("geopandas")
    from geocase.catalog.content import check_case_content

    bowtie = {
        "type": "Feature",
        "properties": {},
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]],
        },
    }
    _write_geojson(tmp_path / "v.geojson", [bowtie])
    meta = _vector_metadata("bowtie", "v.geojson", expect_valid_geometry=True)
    errors = check_case_content(tmp_path, meta)

    assert any("expect_valid_geometry" in e for e in errors)


def test_expect_valid_geometry_false_is_not_enforced_as_invalidity(tmp_path):
    """Phase 1 cut the tri-state field, so ``False`` stays unenforced.

    Four shipped cases (null island, a lat/lon swap, an engine-dependent
    touching ring, EMPTY-vs-NULL) are OGC-*valid* but semantically suspect.
    Asserting invalidity would fail them for a schema limitation.
    """
    pytest.importorskip("geopandas")
    from geocase.catalog.content import check_case_content

    _write_geojson(tmp_path / "v.geojson", [_point(0, 0)])
    meta = _vector_metadata(
        "null_island_like", "v.geojson", expect_valid_geometry=False
    )
    assert check_case_content(tmp_path, meta) == []


def test_null_geometries_do_not_break_the_geometry_type_check(tmp_path):
    """A NULL geometry reports ``geom_type`` NaN — not a type claim to satisfy."""
    pytest.importorskip("geopandas")
    from geocase.catalog.content import check_case_content

    null_feature = {"type": "Feature", "properties": {}, "geometry": None}
    _write_geojson(tmp_path / "v.geojson", [_point(0, 0), null_feature])

    meta = _vector_metadata("with_null", "v.geojson", expected_geometry_types=["Point"])
    assert check_case_content(tmp_path, meta) == []


def test_vector_declared_feature_count_is_checked(tmp_path):
    pytest.importorskip("geopandas")
    from geocase.catalog.content import check_case_content

    _write_geojson(tmp_path / "v.geojson", [_point(0, 0), _point(1, 1)])
    meta = _vector_metadata("fcount", "v.geojson")
    meta.params["expected_feature_count"] = 5
    errors = check_case_content(tmp_path, meta)

    assert any("expected_feature_count" in e for e in errors)


def test_vector_matching_declarations_pass(tmp_path):
    pytest.importorskip("geopandas")
    from geocase.catalog.content import check_case_content

    _write_geojson(tmp_path / "v.geojson", [_point(0, 0), _point(1, 1)])
    meta = _vector_metadata(
        "vec_ok",
        "v.geojson",
        expected_geometry_types=["Point"],
        expect_valid_geometry=True,
    )
    meta.params["expected_feature_count"] = 2
    assert check_case_content(tmp_path, meta) == []


# --- 1.2.5: expect_loadable: false must actually fail ----------------------


def test_expect_loadable_false_that_loads_fine_is_an_error(tmp_path):
    """An expected-failure that silently stopped failing is a corpus defect."""
    pytest.importorskip("geopandas")
    from geocase.catalog.content import check_case_content

    _write_geojson(tmp_path / "v.geojson", [_point(0, 0)])
    meta = _vector_metadata("should_fail", "v.geojson", expect_loadable=False)
    errors = check_case_content(tmp_path, meta)

    assert any("expect_loadable" in e for e in errors)


def test_expect_loadable_false_that_really_fails_passes(tmp_path):
    pytest.importorskip("geopandas")
    from geocase.catalog.content import check_case_content

    (tmp_path / "v.geojson").write_text("{ this is not json")
    meta = _vector_metadata("truly_broken", "v.geojson", expect_loadable=False)
    assert check_case_content(tmp_path, meta) == []


# --- 2.4: expected_error_kind -- the failure *mode* is assertable ----------


def test_declared_error_kind_matching_the_real_failure_passes(tmp_path):
    """A case that fails the way it says it will is green."""
    pytest.importorskip("geopandas")
    from geocase.catalog.content import check_case_content

    _write_geojson(tmp_path / "v.geojson", [_unclosed_ring()])
    meta = _vector_metadata(
        "unclosed",
        "v.geojson",
        expect_loadable=False,
        expected_error_kind="unparseable_geometry",
    )
    assert check_case_content(tmp_path, meta) == []


def test_declared_error_kind_that_the_data_does_not_produce_is_an_error(tmp_path):
    """Failing for the wrong reason is exactly what the taxonomy exists to catch."""
    pytest.importorskip("geopandas")
    from geocase.catalog.content import check_case_content

    _write_geojson(tmp_path / "v.geojson", [_unclosed_ring()])
    meta = _vector_metadata(
        "mislabelled",
        "v.geojson",
        expect_loadable=False,
        expected_error_kind="invalid_crs",
    )
    errors = check_case_content(tmp_path, meta)

    assert any("expected_error_kind" in e for e in errors)
    assert any("unparseable_geometry" in e for e in errors)


def test_error_kind_is_not_checked_when_the_case_declares_none(tmp_path):
    """The field is optional: an undeclared failure mode is not a finding."""
    pytest.importorskip("geopandas")
    from geocase.catalog.content import check_case_content

    (tmp_path / "v.geojson").write_text("{ this is not json")
    meta = _vector_metadata("undeclared", "v.geojson", expect_loadable=False)
    assert check_case_content(tmp_path, meta) == []


class TestClassifyError:
    """The exception -> vocabulary mapping, on real consumer exceptions."""

    def test_a_geos_exception_is_unparseable_geometry(self):
        """shapely's GEOSException maps to unparseable_geometry by *type*."""
        errors = pytest.importorskip("shapely.errors")
        from geocase.catalog.content import classify_error

        exc = errors.GEOSException(
            "IllegalArgumentException: Points of LinearRing "
            "do not form a closed linestring"
        )
        assert classify_error(exc) == "unparseable_geometry"

    def test_a_json_decode_error_is_unparseable_geometry(self):
        """A payload that is not even parseable text fails the same way."""
        from geocase.catalog.content import classify_error

        exc = json.JSONDecodeError("Expecting value", "{ bad", 2)
        assert classify_error(exc) == "unparseable_geometry"

    def test_a_missing_driver_message_is_missing_driver(self):
        """pyogrio's 'not recognized as a supported file format' maps across."""
        from geocase.catalog.content import classify_error

        exc = RuntimeError("'x.parquet' not recognized as a supported file format.")
        assert classify_error(exc) == "missing_driver"

    def test_an_unrecognised_exception_classifies_as_none(self):
        """An unmapped failure is not silently forced into the vocabulary."""
        from geocase.catalog.content import classify_error

        assert classify_error(ZeroDivisionError("division by zero")) is None


def test_every_curated_failure_case_declares_how_it_fails():
    """The corpus half of 2.4: expect_loadable: false must name its mode."""
    import geocase

    undeclared = [
        c.id
        for c in geocase.list_cases()
        if c.assertions.expect_loadable is False
        and c.assertions.expected_error_kind is None
    ]
    assert undeclared == []


# --- 1.2.6: footprint derived from the actual mask ------------------------


def test_declared_footprint_hole_count_must_match_the_mask(tmp_path):
    """The check that catches ``hole_center_nodata``.

    A footprint claiming an interior void, over a raster whose nodata sits on
    the outer border, has zero holes in reality and one in the declaration.
    """
    from geocase.catalog.content import check_case_content
    from geocase.raster import raster_fixture

    # nodata on the border only -> footprint of valid data has NO hole
    spec = raster_fixture(dtype="float32", size=(12, 12), nodata=-9999, nodata_border=1)
    spec.write(tmp_path / "r.tif")

    # ...but the declared footprint claims a hole in the middle.
    declared = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
                        [[4, 4], [6, 4], [6, 6], [4, 6], [4, 4]],
                    ],
                },
            }
        ],
    }
    (tmp_path / "footprint.geojson").write_text(json.dumps(declared))

    meta = _raster_metadata("holey", "r.tif", expect_nodata=True)
    meta.params["expected_footprint"] = "footprint.geojson"
    errors = check_case_content(tmp_path, meta)

    assert any("expected_footprint" in e for e in errors), errors


def test_border_only_nodata_cannot_claim_footprint_generation_error(tmp_path):
    """The check that actually catches ``hole_center_nodata``.

    Its committed footprint was regenerated from the drifted raster, so the
    declaration and the mask agree -- both hole-free. Only the risk-type
    contract exposes it: a nodata collar cannot make a footprint generator
    diverge, so the case is inert for the risk it advertises.
    """
    import json

    from geocase.catalog.content import check_case_content
    from geocase.raster import raster_fixture

    spec = raster_fixture(dtype="float32", size=(12, 12), nodata=-9999, nodata_border=1)
    spec.write(tmp_path / "r.tif")

    # a footprint faithfully derived from that border-nodata raster: no hole
    declared = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]],
                },
            }
        ],
    }
    (tmp_path / "footprint.geojson").write_text(json.dumps(declared))

    meta = _raster_metadata("collar", "r.tif", expect_nodata=True)
    meta.params["expected_footprint"] = "footprint.geojson"
    meta.risk_types = ["footprint_generation_error"]
    errors = check_case_content(tmp_path, meta)

    assert any("footprint_generation_error" in e for e in errors), errors


def test_interior_void_satisfies_footprint_generation_error(tmp_path):
    """The shape ``hole_center_nodata`` has always claimed."""

    import numpy as np

    from geocase.catalog.content import check_case_content
    from geocase.raster import raster_fixture

    values = np.ones((1, 12, 12), dtype="float32")
    values[0, 4:8, 4:8] = -9999
    spec = raster_fixture(dtype="float32", size=(12, 12), nodata=-9999, values=values)
    spec.write(tmp_path / "r.tif")

    meta = _raster_metadata("void", "r.tif", expect_nodata=True)
    meta.risk_types = ["footprint_generation_error", "nodata_ignored"]
    assert check_case_content(tmp_path, meta) == []


def _two_island_raster(tmp_path):
    """A raster with two disjoint valid blobs."""
    import numpy as np

    from geocase.raster import raster_fixture

    values = np.full((1, 8, 8), -9999.0, dtype="float32")
    values[0, 0:3, 0:3] = 1.0
    values[0, 5:8, 5:8] = 1.0
    spec = raster_fixture(dtype="float32", size=(8, 8), nodata=-9999, values=values)
    spec.write(tmp_path / "r.tif")
    return tmp_path / "r.tif"


def _write_declared_footprint(tmp_path, geometry):
    (tmp_path / "footprint.geojson").write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {"type": "Feature", "properties": {}, "geometry": geometry}
                ],
            }
        )
    )


def _mask_geometry(path):
    import rasterio.features
    from shapely.geometry import shape
    from shapely.ops import unary_union

    with rasterio.open(path) as src:
        mask = src.dataset_mask()
        parts = [
            shape(geom)
            for geom, value in rasterio.features.shapes(
                mask, mask=mask.astype(bool), transform=src.transform
            )
            if value != 0
        ]
    return unary_union(parts)


def test_declared_footprint_part_count_must_match_the_mask(tmp_path):
    """Plan 32 1.1 -- a convex hull over two islands is not the footprint.

    The hull is one polygon with no holes, so the hole-count check on its own
    is satisfied while the declaration merges two disjoint regions into one
    and nearly doubles the area. This is ``rotated_two_islands``.
    """
    pytest.importorskip("geopandas")

    from shapely.geometry import mapping

    from geocase.catalog.content import check_case_content

    raster = _two_island_raster(tmp_path)
    _write_declared_footprint(tmp_path, mapping(_mask_geometry(raster).convex_hull))

    meta = _raster_metadata("hull_over_islands", "r.tif", expect_nodata=True)
    meta.params["expected_footprint"] = "footprint.geojson"
    errors = check_case_content(tmp_path, meta)

    assert any("expected_footprint" in e for e in errors), errors
    assert any("part" in e for e in errors), errors
    assert any("area" in e for e in errors), errors


def test_mask_exact_declared_footprint_passes(tmp_path):
    """The control: the mask-derived geometry itself must be accepted."""
    pytest.importorskip("geopandas")

    from shapely.geometry import mapping

    from geocase.catalog.content import check_case_content

    raster = _two_island_raster(tmp_path)
    _write_declared_footprint(tmp_path, mapping(_mask_geometry(raster)))

    meta = _raster_metadata("islands_truth", "r.tif", expect_nodata=True)
    meta.params["expected_footprint"] = "footprint.geojson"
    assert check_case_content(tmp_path, meta) == []


# --- 1.3: risk_types as contract ------------------------------------------


def test_nodata_ignored_risk_requires_real_nodata_pixels(tmp_path):
    """Keyed on the vocabulary, not on prose: risk_types is checkable."""
    from geocase.catalog.content import check_case_content
    from geocase.raster import raster_fixture

    spec = raster_fixture(
        dtype="float32", nodata=-9999, nodata_border=0, fill="constant", constant=1.0
    )
    spec.write(tmp_path / "r.tif")

    meta = _raster_metadata("risk_case", "r.tif")
    meta.risk_types = ["nodata_ignored"]
    errors = check_case_content(tmp_path, meta)

    assert any("nodata_ignored" in e for e in errors)


# --- dispatch / missing files ---------------------------------------------


def test_missing_primary_file_is_reported_not_raised(tmp_path):
    from geocase.catalog.content import check_case_content

    meta = _raster_metadata("gone", "absent.tif", expect_nodata=True)
    errors = check_case_content(tmp_path, meta)

    assert len(errors) == 1
    assert "absent.tif" in errors[0]


# --- shape coverage across the bundled raster catalog ----------------------


def test_every_bundled_raster_case_declares_expected_shape():
    """A bundled raster whose pixels we ship should say what shape they are.

    ``expected_shape`` is also the selector that earns a case a pixel preview
    (see ``scripts/catalog_raster.preview_cases``), so an undeclared shape
    costs the catalog page its preview as well as the content check.
    """
    from geocase.catalog.registry import get_registry

    missing = sorted(
        case.id
        for case in get_registry().list_cases()
        if str(getattr(case.category, "value", case.category)) == "raster"
        and str(getattr(case.storage_class, "value", case.storage_class)) == "bundled"
        and (case.assertions is None or case.assertions.expected_shape is None)
    )

    assert missing == [], f"bundled raster cases with no expected_shape: {missing}"


# --- Plan 31: declared extent vs. the real bytes ---------------------------


def test_declared_extent_matching_the_data_passes(tmp_path):
    """A correct extent is silent, like every other satisfied declaration."""
    pytest.importorskip("geopandas")
    from geocase.catalog.content import check_case_content

    _write_geojson(tmp_path / "v.geojson", [_point(10.0, 50.0), _point(11.0, 51.0)])
    meta = _vector_metadata("in_place", "v.geojson")
    meta.extent = SpatialExtent(west=10.0, south=50.0, east=11.0, north=51.0)

    assert check_case_content(tmp_path, meta) == []


def test_declared_extent_in_the_wrong_place_is_an_error(tmp_path):
    """The failure this gate exists for: a box that is not where the data is.

    An extent is generated, so a stale one means a fixture moved and the page
    -- and the world map -- now point at the wrong continent.
    """
    pytest.importorskip("geopandas")
    from geocase.catalog.content import check_case_content

    _write_geojson(tmp_path / "v.geojson", [_point(10.0, 50.0), _point(11.0, 51.0)])
    meta = _vector_metadata("moved", "v.geojson")
    meta.extent = SpatialExtent(west=-120.0, south=30.0, east=-119.0, north=31.0)

    errors = check_case_content(tmp_path, meta)
    assert any("extent" in e for e in errors), errors


def test_no_declared_extent_is_not_checked(tmp_path):
    """The field is optional -- netcdf and the malformed cases carry none."""
    pytest.importorskip("geopandas")
    from geocase.catalog.content import check_case_content

    _write_geojson(tmp_path / "v.geojson", [_point(10.0, 50.0)])
    meta = _vector_metadata("no_extent", "v.geojson")

    assert meta.extent is None
    assert check_case_content(tmp_path, meta) == []


def test_assert_bounds_tolerates_small_drift():
    """Rounding to six decimals must not make a correct extent fail."""
    from geocase.assertions import assert_bounds

    assert_bounds(
        (10.0000001, 50.0, 11.0, 51.0),
        SpatialExtent(west=10.0, south=50.0, east=11.0, north=51.0),
    )


def test_assert_bounds_rejects_a_real_displacement():
    from geocase.assertions import assert_bounds

    with pytest.raises(AssertionError):
        assert_bounds(
            (10.0, 50.0, 11.0, 51.0),
            SpatialExtent(west=-120.0, south=30.0, east=-119.0, north=31.0),
        )


def test_assert_bounds_understands_the_antimeridian_wrap():
    """170..190 and the wrapped 170..-170 are the same box, not a 340 error."""
    from geocase.assertions import assert_bounds

    assert_bounds(
        (170.0, 40.0, 190.0, 50.0),
        SpatialExtent(west=170.0, south=40.0, east=-170.0, north=50.0),
    )
