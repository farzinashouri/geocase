---
description: Articles on geospatial edge cases (NoData, dateline, CRS, topology) with the numbers from GeoCase's ground-truth fixtures.
---

# Articles

Short write-ups of geospatial edge cases, each tied to a GeoCase case you can
run yourself.

- **[How do you test GDAL when there is no answer key?](2026-12-26-testing-without-an-answer-key.md)** (2026-12-26)<br>
  Three silent GDAL bugs, found without knowing the right answer first. How cross-checks and curated edge-case files catch what AI-written tests miss.
- **[Before you file a bug, check whether anyone will read it](2026-11-19-before-you-file-a-bug.md)** (2026-11-19)<br>
  Two STAC loaders read the same scaled raster 10,000 times apart. Both problems are already public, and the threads show how long a report can sit.
- **[A polygon that crosses the dateline is not a bug: your bbox is](2026-11-12-dateline-polygon-bbox.md)** (2026-11-12)<br>
  A 20 x 10 degree polygon across the antimeridian becomes a 340 x 10 degree box after a Web Mercator round trip. The polygon was fine.
- **[odc-stac: crs= without resolution= gives a 1 x 1 raster](2026-11-05-odc-stac-crs-without-resolution.md)** (2026-11-05)<br>
  A 16 x 16 raster at 10 m, loaded with crs=EPSG:4326, comes back as one pixel. The 10 is read as degrees. Nothing raises.
- **[Why your raster mean is negative](2026-10-29-why-your-raster-mean-is-negative.md)** (2026-10-29)<br>
  Two NoData pixels of -9999 in a 100-pixel raster of positive values turn a mean of 48.08 into -152.86. Nothing raises.
- **[The antimeridian warp that came back with zero rows](2026-10-22-antimeridian-warp-zero-rows.md)** (2026-10-22)<br>
  GDAL's AutoCreateWarpedVRT returned a 23 x 0 dataset for a 16 x 16 raster crossing 180 degrees, with no error. Reported as gdal#15266, fixed by gdal#15274.
- **[GDAL writes 1e-14 as 0, and says nothing](2026-10-15-gdal-writes-1e-14-as-0.md)** (2026-10-15)<br>
  A coordinate between 1e-15 and 1e-13 is written as 0 by GDAL's WKT and GeoJSON writers, with no error or warning. Reproduced on GDAL 3.12.2; reported as gdal#15317, fixed by gdal#15369.
