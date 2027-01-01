---
title: "How do you test GDAL when there is no answer key?"
description: "Three silent GDAL bugs, found without knowing the right answer first. How cross-checks and curated edge-case files catch what AI-written tests miss."
date: 2026-12-26
risk_types: [nodata/ignored, geometry/null_empty_conflation, extent/antimeridian, precision/formatter_boundary]
cases: [geotiff_nodata_small, empty_geometry_gpkg, optical_dateline_small, numeric_boundary_1e14]
---

# How do you test GDAL when there is no answer key?

Have you ever written some code, written the tests, watched them all pass, and
then found out the code was wrong anyway?

I have. And now that AI writes more of our code, it is getting easier to do. We
ask it for the code, then we ask it for the tests. Everything passes. But the
code and the tests often share the same assumptions. If the AI never thought
about a shape that crosses the 180° line of longitude, its tests probably didn't
either.

Writing the tests first doesn't fix this. It helps only if somebody thought of
the failure in the first place.

AI didn't invent the problem. Somewhere in your repository there is probably a
`sample.tif` that someone exported years ago. There is nothing wrong with it,
but it may never exercise the things that actually break your software.

I build [GeoCase](https://github.com/farzinashouri/geocase), an open-source
collection of small geospatial files, each designed around one way that code goes
wrong. It is also a pytest plugin. This article shows how it catches a bug when
you know the right answer, and then how it helped me find three bugs in GDAL when
I didn't.

## When you know the answer

Here is a function that takes an array of elevations and returns the mean:

```python
def mean_elevation(array):
    return float(array.mean())
```

Would you approve it in a code review? I probably would. It is also exactly what
an AI assistant writes.

Now test it against
[`geotiff_nodata_small`](../_generated/catalog/cases/geotiff_nodata_small.md), a
small raster that ships with GeoCase:

```bash
pip install "geocase[raster]" pytest
```

```python
import pytest


@pytest.mark.geocase_case("geotiff_nodata_small")
def test_mean_elevation_ignores_nodata(geocase_case):
    array, _profile, nodata = geocase_case.read(1)
    valid = array[array != nodata]

    assert mean_elevation(array) == pytest.approx(float(valid.mean()), rel=0.01)
```

The marker names the file, and the fixture hands it to your test. The test fails:

```text
E   assert -152.8628387451172 == 48.07874298095703 ± 0.480787
```

The function reports a mean of -152.9 metres. The correct value is 48.1. We are
out by about 200 metres because of two pixels. Two of the 100 pixels hold -9999,
which is this file's way of saying "no data here", and the function averaged them
in.

Nothing crashed and nothing warned. The number would go straight into a report.
([The full story of that raster](2026-10-29-why-your-raster-mean-is-negative.md)
covers the fixes.)

The test itself is ordinary. What made the difference was a file that contains
the problem.

## When you don't

That test worked because we could work out the right answer. But how do you test
the library everyone else checks against?

If you use rasterio, GeoPandas or QGIS, you use GDAL. It is mature and heavily tested, and
there is no independent answer key to compare it with.

So I stopped asking "is this the correct answer?" and asked a different question:
**if I do this two ways that should agree, do they?**

This is called differential testing. Neither side is assumed to be right. If they
disagree, there is something worth investigating.

Here is a real example. GDAL can hand features to Python one at a time, or in
bulk through [Apache Arrow](https://arrow.apache.org/), which is faster. Both
routes should return the same features. This reads one GeoPackage file,
[`empty_geometry_gpkg`](../_generated/catalog/cases/empty_geometry_gpkg.md), both
ways, asking for everything inside a bounding box:

```bash
pip install "geocase[vector]" pyogrio pyarrow
```

```python
import geocase
import pyogrio

path = geocase.load_case("empty_geometry_gpkg").primary_path
bbox = (10, 50, 11, 51)

plain = pyogrio.read_dataframe(path, bbox=bbox, use_arrow=False)
arrow = pyogrio.read_dataframe(path, bbox=bbox, use_arrow=True)

print(len(plain), len(arrow))         # 2 3
print(arrow.geometry.isna().sum())    # 1
```

Same file, same question, and one route returns an extra row. That row has no
geometry at all, so it can't be inside any box. I didn't need to know the right
answer to see that something was wrong. (This output is from pyogrio
0.13.0, which bundles GDAL 3.12.4.)

## Three silent bugs

GeoCase files and checks like this one led me to three bugs in GDAL. All three
gave a wrong result without an error.

**1. A raster with no rows.** I warped a small raster that crosses the 180° line
by about 0.2°. GDAL reported success and returned a dataset 23 pixels wide and 0
pixels tall. A pipeline would fail later, somewhere else, with a confusing
message.
([Details](2026-10-22-antimeridian-warp-zero-rows.md),
[test file](../_generated/catalog/cases/optical_dateline_small.md),
[gdal#15266](https://github.com/OSGeo/gdal/issues/15266))

**2. A coordinate that became zero.** GDAL wrote `1e-14` as `0` in both WKT and
GeoJSON, while `1e-13` survived. The number is tiny, but the digits were lost
with no warning.
([Details](2026-10-15-gdal-writes-1e-14-as-0.md),
[test file](../_generated/catalog/cases/numeric_boundary_1e14.md),
[gdal#15317](https://github.com/OSGeo/gdal/issues/15317))

**3. Rows with no shape.** This is the Arrow example above.
([gdal#15465](https://github.com/OSGeo/gdal/issues/15465))

I reported all three and submitted the fixes, and the GDAL maintainers reviewed
and merged them. All three are in the 3.14.0 beta. GDAL 3.13.4, the
latest stable release as I write this, does not have them yet.

This isn't a criticism of GDAL. It is open source working as it should. But if a
library this well tested still has corners like these, most geospatial code has
them too.

## The data matters more than the number of tests

The comparison that exposed the third bug also found a crash in pyogrio, since
patched. It read the collection's vector files both ways. Both findings came from files built around a specific failure. The roughly 60 ordinary
baseline files in the same run found nothing.

Running more tests didn't find these bugs. Choosing data that asks better
questions did.

## What is in GeoCase

Each case has three parts:

- **A file.** An ordinary GeoTIFF, GeoPackage, GeoJSON or similar, small enough
  to ship inside the package.
- **Metadata.** The format, the category and the failure it targets, so you can
  find the cases you need.
- **Facts.** Known properties you can assert against, such as the NoData value.

There are 175 cases covering vector, raster and NetCDF. Besides
[NoData](../_generated/catalog/risk/nodata-ignored.md) and the
[180° line](../_generated/catalog/risk/extent-antimeridian.md), they include
layers whose coordinate systems don't match,
[swapped latitude and longitude](../_generated/catalog/risk/crs-axis-order.md),
[rotated rasters](../_generated/catalog/risk/transform-rotated.md) and invalid
shapes. You can
[browse them all](../_generated/catalog/index.md).

You don't have to name cases one by one. This runs your test once for every
raster in the collection:

```python
@pytest.mark.geocase_select(category="raster")
def test_every_raster_has_pixels(geocase):
    data, _, _ = geocase.read(1)
    assert data.size > 0
```

And if you want to compare two readers across many files, the
[differential testing guide](../differential-testing.md) has a ready-made
harness.

## What it won't do

GeoCase won't prove your code is correct. The files are deliberately tiny, so
they say nothing about performance or very large data. They cover the failures
somebody thought to include, which is why contributions of new ones matter. And a
disagreement between two readers is a lead, not a verdict: you still have to work
out which side is wrong, and sometimes the mistake is in your comparison.

## Try it on one test

Next time you ask AI to write your tests, let it. Just don't let it choose all
the test data.

Take one test you already have and point it at one GeoCase file. If it passes,
great. If it fails, even better:
[tell me what you found](https://github.com/farzinashouri/geocase/issues).

*GeoCase is a personal open-source project, built in my own time and independent
of my employer. The code is on
[GitHub](https://github.com/farzinashouri/geocase) and the package is on
[PyPI](https://pypi.org/project/geocase/).*
