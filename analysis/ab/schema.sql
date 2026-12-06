CREATE TABLE IF NOT EXISTS ab_region (
    id TEXT PRIMARY KEY, name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ab_place (
    region TEXT NOT NULL REFERENCES ab_region(id),
    item_id TEXT NOT NULL, name TEXT NOT NULL, district TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('park','trail','link')),
    lon DOUBLE PRECISION NOT NULL CHECK(lon BETWEEN -180 AND 180),
    lat DOUBLE PRECISION NOT NULL CHECK(lat BETWEEN -90 AND 90),
    x DOUBLE PRECISION NOT NULL, y DOUBLE PRECISION NOT NULL,
    wkt TEXT NOT NULL, length_m DOUBLE PRECISION CHECK(length_m > 0),
    area_m2 DOUBLE PRECISION CHECK(area_m2 > 0), source TEXT NOT NULL, from_node BIGINT, to_node BIGINT,
    PRIMARY KEY(region,item_id)
);
CREATE INDEX IF NOT EXISTS ab_place_lookup ON ab_place(region,district,kind);
CREATE INDEX IF NOT EXISTS ab_place_lat ON ab_place(region,lat,lon);
CREATE TABLE IF NOT EXISTS ab_inventory (
    region TEXT PRIMARY KEY REFERENCES ab_region(id), source TEXT NOT NULL, coverage TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ab_tree (
    region TEXT NOT NULL REFERENCES ab_region(id), record_id TEXT NOT NULL,
    x DOUBLE PRECISION NOT NULL, y DOUBLE PRECISION NOT NULL,
    PRIMARY KEY(region,record_id,x,y)
);
CREATE INDEX IF NOT EXISTS ab_tree_xy ON ab_tree(region,x,y);
CREATE TABLE IF NOT EXISTS ab_station (
    region TEXT NOT NULL REFERENCES ab_region(id), series TEXT NOT NULL CHECK(series IN ('archive','live')),
    name TEXT NOT NULL, code TEXT, lon DOUBLE PRECISION, lat DOUBLE PRECISION, location_source TEXT,
    CHECK((lon IS NULL) = (lat IS NULL)), CHECK(lon BETWEEN -180 AND 180), CHECK(lat BETWEEN -90 AND 90),
    PRIMARY KEY(region,series,name)
);
CREATE TABLE IF NOT EXISTS ab_hour (
    region TEXT NOT NULL, series TEXT NOT NULL, name TEXT NOT NULL,
    stamp BIGINT NOT NULL CHECK(stamp % 3600 = 0),
    pm10 DOUBLE PRECISION CHECK(pm10 >= 0), pm25 DOUBLE PRECISION CHECK(pm25 >= 0),
    PRIMARY KEY(region,series,name,stamp),
    FOREIGN KEY(region,series,name) REFERENCES ab_station(region,series,name)
);
CREATE INDEX IF NOT EXISTS ab_hour_time ON ab_hour(region,series,stamp);
CREATE TABLE IF NOT EXISTS ab_run (
    region TEXT PRIMARY KEY REFERENCES ab_region(id), attempted BIGINT NOT NULL,
    last_success BIGINT, message TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ab_tree_district(
    region TEXT NOT NULL REFERENCES ab_region(id), district TEXT NOT NULL,
    valid_rows INTEGER NOT NULL CHECK(valid_rows>0), PRIMARY KEY(region,district)
);
