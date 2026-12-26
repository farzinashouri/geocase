# Raster Without a CRS

## Purpose

A raster with a usable-looking position and no statement of what the coordinates
mean. This happens when a tool copies the transform but not the CRS.

## What to expect

- `src.crs` is `None`.
- The transform is an ordinary north-up one: origin (400000, 5650000), 10 m
  steps. `src.bounds` is far outside degree range, so assuming `EPSG:4326` is
  visibly wrong.
- One `uint8` band named `value`, 16×16 pixels, no NoData value.
- The case has no `extent`: without a CRS nobody can say where the raster is.

## Common failure modes

- `src.crs.to_epsg()` raises `AttributeError` on `None`.
- A default of `EPSG:4326`, which gives a "longitude" of 400000.

## Regenerate

`python scripts/generate_raster_fixtures.py`
