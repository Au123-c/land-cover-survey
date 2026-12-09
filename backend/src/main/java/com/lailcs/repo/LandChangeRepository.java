package com.lailcs.repo;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.lailcs.common.ApiException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

import java.util.ArrayList;
import java.util.Collections;
import java.util.UUID;

@Repository
public class LandChangeRepository {
    private static final int MAP_LIMIT = 200;
    private final JdbcTemplate jdbc;
    private final ObjectMapper json;

    public LandChangeRepository(JdbcTemplate jdbc, ObjectMapper json) {
        this.jdbc = jdbc;
        this.json = json;
    }

    public record Period(UUID taskId, int version, Integer scopeRevision, UUID imageId) {}

    /**
     * 双期平均亮度（0..1），用于判断两期影像的辐射条件是否可比。
     *
     * <p>亮度在上传时由 {@code ImageService.makePreview} 顺手算出并写进 {@code images.mean_luma}；
     * 历史数据为 null，此时返回 null，调用方应跳过亮度告警而不是瞎猜。</p>
     */
    public Double[] meanLuma(Period first, Period second) {
        return jdbc.queryForObject("""
                WITH periods(epoch, task_id, image_id) AS (VALUES (0, ?::uuid, ?::uuid), (1, ?::uuid, ?::uuid))
                SELECT avg(i.mean_luma) FILTER (WHERE p.epoch = 0) AS base,
                       avg(i.mean_luma) FILTER (WHERE p.epoch = 1) AS comp
                  FROM periods p LEFT JOIN images i ON i.task_id = p.task_id AND (p.image_id IS NULL OR i.id = p.image_id)
                """, (rs, i) -> new Double[]{
                (Double) rs.getObject("base"), (Double) rs.getObject("comp")},
                first.taskId(), first.imageId(), second.taskId(), second.imageId());
    }

    /** 单图对比使用所选影像；全测区对比沿用首景证据。 */
    public String imagePath(Period period) {
        var rows = jdbc.queryForList(
                "SELECT file_path FROM images WHERE task_id = ? AND (?::uuid IS NULL OR id = ?) ORDER BY created_at, id LIMIT 1",
                String.class, period.taskId(), period.imageId(), period.imageId());
        return rows.isEmpty() ? null : rows.get(0);
    }

    /**
     * 每个"类别迁移"的面积加权置信度。
     *
     * <p>变化结论的可信度取决于参与比较的两块图斑有多确定：AI 给的 0.4 置信多边形和人工核定的
     * 1.0 多边形，权重不该一样。这里按相交面积加权取两期 confidence 的较小值（悲观估计），
     * 让"低置信度的变化"能被前端过滤掉，而不是混在结果里当真结论。</p>
     *
     * <p>手工绘制的多边形 confidence 为 null，按 1.0 处理（人画的即认定）。</p>
     */
    public java.util.Map<String, Double> transitionConfidence(Period first, Period second, String scope) {
        java.util.List<Object[]> rows = jdbc.query("""
                WITH periods(epoch, task_id, ver, image_id) AS (
                    VALUES (0, ?::uuid, ?::int, ?::uuid), (1, ?::uuid, ?::int, ?::uuid)
                ), common AS (
                    SELECT ST_SetSRID(ST_GeomFromGeoJSON(?), 4326) AS geom
                ), layer AS (
                    SELECT t.epoch, p.class_id, COALESCE(p.confidence, 1.0)::double precision AS conf,
                           ST_Intersection(ST_MakeValid(p.geometry), s.geom) AS geom
                    FROM periods t JOIN polygons p ON p.task_id = t.task_id
                    CROSS JOIN common s
                    WHERE p.valid_from <= t.ver AND (p.valid_to IS NULL OR p.valid_to > t.ver)
                      AND p.class_id BETWEEN 2 AND 7 AND p.geometry && s.geom
                      AND (t.image_id IS NULL OR EXISTS (
                          SELECT 1 FROM polygon_image_sources src
                           WHERE src.task_id = t.task_id AND src.feature_id = p.feature_id AND src.image_id = t.image_id
                      ))
                ), pairs AS (
                    SELECT a.class_id AS from_class, b.class_id AS to_class,
                           fn_survey_area_m2(ST_Intersection(a.geom, b.geom)) AS area,
                           LEAST(a.conf, b.conf) AS conf
                    FROM layer a JOIN layer b
                      ON a.epoch = 0 AND b.epoch = 1 AND a.geom && b.geom
                    WHERE a.class_id <> b.class_id
                )
                SELECT from_class, to_class,
                       CASE WHEN sum(area) > 0 THEN sum(area * conf) / sum(area) END AS confidence
                FROM pairs WHERE area > 0
                GROUP BY from_class, to_class
                """, (rs, i) -> new Object[]{
                rs.getInt("from_class"), rs.getInt("to_class"), rs.getObject("confidence")},
                first.taskId(), first.version(), first.imageId(), second.taskId(), second.version(), second.imageId(), scope);
        java.util.Map<String, Double> out = new java.util.HashMap<>();
        for (Object[] row : rows) {
            if (row[2] != null) {
                out.put(row[0] + "-" + row[1], ((Number) row[2]).doubleValue());
            }
        }
        return out;
    }

    private static final String PAIRED_LAYERS_SQL = """
                WITH periods(epoch, task_id, version, scope_revision, image_id) AS (
                    VALUES (0, ?::uuid, ?::int, ?::int, ?::uuid), (1, ?::uuid, ?::int, ?::int, ?::uuid)
                ), footprints AS (
                    SELECT p.epoch, p.task_id, p.scope_revision, ST_Union(i.bbox) AS geom
                    FROM periods p LEFT JOIN images i ON p.task_id = i.task_id AND (p.image_id IS NULL OR i.id = p.image_id)
                    GROUP BY p.epoch, p.task_id, p.scope_revision
                ), period_scope AS (
                    SELECT f.epoch, COALESCE(a.revision, 0) AS revision,
                           CASE WHEN a.geometry IS NULL THEN f.geom ELSE ST_Intersection(f.geom, a.geometry) END AS geom
                    FROM footprints f LEFT JOIN LATERAL (
                        SELECT revision, geometry FROM task_survey_areas WHERE task_id = f.task_id
                          AND (f.scope_revision IS NULL OR revision = f.scope_revision)
                        ORDER BY revision DESC LIMIT 1
                    ) a ON true
                ), common_scope AS MATERIALIZED (
                    SELECT ST_CollectionExtract(ST_Intersection(a.geom, b.geom), 3) AS geom,
                           a.revision AS baseline_revision, b.revision AS comparison_revision
                    FROM period_scope a CROSS JOIN period_scope b WHERE a.epoch = 0 AND b.epoch = 1
                ), class_layers AS MATERIALIZED (
                    SELECT t.epoch, p.class_id,
                        ST_CollectionExtract(ST_Union(ST_Intersection(p.geometry, s.geom)), 3) AS geom
                    FROM periods t JOIN polygons p ON t.task_id = p.task_id
                    CROSS JOIN common_scope s
                    WHERE p.valid_from <= t.version AND (p.valid_to IS NULL OR p.valid_to > t.version)
                        AND p.class_id BETWEEN 2 AND 7 AND p.geometry && s.geom
                        AND (t.image_id IS NULL OR EXISTS (
                            SELECT 1 FROM polygon_image_sources src
                             WHERE src.task_id = t.task_id AND src.feature_id = p.feature_id AND src.image_id = t.image_id
                        ))
                    GROUP BY t.epoch, p.class_id
                ), ambiguous AS MATERIALIZED (
                    SELECT COALESCE(ST_Union(ST_CollectionExtract(ST_Intersection(a.geom, b.geom), 3)),
                                    ST_GeomFromText('MULTIPOLYGON EMPTY', 4326)) AS geom
                    FROM class_layers a JOIN class_layers b
                      ON a.epoch = b.epoch AND a.class_id < b.class_id AND a.geom && b.geom
                ), clear_layers AS MATERIALIZED (
                    SELECT epoch, class_id, ST_CollectionExtract(ST_Difference(c.geom, a.geom), 3) AS geom
                    FROM class_layers c CROSS JOIN ambiguous a
                ), paired AS MATERIALIZED (
                    SELECT a.class_id AS from_class, b.class_id AS to_class,
                        ST_CollectionExtract(ST_Intersection(a.geom, b.geom), 3) AS geom
                    FROM clear_layers a JOIN clear_layers b ON a.epoch = 0 AND b.epoch = 1 AND a.geom && b.geom
                )
                """;

    public ObjectNode compare(Period first, Period second, double minArea) {
        return queryPairedLayers(first, second, """
                , totals AS (
                    SELECT from_class, to_class, fn_survey_area_m2(geom) AS area FROM paired
                    WHERE NOT ST_IsEmpty(geom)
                ), known AS (
                    SELECT COALESCE(ST_Union(geom), ST_GeomFromText('MULTIPOLYGON EMPTY', 4326)) AS geom FROM paired
                ), unclassified AS (
                    SELECT ST_CollectionExtract(ST_Difference(ST_Difference(s.geom, a.geom), k.geom), 3) AS geom
                    FROM common_scope s CROSS JOIN ambiguous a CROSS JOIN known k
                ), patch_geometry AS (
                    SELECT from_class, to_class, (ST_Dump(geom)).geom AS geom FROM paired
                    WHERE from_class <> to_class AND NOT ST_IsEmpty(geom)
                ), eligible AS MATERIALIZED (
                    SELECT from_class, to_class, geom, fn_survey_area_m2(geom) AS area FROM patch_geometry
                    WHERE fn_survey_area_m2(geom) >= ?
                ), ranked AS (
                    SELECT *, row_number() OVER (ORDER BY area DESC, from_class, to_class, ST_XMin(geom), ST_YMin(geom)) AS id
                    FROM eligible
                    ORDER BY id LIMIT ?
                )
                SELECT jsonb_build_object(
                    'common_area_m2', COALESCE(fn_survey_area_m2(s.geom), 0),
                    'unchanged_area_m2', COALESCE((SELECT sum(area) FROM totals WHERE from_class = to_class), 0),
                    'changed_area_m2', COALESCE((SELECT sum(area) FROM totals WHERE from_class <> to_class), 0),
                    'unclassified_area_m2', COALESCE(fn_survey_area_m2(u.geom), 0),
                    'ambiguous_area_m2', fn_survey_area_m2(a.geom),
                    'baseline_scope_revision', s.baseline_revision,
                    'comparison_scope_revision', s.comparison_revision,
                    'scope', ST_AsGeoJSON(s.geom, 8)::jsonb,
                    'unclassified', CASE WHEN ST_IsEmpty(u.geom) THEN NULL ELSE ST_AsGeoJSON(u.geom, 8)::jsonb END,
                    'ambiguous', CASE WHEN ST_IsEmpty(a.geom) THEN NULL ELSE ST_AsGeoJSON(a.geom, 8)::jsonb END,
                    'class_matrix', COALESCE((
                        SELECT jsonb_agg(jsonb_build_object('from_class', from_class, 'to_class', to_class, 'area_m2', area)
                                         ORDER BY from_class, to_class)
                        FROM totals WHERE area > 0
                    ), '[]'::jsonb),
                    'transitions', COALESCE((
                        SELECT jsonb_agg(jsonb_build_object('from_class', from_class, 'to_class', to_class, 'area_m2', area)
                                         ORDER BY area DESC, from_class, to_class)
                        FROM totals WHERE area > 0 AND from_class <> to_class
                    ), '[]'::jsonb),
                    'patch_count', (SELECT count(*) FROM eligible),
                    'patches', COALESCE((
                        SELECT jsonb_agg(jsonb_build_object('id', id, 'from_class', from_class, 'to_class', to_class,
                          'area_m2', area, 'geometry', ST_AsGeoJSON(geom,8)::jsonb,
                          'point', jsonb_build_array(ST_X(ST_PointOnSurface(geom)), ST_Y(ST_PointOnSurface(geom))))
                          ORDER BY id) FROM ranked
                    ), '[]'::jsonb)
                )::text
                FROM common_scope s CROSS JOIN ambiguous a CROSS JOIN unclassified u
                """, minArea, MAP_LIMIT);
    }

    public enum MatrixSelection { PAIR, BASELINE, COMPARISON, NET, ALL }

    public ObjectNode matrixParcels(Period first, Period second, MatrixSelection selection,
                                    Integer fromClass, Integer toClass, Integer classId, int page, int pageSize) {
        return queryPairedLayers(first, second, """
                , filter AS (
                    SELECT ?::text AS mode, ?::int AS from_class, ?::int AS to_class, ?::int AS class_id
                ), parts AS (
                    SELECT p.from_class, p.to_class, part.geom,
                           (p.from_class * 10 + p.to_class)::bigint * 4294967296 + COALESCE(part.path[1], 1) AS id
                    FROM paired p CROSS JOIN filter f
                    CROSS JOIN LATERAL ST_Dump(p.geom) part
                    WHERE CASE f.mode
                        WHEN 'PAIR' THEN p.from_class = f.from_class AND p.to_class = f.to_class
                        WHEN 'BASELINE' THEN p.from_class = f.class_id
                        WHEN 'COMPARISON' THEN p.to_class = f.class_id
                        WHEN 'NET' THEN p.from_class <> p.to_class AND f.class_id IN (p.from_class, p.to_class)
                        ELSE f.mode = 'ALL'
                    END
                ), measured AS MATERIALIZED (
                    SELECT id, from_class, to_class, geom, fn_survey_area_m2(geom) AS area
                    FROM parts
                ), page_rows AS (
                    SELECT *, ST_PointOnSurface(geom) AS point
                    FROM measured WHERE area > 0
                    ORDER BY area DESC, id
                    LIMIT ? OFFSET ?
                )
                SELECT jsonb_build_object(
                    'common_area_m2', COALESCE(fn_survey_area_m2(s.geom), 0),
                    'baseline_scope_revision', s.baseline_revision,
                    'comparison_scope_revision', s.comparison_revision,
                    'total', (SELECT count(*) FROM measured WHERE area > 0),
                    'page', ?::int,
                    'page_size', ?::int,
                    'items', COALESCE((
                        SELECT jsonb_agg(jsonb_build_object('id', id, 'from_class', from_class, 'to_class', to_class,
                            'area_m2', area, 'geometry', ST_AsGeoJSON(geom, 12)::jsonb,
                            'point', jsonb_build_array(ST_X(point), ST_Y(point))) ORDER BY area DESC, id)
                        FROM page_rows
                    ), '[]'::jsonb)
                )::text
                FROM common_scope s
                """, selection.name(), fromClass, toClass, classId, pageSize, (page - 1L) * pageSize, page, pageSize);
    }

    private ObjectNode queryPairedLayers(Period first, Period second, String projection, Object... arguments) {
        var parameters = new ArrayList<>();
        Collections.addAll(parameters, first.taskId(), first.version(), first.scopeRevision(), first.imageId(),
                second.taskId(), second.version(), second.scopeRevision(), second.imageId());
        Collections.addAll(parameters, arguments);
        String result = jdbc.queryForObject(PAIRED_LAYERS_SQL + projection, String.class, parameters.toArray());
        try {
            return (ObjectNode) json.readTree(result);
        } catch (JsonProcessingException e) {
            throw ApiException.internalError();
        }
    }
}
