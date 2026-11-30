"""【负责人 A】导出 (F8): GeoJSON / Shapefile / KML / PDF 报告
要求:
- GET /api/v1/tasks/{id}/export?format=geojson|shp|kml
- GET /api/v1/tasks/{id}/report (PDF,可降级——降级顺序见 改造方案.md)
- shp/kml 用 geopandas;导出范围支持 bbox 过滤
"""
