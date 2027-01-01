---
description: Which raster dtypes, band counts, NoData conventions and edge cases the bundled GeoCase catalog covers today, against the target.
---

### Raster coverage matrix (current vs target)

Total bundled raster cases scanned: **49**.
Cases declaring typed band-count expectations: **36/49**.

#### A) Product families

| Product family | Current coverage | Target |
|---|---:|---:|
| Optical / RGB | ✅ 5 case(s) | ✅ required |
| Multispectral | ✅ 3 case(s) | ✅ required |
| Mask | ✅ 5 case(s) | ✅ required |
| DEM / Terrain | ✅ 10 case(s) | ✅ required |
| Derived index (NDVI) | ✅ 2 case(s) | ✅ required |
| SAR / Radar | ✅ 2 case(s) | ✅ required |
| COG | ✅ 2 case(s) | ✅ required |

#### B) Data types

| dtype | Current coverage | Target |
|---|---:|---:|
| uint8 | ✅ present | ✅ required |
| uint16 | ✅ present | ✅ required |
| int16 | ✅ present | ✅ required |
| int32 | ✅ present | ✅ required |
| float32 | ✅ present | ✅ required |
| float64 | ✅ present | ✅ required |
| int8 | ✅ present | ✅ required |
| uint32 | ❌ missing | wanted |
| complex64 | ❌ missing | wanted |

#### C) Delivery styles

| Delivery style | Current coverage | Target |
|---|---:|---:|
| Single-file GeoTIFF | ✅ present | ✅ required |
| Internal overviews / COG | ✅ present | ✅ required |
| External overviews | ✅ present | ✅ required |
| Compression variants | ❌ missing | ✅ required |

#### D) Transparency and georeferencing

| Transparency and georeferencing | Current coverage | Target |
|---|---:|---:|
| Alpha band | ❌ missing | ✅ required |
| Mask band (internal or `.msk`) | ❌ missing | ✅ required |
| GCPs | ❌ missing | wanted |
| RPCs | ❌ missing | wanted |
