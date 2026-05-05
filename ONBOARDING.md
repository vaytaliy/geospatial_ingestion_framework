# Project Onboarding: Geospatial Image Ingestion System

## Overview

This project is a Python-based geospatial data ingestion pipeline designed to fetch street-level imagery metadata from the Mapillary API, store it in a spatially-enabled PostgreSQL database (PostGIS), and support downstream spatial queries. It is built with async I/O for performance and uses declarative table partitioning for scalable data storage.

## Architecture

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────────┐
│   Mapillary API │────▶│  Ingestion Tool  │────▶│  PostGIS (Postgres) │
│   (Image Meta)  │     │  (Python/async)  │     │  (Partitioned)      │
└─────────────────┘     └──────────────────┘     └─────────────────────┘
                               │
                               ▼
                        ┌──────────────┐
                        │  Config Mgr  │
                        │ (.json/.env) │
                        └──────────────┘
```

## Core Components

### 1. Data Source — `web_map.py`
- **Purpose:** Async client for the Mapillary Graph API.
- **Key Features:**
  - Computes bounding boxes (`get_bbox`) from a lat/lon/radius for spatial queries.
  - Fetches image metadata: `id`, `captured_at`, `is_pano`, `width`, `height`, `geometry`.
  - Supports retrieval of fresh, short-lived image URLs via `get_fresh_image_url`.
- **Config:** Reads API `access_token` from `config.json` → `mapillary.auth.access_token` (or `.env` via `Secrets`).

### 2. Ingestion Engine — `ingestion_tool.py`
- **Purpose:** High-throughput, partitioned data loader into PostGIS.
- **Key Features:**
  - **Declarative Partitioning:** Supports multi-level partitioning via `PartitionColumn` (`DATERANGE`, `LIST`) with configurable granularity (`year`, `quarter`, `month`, `day`).
  - **Auto-Schema:** Dynamically creates partition tables on-the-fly if they do not exist (`ensure_partition_exists`).
  - **Bulk Load:** Uses `asyncpg.copy_records_to_table` for fast binary ingestion.
  - **Formatting Pipeline:** Accepts user-defined `apply_formatting_fn` and `columns_fn` lambdas for pre-insert transformation (e.g., date parsing, WKT geometry construction).
- **Target Table:** `street_images` (see Database Schema).

### 3. Configuration Manager — `config_manager.py`
- **Purpose:** Unified access to structured config and secrets.
- **Key Classes:**
  - `Config`: Loads JSON configs; supports nested key traversal via `get_part(*keys)`.
  - `Secrets`: Loads `.env` files via `python-dotenv`; exposes values via `get_value(key)`.
- **Utilities:** `utils.py` provides `get_base_dir()` to resolve paths reliably in both script and frozen executable contexts.

### 4. Database Layer — `docker/db/`
- **Container:** `postgis/postgis:18-master` (PostgreSQL 18 + PostGIS).
- **Initialization:** `init_db.sql` runs on first container start.
- **Schema Highlights:**
  - **Reference Data:** `country_info`, `admin_codes_one`, `all_countries` (partitioned by `country_code`).
  - **Main Table:** `street_images` partitioned by `RANGE (captured_at)`.
  - **Foreign Key:** `(country_code, geoname_id)` → `all_countries(country_code, geonameid)`.
  - **Spatial Indexing:** GIST indexes on `geom` for fast radius searches.
  - **Search Function:** `fetch_local_images(target_lon, target_lat, radius_meters)` returns nearby images with distance and town name.

## Data Flow

1. **Fetch:** `web_map.py` queries Mapillary API by bounding box + date filters.
2. **Transform:** Raw JSON is mapped to internal dicts; dates are parsed, lon/lat are converted to `SRID=4326;POINT(...)` WKT strings.
3. **Partition:** `ingestion_tool.py` inspects partition keys (e.g., `captured_at`), creates missing monthly/quarterly/... partitions.
4. **Load:** Records are bulk-copied into the appropriate `street_images` partition.
5. **Query:** Downstream consumers call `fetch_local_images(...)` for spatial retrieval.

## Project Structure

```
.
├── config.json                 # Structured app configuration (API URLs, limits)
├── config_manager.py           # Config & Secrets loader
├── ingestion_tool.py           # Partitioned bulk ingestion engine
├── utils.py                    # Path resolution helper
├── web_map.py                  # Mapillary API async client
├── db_conn.py                  # (Placeholder — future DB connection pooling)
├── docker/
│   └── db/
│       ├── docker-compose.yml  # PostGIS service definition
│       ├── init_db.sql         # Schema & seeding setup
│       └── seed_data/          # Geonames CSVs for reference tables
│           ├── country_info.csv
│           ├── admin_codes_one.csv
│           └── all_countries.csv
└── ONBOARDING.md               # This file
```

## Technology Stack

| Layer         | Technology                              |
|---------------|-----------------------------------------|
| Language      | Python 3.x                              |
| Async I/O     | `asyncio`, `aiohttp`, `asyncpg`         |
| Database      | PostgreSQL 18 + PostGIS                 |
| Deployment    | Docker Compose                          |
| Config/Secrets| JSON + `python-dotenv`                  |
| Data Source   | Mapillary Graph API v4                  |

## Quick Start (Agent Context)

1. **Environment:** Ensure `.env` exists with `MAPDB_PASSWORD`, `MAPDB_DATABASE`, `MAPDB_HOST`, `MAPDB_USER`, and `MAPILLARY_TOKEN`.
2. **Database:** `cd docker/db && docker-compose up -d` to start PostGIS.
3. **Schema:** `init_db.sql` auto-runs on first startup; uncomment `COPY` commands in the SQL to seed Geonames data.
4. **Ingestion:** Run `ingestion_tool.py` directly (see `__main__` block) to test the partitioned ingestion pipeline with sample data.
5. **API Fetching:** Run `web_map.py` directly (see `__main__` block) to test Mapillary metadata retrieval.

## Conventions & Notes for Agents

- **Partitioning:** When adding new partitioned tables, always define a `PartitionColumn` list and pass it to `ingest_partitioned`. The partition key must be part of the primary key.
- **Geometry:** All spatial data uses EPSG:4326. Points are constructed as `SRID=4326;POINT(lon lat)` strings for `asyncpg` compatibility.
- **Config Access:** Use `Config().from_local_file('config.json')` and `Secrets().from_local_file('.env')`. Avoid hard-coding credentials.
- **Async Patterns:** All network and DB operations are `async`. Use `asyncio.run(...)` in entry points.
- **Extending:** `db_conn.py` is currently empty — it is the intended home for a shared connection pool or ORM integration.

## Roadmap / Expansion Areas

- [ ] Implement connection pooling in `db_conn.py`.
- [ ] Add retry/back-off logic for Mapillary API calls.
- [ ] Integrate image download & storage pipeline (local/S3).
- [ ] Add CLI interface for parameterized ingestion jobs.
- [ ] Expand test coverage and add CI/CD workflows.
