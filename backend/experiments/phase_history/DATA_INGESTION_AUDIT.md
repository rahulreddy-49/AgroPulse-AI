# AgroPulse-AI — Data Ingestion & Registry Audit Summary (Phases 3B – 3D.5)

Consolidates `PHASE_3B_*`, `PHASE_3C_*`, `PHASE_3D_1_*`, `PHASE_3D_2_*`, `PHASE_3D_3_*`, and `PHASE_3D_5_*` findings. Legal evidence files live cleanly under `backend/experiments/compliance/`, and full source rules under [docs/DATA_SOURCES_AND_COMPLIANCE.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/DATA_SOURCES_AND_COMPLIANCE.md).

## Verified Database Composition (`agropulse_market.db`, `166.85 MiB`)
- **AGMARKNET Observations (`market_observations`):** `12,427` rows (`12,377` historical `35985678-...` from `2024-06-06`–`2026-12-18` + `50` daily `9ef84268-...` on `2026-12-11`), plus `110` quarantined records, `88` rejected records, and `2,272` tracked `unmapped_markets`.
- **Canonical Crop Registry (`crop_registry_catalog`):** `198` crops (`12` categories), `121` verified AGMARKNET alias mappings, zero duplicates; `72` `crop_discovery_queue` items.
- **Global Geography:** `252` world entries (`194` sovereign states, `49` dependent territories, `6` special, `3` disputed/former), `243,716` admin units across `6` countries (full India LGD hierarchy + Telangana villages/GPs), `5,714` validated GeoJSON polygons (`geoBoundaries` + `Natural Earth`), and `2,361` agricultural markets (`133` coordinate-verified).
- **External Isolated Tables:** `2,269` EC Agri-Food Cereal rows (`EUR/tonne`), `2,836` World Bank Pink Sheet rows (`USD/mt`, `USD/kg`), and `10,285` NASA POWER daily agroclimatology points (`is_direct_station_measurement = false`).

## Compliance & Source Restrictions Preserved
- **FAOSTAT:** `FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED`, `FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE` (`0` rows ingested; `Flag = 'X'` external/unverified rights gated strictly under the 12-attribute dual-gate spec).
- **CEDA:** Excluded from ingestion (`0` rows stored; commercial terms unverified / derivative of AGMARKNET).
