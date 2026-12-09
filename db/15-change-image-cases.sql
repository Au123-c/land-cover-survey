SELECT pg_advisory_xact_lock(76132715);

ALTER TABLE land_change_cases DROP CONSTRAINT IF EXISTS land_change_cases_check;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'land_change_cases'::regclass AND conname = 'land_change_cases_distinct_sources'
    ) THEN
        ALTER TABLE land_change_cases ADD CONSTRAINT land_change_cases_distinct_sources CHECK (
            baseline_task_id <> comparison_task_id
            OR (
                snapshot->>'baseline_image_id' IS NOT NULL
                AND snapshot->>'comparison_image_id' IS NOT NULL
                AND snapshot->>'baseline_image_id' <> snapshot->>'comparison_image_id'
            )
        );
    END IF;
END $$;
