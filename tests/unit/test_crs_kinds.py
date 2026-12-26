"""Gates for the CRS kinds the catalog did not cover before #207.

Every earlier case is geographic WGS84, UTM, Web Mercator or polar. These five
add a national grid, a CRS in feet, a compound CRS and two files with no CRS.

Each property is read from the real bytes, not from ``case.yaml``: the
declaration is what a regeneration would update, and it is the file that has to
keep the property.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import geocase

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = REPO_ROOT / "scripts"

NATIONAL_GRID = "british_national_grid_polygon"
FEET = "state_plane_feet_polygon"
COMPOUND = "compound_crs_dem_small"
NO_CRS_VECTOR = "no_crs_shapefile"
NO_CRS_RASTER = "no_crs_raster_small"

#: The decision table in #207, as data.
EXPECTED = {
    NATIONAL_GRID: ("EPSG:27700", "GPKG", ["crs/mishandled", "crs/reprojection_error"]),
    FEET: ("EPSG:2263", "GPKG", ["crs/units"]),
    COMPOUND: (
        "EPSG:32633+3855",
        "GeoTIFF",
        ["crs/mishandled", "crs/projection_failure"],
    ),
    NO_CRS_VECTOR: (None, "Shapefile", ["crs/mishandled"]),
    NO_CRS_RASTER: (None, "GeoTIFF", ["crs/mishandled"]),
}


@pytest.mark.parametrize("case_id", EXPECTED)
def test_case_declares_the_decided_crs_format_and_risks(case_id: str) -> None:
    crs, fmt, risks = EXPECTED[case_id]
    meta = geocase.get_case(case_id)

    assert meta.crs == crs
    assert meta.format == fmt
    assert sorted(meta.risk_types) == risks


@pytest.mark.parametrize("case_id", EXPECTED)
def test_case_says_where_its_expected_values_come_from(case_id: str) -> None:
    assert geocase.get_case(case_id).expectation is not None


# --- national grid ----------------------------------------------------------


@pytest.mark.requires("geopandas")
def test_national_grid_area_is_exact_on_the_grid() -> None:
    gdf = geocase.load_case(NATIONAL_GRID).load()
    meta = geocase.get_case(NATIONAL_GRID)

    assert gdf.crs.to_epsg() == 27700
    assert gdf.geometry.area.iloc[0] == meta.params["expected_area_m2"]


@pytest.mark.requires("geopandas")
def test_reading_the_national_grid_as_utm_is_thousands_of_km_wrong() -> None:
    """The trap: 'projected means UTM' picks the zone the location falls in."""
    from pyproj import Geod

    gdf = geocase.load_case(NATIONAL_GRID).load()
    params = geocase.get_case(NATIONAL_GRID).params

    right = gdf.to_crs(4326).geometry.iloc[0].exterior.coords[0]
    naive = (
        gdf.set_crs(params["naive_utm_epsg"], allow_override=True)
        .to_crs(4326)
        .geometry.iloc[0]
        .exterior.coords[0]
    )

    assert int((right[0] + 180) // 6) + 1 == params["naive_utm_epsg"] - 32600
    _, _, metres = Geod(ellps="WGS84").inv(*right, *naive)
    assert metres / 1000.0 >= params["naive_overlay_error_min_km"]


# --- feet -------------------------------------------------------------------


@pytest.mark.requires("geopandas")
def test_state_plane_case_is_in_us_survey_feet() -> None:
    from geocase.assertions import assert_crs_units

    gdf = geocase.load_case(FEET).load()

    assert gdf.crs.to_epsg() == 2263
    assert_crs_units(gdf, "US survey foot")


@pytest.mark.requires("geopandas")
def test_state_plane_area_needs_the_unit_factor() -> None:
    """The naive number is the right one times about 10.76."""
    gdf = geocase.load_case(FEET).load()
    params = geocase.get_case(FEET).params
    area = float(gdf.geometry.area.iloc[0])
    factor = gdf.crs.axis_info[0].unit_conversion_factor

    assert area == params["expected_area_ft2"]
    assert area * factor**2 == pytest.approx(params["expected_area_m2"], rel=1e-9)
    assert area / params["expected_area_m2"] > 10.0


# --- compound ---------------------------------------------------------------


@pytest.mark.requires("rasterio")
def test_compound_crs_keeps_both_parts() -> None:
    import rasterio
    from pyproj import CRS

    params = geocase.get_case(COMPOUND).params
    with rasterio.open(geocase.load_case(COMPOUND).primary_path) as src:
        crs = CRS.from_user_input(src.crs)
        assert src.crs.to_epsg() is None, "a compound CRS has no single EPSG code"

    assert crs.is_compound
    assert [part.to_epsg() for part in crs.sub_crs_list] == [
        params["expected_horizontal_epsg"],
        params["expected_vertical_epsg"],
    ]


@pytest.mark.requires("rasterio")
def test_a_reader_can_silently_drop_the_vertical_part() -> None:
    """The failure the case exists for, reproduced with GDAL's own switch."""
    import rasterio
    from pyproj import CRS

    path = geocase.load_case(COMPOUND).primary_path
    with rasterio.Env(GTIFF_REPORT_COMPD_CS="NO"), rasterio.open(path) as src:
        crs = CRS.from_user_input(src.crs)

    assert not crs.is_compound
    assert crs.to_epsg() == 32633


# --- no CRS -----------------------------------------------------------------


@pytest.mark.parametrize("case_id", [NO_CRS_VECTOR, NO_CRS_RASTER])
def test_no_crs_case_declares_none_and_gets_no_extent(case_id: str) -> None:
    """Without a CRS nobody can place the data, so no WGS84 box is published."""
    meta = geocase.get_case(case_id)

    assert meta.assertions.expect_crs is False
    assert meta.assertions.expected_epsg is None
    assert meta.extent is None


@pytest.mark.requires("geopandas")
def test_no_crs_shapefile_has_no_crs_and_cannot_be_degrees() -> None:
    case = geocase.load_case(NO_CRS_VECTOR)
    gdf = case.load()

    assert not Path(case.primary_path).with_suffix(".prj").exists()
    assert gdf.crs is None
    # Assuming EPSG:4326 is visibly wrong, not accidentally right.
    assert gdf.total_bounds.min() > 180.0
    with pytest.raises(ValueError, match="naive geometries"):
        gdf.to_crs(4326)


@pytest.mark.requires("rasterio")
def test_no_crs_raster_keeps_its_transform_but_has_no_crs() -> None:
    import rasterio

    path = Path(geocase.load_case(NO_CRS_RASTER).primary_path)
    with rasterio.open(path) as src:
        assert src.crs is None
        assert not src.transform.is_identity
        assert min(src.bounds) > 180.0

    # A PAM or world-file sidecar could give the CRS back.
    assert not list(path.parent.glob("*.aux.xml"))
    assert not path.with_suffix(".prj").exists()


# --- generators -------------------------------------------------------------


@pytest.mark.requires("shapely")
def test_vector_generator_writes_each_case_in_its_own_crs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(SCRIPTS))
    from generate_vector_fixtures import (  # type: ignore[import-not-found]
        _crs_kind_specs,
    )

    specs = {spec.case_id: spec.epsg for spec in _crs_kind_specs()}

    assert specs == {NATIONAL_GRID: 27700, FEET: 2263, NO_CRS_VECTOR: None}


@pytest.mark.requires("rasterio")
def test_raster_generator_writes_each_case_in_its_own_crs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(SCRIPTS))
    from generate_raster_fixtures import (  # type: ignore[import-not-found]
        _crs_kind_specs,
    )

    specs = {spec.case_id: spec.crs for spec in _crs_kind_specs()}

    assert specs == {COMPOUND: "EPSG:32633+3855", NO_CRS_RASTER: None}
