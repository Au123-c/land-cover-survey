-- A feature keeps its source when editing, restoring, or querying an old version.
CREATE TABLE IF NOT EXISTS polygon_image_sources (
    feature_id uuid PRIMARY KEY,
    task_id uuid NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    image_id uuid NOT NULL REFERENCES images(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_parcel_source_image ON polygon_image_sources(task_id, image_id, feature_id);

-- Old projects with one image have an unambiguous source. For manual/imported
-- parcels in multi-image tasks, only a unique enclosing image is admissible.
WITH first_shapes AS (
    SELECT DISTINCT ON (p.feature_id) p.task_id, p.feature_id, p.geometry, p.source
    FROM polygons p
    WHERE NOT EXISTS (SELECT 1 FROM polygon_image_sources s WHERE s.feature_id=p.feature_id)
    ORDER BY p.feature_id,p.valid_from
), candidates AS (
    SELECT f.task_id, f.feature_id, i.id AS image_id
    FROM first_shapes f JOIN images i ON i.task_id=f.task_id
    WHERE NOT EXISTS (SELECT 1 FROM images other WHERE other.task_id=f.task_id AND other.id<>i.id)
       OR (f.source<>'ai' AND ST_Covers(i.bbox,f.geometry))
)
INSERT INTO polygon_image_sources(task_id,feature_id,image_id)
SELECT task_id, feature_id, (array_agg(image_id))[1] FROM candidates
GROUP BY task_id,feature_id HAVING count(*)=1 ON CONFLICT DO NOTHING;

CREATE OR REPLACE FUNCTION fn_require_image_scope(tid uuid, iid uuid, ver integer)
RETURNS boolean LANGUAGE plpgsql STABLE AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM images WHERE task_id=tid AND id=iid) THEN
        RAISE EXCEPTION 'NOT_FOUND';
    END IF;
    -- Unrecoverable historical AI attribution must not look like a measured zero.
    IF EXISTS (SELECT 1 FROM polygons old
        JOIN images i ON i.id=iid AND i.bbox && old.geometry
        JOIN polygons snap ON snap.feature_id=old.feature_id AND snap.valid_from<=ver
            AND (snap.valid_to IS NULL OR snap.valid_to>ver)
        WHERE old.task_id=tid AND old.source='ai'
          AND NOT EXISTS (SELECT 1 FROM polygon_image_sources s WHERE s.feature_id=old.feature_id)
          AND ST_Intersects(i.bbox,old.geometry)) THEN
        RAISE EXCEPTION 'IMAGE_SOURCE_UNRESOLVED';
    END IF;
    RETURN true;
END $$;
