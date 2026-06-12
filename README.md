# Operational Efficiency Analysis of GO Train Services

Metrolinx GTFS schedule data — trip duration, line consistency, peak-hour volume, and line efficiency scoring.

## Structure

- `GO-GTFS/` — source feed
- `Notebooks/metrolinx.ipynb` — merge and clean stop-level data
- `Data/merged_data.csv` — merged dataset (generated locally; not in repo due to GitHub size limits)
- `scripts/build_database.py` — analytics tables and Power BI exports
- `Data/exports/` — CSV outputs for Power BI
- `Data/metrolinx.db` — SQLite database

## Run

```bash
py scripts/build_database.py
```

Power BI: import files from `Data/exports/` (relate on `route_short_name`).

Analysis uses scheduled times from GTFS, not live operational delays.
