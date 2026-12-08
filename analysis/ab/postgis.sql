CREATE EXTENSION IF NOT EXISTS postgis;
ALTER TABLE ab_place ADD COLUMN IF NOT EXISTS geom geometry(Geometry,5186)
    GENERATED ALWAYS AS (ST_GeomFromText(wkt,5186)) STORED;
ALTER TABLE ab_place ADD COLUMN IF NOT EXISTS center_geom geometry(Point,5186)
    GENERATED ALWAYS AS (ST_SetSRID(ST_MakePoint(x,y),5186)) STORED;
ALTER TABLE ab_tree ADD COLUMN IF NOT EXISTS geom geometry(Point,5186)
    GENERATED ALWAYS AS (ST_SetSRID(ST_MakePoint(x,y),5186)) STORED;
CREATE INDEX IF NOT EXISTS ab_place_geom_gist ON ab_place USING GIST(geom);
CREATE INDEX IF NOT EXISTS ab_place_center_gist ON ab_place USING GIST(center_geom);
CREATE INDEX IF NOT EXISTS ab_tree_geom_gist ON ab_tree USING GIST(geom);
