"""【负责人 B】GeoTIFF 流式切片 (F3 核心)
- rasterio open -> 1024x1024 Window,步长 512(50% 重叠) -> 反射 padding
- 每片记录 window 偏移(col_off,row_off) -> 交给矢量段换算地理坐标
- 参考 DroneSeg backend/services/segformer_service.py 的前向管线(只学思路,不复制代码)
"""
