# Administrative Boundary Archive Audit

**Date:** 7 December 2026
**Status:** Investigated; archive not approved as a replacement source

## Objective

Compare the untracked administrative-zone archive with the current
administrative boundary GeoJSON before deciding whether the archive
should be incorporated into the project.

## Observations

| Property | Current boundary file | Archive |
|---|---:|---:|
| File | `jaipur_administrative_zones.geojson` | `jaipur_administrative_zones_archive.geojson` |
| Features | 24 | 18 |
| Size | 1.2 MB (approx.) | 1.1 MB (approx.) |

The current file has properties:
`ZONE_NUMBER`, `ZONE_NAME`, `ULB_NAME`, `REMARKS`.

The archive has properties:
`OBJECTID`, `ZONE_NAME`, `ZONE_NUMBER`, `ZONE_AREA`,
`REMARKS`, `ULB_NAME`.

The files have different SHA-256 hashes:

- Current: `2084f9c4f82bec2c7ad00b0e4381ce98ef83b47f49932c224d9c77adb39bef63`
- Archive: `71e473bb6f12c6e1fb67369cad2c126c4cc4a5df0a6a5e5d3c57aae752096d99`

## Assessment

The archive is structurally different from the current boundary dataset.
The feature counts and attribute schemas do not match.

A different hash confirms the files are not identical, but does not establish
which dataset is authoritative or whether either represents the correct
boundary version for the study.

No project references to the archive were found during this audit.

## Decision

- Keep the current administrative boundary file unchanged.
- Do not replace it with the archive.
- Keep the archive untracked pending source/provenance verification.
- Reassess only after its origin, date, geographic coverage and intended use
  are established.
