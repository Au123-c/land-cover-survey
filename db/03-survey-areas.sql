-- 独立记录调查边界。每次保存新增一个修订，既有任务无需回填。
SELECT pg_advisory_xact_lock(76132705);
CREATE TABLE IF NOT EXISTS task_survey_areas (
    task_id uuid NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    revision integer NOT NULL CHECK (revision > 0),
    geometry geometry(MultiPolygon, 4326) NOT NULL,
    updated_by uuid REFERENCES users(id) ON DELETE SET NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (task_id, revision)
);
