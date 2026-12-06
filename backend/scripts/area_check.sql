-- 面积口径对照脚本（B1 自测清单第 5 条的证据来源）
--
-- 背景：guide 原方案用 ST_Area(ST_Transform(g, 4526)) 算面积。EPSG:4526 是
-- CGCS2000 / 3 度带第 38 带（中央经线 114°E），离中央经线越远投影变形越大，
-- 面积会系统性偏大。实测同一 0.01°×0.01° 方块：
--     114°E 30.5°N（中央经线附近）  +0.00%
--     120°E 30°N  （杭州）          +0.83%
--     100°E 25°N  （昆明）          +5.08%
--      87.6°E 43.8°N（乌鲁木齐）    +11.52%
-- 因此 v1.0 把 fn_area_m2 定成椭球面积 ST_Area(g::geography)，
-- 投影面积单独保留为 fn_area_m2_projected，只作对照/特殊用途。
--
-- 用法：docker exec -i lailcs-db-1 psql -U lailcs -d lailcs -v ON_ERROR_STOP=1 -f -
-- 期望：diff_pct 全为 0.00（fn_area_m2 与 geography 完全一致）。

WITH sites(label, lon, lat) AS (
    VALUES ('114E 30.5N 中央经线', 114.0, 30.5),
           ('120E 30N 杭州',       120.0, 30.0),
           ('100E 25N 昆明',       100.0, 25.0),
           ('87.6E 43.8N 乌鲁木齐', 87.6, 43.8)
), boxes AS (
    SELECT label,
           ST_SetSRID(ST_MakeEnvelope(lon - 0.005, lat - 0.005,
                                      lon + 0.005, lat + 0.005, 4326), 4326) AS geom
      FROM sites
)
SELECT label,
       round(fn_area_m2(geom)::numeric, 1)                AS area_fn_m2,
       round(ST_Area(geom::geography)::numeric, 1)        AS area_geog_m2,
       round(fn_area_m2_projected(geom)::numeric, 1)      AS area_4526_m2,
       round((100.0 * (fn_area_m2_projected(geom) - ST_Area(geom::geography))
              / ST_Area(geom::geography))::numeric, 2)    AS proj_diff_pct,
       round((100.0 * (fn_area_m2(geom) - ST_Area(geom::geography))
              / ST_Area(geom::geography))::numeric, 2)    AS fn_diff_pct
  FROM boxes;
