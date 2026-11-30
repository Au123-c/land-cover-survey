-- 存储过程(负责人 D,由 docker-entrypoint-initdb.d 自动执行;但表须先建好,
-- 因此该文件实际生效方式:alembic 迁移完成后由 start.sh 执行一次)
-- 来源:代码实现.md §7.1

-- ============================================================
-- SP1: sp_commit_version — 版本提交事务双写
-- 保证 polygons + versions + tasks.current_version 三者原子一致
-- (对应答辩 Q3"如何保证版本一致性"的落地实现)
-- ============================================================
CREATE OR REPLACE PROCEDURE sp_commit_version(
    p_task_id    UUID,
    p_change_type VARCHAR,          -- 'infer' | 'manual_edit' | 'rollback'
    p_change_log  TEXT,
    p_changed_by  UUID,             -- AI 推理可传 NULL
    p_polygons    JSONB             -- [{"class_id":2,"confidence":0.93,"geometry":{...GeoJSON},"source":"manual"}, ...]
)
LANGUAGE plpgsql AS $$
DECLARE
    v_version   INT;
    v_polygon   JSONB;
    v_count     INT := 0;
BEGIN
    -- 1. 锁定任务行,计算新版本号(防并发提交)
    SELECT current_version + 1 INTO v_version
    FROM tasks WHERE id = p_task_id FOR UPDATE;

    -- 2. 写版本审计记录
    INSERT INTO versions (task_id, version, change_type, changed_by, change_log)
    VALUES (p_task_id, v_version, p_change_type, p_changed_by, p_change_log);

    -- 3. 批量写入该版本多边形(GeoJSON -> PostGIS 几何)
    FOR v_polygon IN SELECT * FROM jsonb_array_elements(p_polygons) LOOP
        INSERT INTO polygons (task_id, version, class_id, confidence, geometry, source, modified_by)
        VALUES (
            p_task_id,
            v_version,
            (v_polygon ->> 'class_id')::INT,
            (v_polygon ->> 'confidence')::FLOAT,
            ST_SetSRID(ST_GeomFromGeoJSON(v_polygon ->> 'geometry'), 4326),
            COALESCE(v_polygon ->> 'source', 'manual'),
            p_changed_by
        );
        v_count := v_count + 1;
    END LOOP;

    -- 4. 更新任务当前版本指针
    UPDATE tasks
    SET current_version = v_version, updated_at = NOW()
    WHERE id = p_task_id;

    RAISE NOTICE 'sp_commit_version: task=% version=% polygons=%', p_task_id, v_version, v_count;
END $$;

-- ============================================================
-- SP2: sp_recalc_task_stats — 分类面积统计重算
-- F7 统计页 / F5 属性卡片 / P8 报告共用同一计算路径
-- 投影到 EPSG:4526 (CGCS2000 3度带) 保证面积精度 0.01 m2
-- ============================================================
CREATE OR REPLACE FUNCTION sp_recalc_task_stats(
    p_task_id UUID,
    p_version INT DEFAULT NULL        -- 缺省 = 任务当前版本
)
RETURNS TABLE (
    class_id      INT,
    polygon_count BIGINT,
    area_m2       NUMERIC,            -- 平方米(精度 0.01)
    area_mu       NUMERIC             -- 亩(1 亩 = 666.6667 m2)
)
LANGUAGE plpgsql STABLE AS $$
BEGIN
    RETURN QUERY
    SELECT
        p.class_id,
        COUNT(*)::BIGINT,
        ROUND(SUM(ST_Area(ST_Transform(p.geometry, 4526)))::NUMERIC, 2),
        ROUND(SUM(ST_Area(ST_Transform(p.geometry, 4526)))::NUMERIC / 666.6667, 4)
    FROM polygons p
    WHERE p.task_id  = p_task_id
      AND p.is_deleted = FALSE
      AND p.class_id BETWEEN 1 AND 7          -- 课设侧仅 1..7;忽略类 0 与车辆 8 不参与统计
      AND p.version = COALESCE(
            p_version,
            (SELECT current_version FROM tasks WHERE id = p_task_id)
          )
    GROUP BY p.class_id
    ORDER BY p.class_id;
END $$;

-- 调用示例:
--   CALL sp_commit_version('...', 'manual_edit', '修正北侧道路边界', 'user-uuid', '[...]');
--   SELECT * FROM sp_recalc_task_stats('...');
