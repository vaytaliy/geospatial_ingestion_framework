-- 1. Enable PostGIS
CREATE EXTENSION IF NOT EXISTS postgis;

-------------------------------------------------------------------------------
-- GEONAMES REFERENCE TABLES
-------------------------------------------------------------------------------

CREATE TABLE country_info (
    iso TEXT PRIMARY KEY,
    country TEXT,
    capital TEXT,
    area_sq_km FLOAT,
    population INTEGER,
    continent CHAR(10)
);

CREATE TABLE admin_codes_one (
    code TEXT PRIMARY KEY, -- e.g., 'US.AL'
    name TEXT,
    name_ascii TEXT,
    geonameid INTEGER
);

CREATE TABLE all_countries (
    geonameid INTEGER NOT NULL,
    name TEXT,
    asciiname TEXT,
    alternatenames TEXT,
    latitude FLOAT,
    longitude FLOAT,
    feature_class CHAR(10),
    feature_code TEXT,
    country_code CHAR(10) NOT NULL,
    cc2 TEXT,
    admin1_code TEXT,
    admin2_code TEXT,
    admin3_code TEXT,
    admin4_code TEXT,
    population BIGINT,
    elevation INTEGER,
    dem INTEGER,
    timezone TEXT,
    modification_date DATE, -- Added missing comma here
    PRIMARY KEY (country_code, geonameid) -- Partition key must be in PK
) PARTITION BY LIST (country_code);

-------------------------------------------------------------------------------
-- BULK SEEDING (CSV Ingestion)
-------------------------------------------------------------------------------

-- COPY country_info (iso, country, capital, area_sq_km, population, continent)
-- FROM '/tmp/seed_data/country_info.csv' WITH (FORMAT csv, HEADER true, DELIMITER ',');


-- COPY admin_codes_one (code, name, name_ascii, geonameid)
-- FROM '/tmp/seed_data/admin_codes_one.csv' WITH (FORMAT csv, HEADER true, DELIMITER ',');
-- COPY all_countries FROM '/tmp/seed_data/all_countries.csv' WITH (FORMAT csv, HEADER true, DELIMITER ',');

-- Create a spatial index on the parent table
CREATE INDEX idx_all_countries_geom ON all_countries USING GIST (ST_SetSRID(ST_MakePoint(longitude, latitude), 4326));

-------------------------------------------------------------------------------
-- MAPILLARY IMAGES TABLE (Partitioned)
-------------------------------------------------------------------------------

CREATE TABLE street_images (
    id TEXT NOT NULL,
    captured_at TEXT,
    is_pano BOOLEAN DEFAULT FALSE,
    width INTEGER,
    height INTEGER,
    camera_type TEXT,
    compass_angle FLOAT,
    storage_path TEXT,
    country_code CHAR(10) NOT NULL, -- Added column to support composite FK
    geoname_id INTEGER,
    geom GEOMETRY(Point, 4326) NOT NULL,
    
    PRIMARY KEY (id, captured_at, country_code),

    CONSTRAINT fk_town FOREIGN KEY (country_code, geoname_id) 
        REFERENCES all_countries(country_code, geonameid)
) PARTITION BY RANGE (captured_at);

-------------------------------------------------------------------------------
-- PERFORMANCE INDEXING
-------------------------------------------------------------------------------

CREATE INDEX idx_images_spatial ON street_images USING GIST (geom);
CREATE INDEX idx_images_town_lookup ON street_images (country_code, geoname_id);

-------------------------------------------------------------------------------
-- DOWNSTREAM SEARCH FUNCTION
-------------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION fetch_local_images(
    target_lon DOUBLE PRECISION, 
    target_lat DOUBLE PRECISION, 
    radius_meters DOUBLE PRECISION
)
RETURNS TABLE (
    img_id TEXT, 
    file_path TEXT, 
    town_name TEXT, 
    dist_m DOUBLE PRECISION
) AS $$
BEGIN
    RETURN QUERY
    SELECT 
        si.id, 
        si.storage_path,
        ac.name as town_name,
        -- Correct Longitude, Latitude order for PostGIS
        ST_Distance(si.geom::geography, ST_SetSRID(ST_MakePoint(target_lon, target_lat), 4326)::geography) as dist
    FROM street_images si
    LEFT JOIN all_countries ac 
        ON si.geoname_id = ac.geonameid 
        AND si.country_code = ac.country_code
    WHERE ST_DWithin(
        si.geom::geography, 
        ST_SetSRID(ST_MakePoint(target_lon, target_lat), 4326), 
        radius_meters
    )
    ORDER BY dist ASC;
END;
$$ LANGUAGE plpgsql;