# DEM With a Compound CRS

## Purpose

Real elevation models often declare two CRSs in one: a horizontal one for the
position and a vertical one for the heights. Losing the vertical part raises no
error, and heights above the geoid are then compared with heights above the
ellipsoid.

## What to expect

- The CRS is compound: `EPSG:32633` (UTM zone 33N) + `EPSG:3855` (EGM2008
  height).
- `src.crs.to_epsg()` is `None`. There is no single EPSG code for the pair.
- One `float32` band named `elevation`, 16×16 pixels of 30 m, heights from 400 m
  to 505 m, no NoData value.

## Typical checks

```python
crs = pyproj.CRS.from_user_input(src.crs)
assert crs.is_compound
assert [part.to_epsg() for part in crs.sub_crs_list] == [32633, 3855]
```

## Common failure modes

- `f"EPSG:{src.crs.to_epsg()}"` gives `"EPSG:None"`.
- A copy that writes only the horizontal EPSG code, so the output no longer says
  what the heights refer to.
- GDAL with `GTIFF_REPORT_COMPD_CS=NO` reports `EPSG:32633` only.

## Regenerate

`python scripts/generate_raster_fixtures.py`
