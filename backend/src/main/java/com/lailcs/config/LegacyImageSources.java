package com.lailcs.config;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import org.springframework.transaction.support.TransactionTemplate;

/** Recover the image of old AI features from the original callback payloads.
 * Entire tasks are processed atomically. Missing files and matches from multiple
 * images stay unassigned so that same-footprint surveys are never conflated.
 */
@Component
@ConditionalOnProperty(name="app.auto-init-db", havingValue="true", matchIfMissing=true)
@Order(Ordered.HIGHEST_PRECEDENCE + 1)
public class LegacyImageSources implements ApplicationRunner {
    private static final Logger log = LoggerFactory.getLogger(LegacyImageSources.class);
    private final JdbcTemplate jdbc;
    private final TransactionTemplate transactions;

    public LegacyImageSources(JdbcTemplate jdbc, TransactionTemplate transactions) {
        this.jdbc = jdbc;
        this.transactions = transactions;
    }

    @Override
    public void run(ApplicationArguments args) {
        List<UUID> tasks = jdbc.queryForList("""
                SELECT DISTINCT p.task_id FROM polygons p WHERE p.source='ai'
                AND NOT EXISTS (SELECT 1 FROM polygon_image_sources s WHERE s.feature_id=p.feature_id)
                """, UUID.class);
        for (UUID task : tasks) {
            try {
                transactions.executeWithoutResult(status -> recover(task));
            } catch (RuntimeException ex) {
                log.warn("Historical image attribution unavailable for task {}: {}", task, ex.getMessage());
            }
        }
    }

    private record FileResult(UUID image, String path) {}

    private void recover(UUID task) {
        var files = jdbc.query("""
                SELECT image_id,result_path FROM inferences WHERE task_id=? AND status='succeeded'
                """,(rs,n)->new FileResult(rs.getObject(1,UUID.class),rs.getString(2)),task);
        if (files.isEmpty()) return;
        jdbc.execute("""
                CREATE TEMP TABLE parcel_source_matches(feature_id uuid,image_id uuid)
                ON COMMIT DROP""");
        for (FileResult file : files) {
            if (file.path()==null || !Files.isRegularFile(Path.of(file.path()))) return;
            String payload;
            try {
                payload = Files.readString(Path.of(file.path()));
            } catch (IOException ex) {
                throw new IllegalStateException("无法读取原始影像图斑",ex);
            }
            jdbc.update("""
                    WITH raw AS MATERIALIZED (
                        SELECT ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(f->'geometry'),4326)) g,
                               (f->'properties'->>'class_id')::smallint cls,
                               (f->'properties'->>'confidence')::real conf
                          FROM jsonb_array_elements(?::jsonb->'features') f
                    )
                    INSERT INTO parcel_source_matches
                    SELECT DISTINCT p.feature_id, ?::uuid FROM raw r JOIN polygons p
                      ON p.task_id=? AND p.source='ai' AND p.class_id=r.cls
                      AND p.confidence IS NOT DISTINCT FROM r.conf
                      AND p.geometry && r.g AND ST_Equals(p.geometry,r.g)
                      AND NOT EXISTS (SELECT 1 FROM polygon_image_sources s WHERE s.feature_id=p.feature_id)
                    """,payload,file.image(),task);
        }
        jdbc.update("""
                INSERT INTO polygon_image_sources(task_id,feature_id,image_id)
                SELECT ?, feature_id,(array_agg(image_id))[1] FROM parcel_source_matches
                GROUP BY feature_id HAVING count(DISTINCT image_id)=1 ON CONFLICT DO NOTHING
                """,task);
    }
}
