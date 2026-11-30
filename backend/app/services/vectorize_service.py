"""【负责人 A】mask -> GeoJSON -> PostGIS 写库 (推理链路落库段)
要求:
- 输入: 7 类 mask(ndarray) + 每片的 window 仿射偏移
- cv2.findContours / shapely 矢量化 -> unary_union 合并跨片碎片(防止多边形数暴涨)
- 像素坐标 -> 地理坐标: 用 rasterio transform 做 affine 变换(坐标换算必须有单测!)
- 输出 GeoJSON list,交给 sp_commit_version 写库(source='ai')
"""
