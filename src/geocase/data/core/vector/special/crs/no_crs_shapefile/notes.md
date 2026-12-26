# Shapefile Without a CRS

## Purpose

A shapefile keeps its CRS in a separate `.prj` file, which is easy to lose when
files are copied or mailed. This one never had one.

## What to expect

- `gdf.crs` is `None`.
- One square: x 400000 to 401000, y 5650000 to 5651000. The values are far
  outside degree range, so assuming `EPSG:4326` is visibly wrong.
- `gdf.to_crs(...)` raises `ValueError` in geopandas, because there is no source
  CRS to transform from.
- The case has no `extent`: without a CRS nobody can say where the square is.

## Common failure modes

- `gdf.crs.to_epsg()` raises `AttributeError` on `None`.
- `gdf.set_crs(4326)` as a silent default. The right behaviour is to report the
  missing CRS, or to ask the user for it.

## Do not add a `.prj`

A `.prj` next to `no_crs.shp` removes the point of the case. The test
`test_no_crs_shapefile_has_no_crs_and_cannot_be_degrees` fails if one appears.

## Regenerate

`python scripts/generate_vector_fixtures.py`
