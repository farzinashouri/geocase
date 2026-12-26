# State Plane Polygon in US Survey Feet

## Purpose

A projected CRS whose unit is not the metre. The coordinates look like ordinary
metre coordinates, so nothing in the numbers warns the reader.

## What to expect

- CRS is `EPSG:2263` (NAD83 / New York Long Island, ftUS).
- One square, 1000 ft by 1000 ft: eastings 980000 to 981000, northings 200000 to
  201000, in lower Manhattan.
- `geometry.area` is 1,000,000. That is square feet: 92,903.41 m².

## Common failure modes

- `gdf.area` reported as m² is 10.76 times too large.
- `gdf.buffer(100)` meant as 100 m gives 100 ft, about 30.5 m.
- Confusing the US survey foot (1200/3937 m) with the international foot
  (0.3048 m). They differ by 2 parts per million, about 0.6 m at this easting.

## Typical checks

- `assert_crs_units(gdf, "US survey foot")`
- Read the factor from the CRS: `gdf.crs.axis_info[0].unit_conversion_factor`.

## Regenerate

`python scripts/generate_vector_fixtures.py`
