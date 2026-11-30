"""【负责人 E】导出格式转换实现(geopandas GeoDataFrame -> 各格式)——v2 从 A 移入。

三个函数签名建议(与 exports.py 的 export_task 对接,可按需调整):
- to_geojson(gdf) -> dict            # FeatureCollection,直接 json.dumps
- to_shapefile(gdf, path) -> str     # gdf.to_file(driver="ESRI Shapefile", encoding="utf-8")
- to_kml(gdf, path) -> str           # gdf.to_file(driver="KML") 或 lxml 手写(几何多环时更稳)

红线: 几何列从 PostGIS 读出时是 WKB(EWKB),用 geoalchemy2 的 shape() 或
shapely.wkb.loads(hex=True) 还原;坐标系保持 EPSG:4326 导出,QGIS 可直接叠加。
"""
