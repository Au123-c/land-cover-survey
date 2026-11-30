"""【负责人 B】mask -> GeoJSON(推理链路落库段)——签名已定,只填 TODO。
(v2 再平衡: 矢量化是 mask 的下游,与 tile.py 同属 rasterio/shapely 技术栈,归 B)
输出直接喂 sp_commit_version 的 p_polygons,格式见 00-handoff-formats.md §2。
"""
import numpy as np
from rasterio.transform import Affine


def mask_to_features(mask: np.ndarray, transform: Affine,
                     source: str = "ai") -> list[dict]:
    """单个(或拼接后的)mask -> GeoJSON features 列表。

    TODO(A) 步骤:
    1) 逐类提二值图 -> cv2.findContours(或 rasterio.features.shapes)
    2) 轮廓 -> shapely Polygon -> buffer(0) 修自交 -> MultiPolygon 化
    3) pixel_to_geo() 换算成 EPSG:4326 地理坐标
    4) class_id 已是 SQL 编码(mmseg 0..6 +1 在推理侧做完,本函数只认 SQL 编码)
    返回: [{"class_id": 2, "confidence": None, "source": "ai", "geometry": {...}}]
    """
    raise NotImplementedError("TODO by A")


def merge_fragments(features: list[dict]) -> list[dict]:
    """跨片碎片合并(滑窗 50% 重叠必然产生碎片)。
    TODO(A): 同类多边形 shapely.unary_union 后重新 MultiPolygon 化。
    不做这步: 单屏多边形数暴涨,F4 性能指标直接崩。"""
    raise NotImplementedError("TODO by A")


def pixel_to_geo(coords: list[tuple[float, float]], transform: Affine) -> list[tuple[float, float]]:
    """像素行列 -> 地理坐标(EPSG:4326)。必须写单测(与 00-collaboration DoD 绑定)。
    TODO(A): rasterio.transform.xy(transform, row, col)。"""
    raise NotImplementedError("TODO by A")
