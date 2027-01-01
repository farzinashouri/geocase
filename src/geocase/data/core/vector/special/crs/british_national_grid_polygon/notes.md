# British National Grid Polygon

## Purpose

A projected CRS that is not UTM. Code often treats "projected" and "UTM" as the
same thing, or computes a UTM zone and ignores the CRS the file declares.

## What to expect

- CRS is `EPSG:27700` (OSGB36 / British National Grid), units are metres.
- One square, 1000 m by 1000 m: eastings 530000 to 531000, northings 180000 to
  181000, in central London.
- The planar area is exactly 1,000,000 m² (`params.expected_area_m2`).

## Common failure modes

- Reading the coordinates as UTM zone 30N (`EPSG:32630`) puts the square in the
  Gulf of Guinea, more than 5000 km away. No error is raised.
- Dropping the datum: OSGB36 and WGS84 differ by about 125 m here.

## Tolerance after reprojection

The position in WGS84 depends on the transformation PROJ picks. Without the
OSTN15 grid it uses a Helmert transformation with 2 m accuracy, so compare
reprojected positions to a few metres, not exactly.

## Regenerate

`python scripts/generate_vector_fixtures.py`
