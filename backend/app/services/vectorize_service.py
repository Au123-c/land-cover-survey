"""mask -> GeoJSON。mask 编码 0..6，+1 偏移在本函数统一完成。"""
from collections import defaultdict
import numpy as np
from rasterio.features import shapes
from rasterio.transform import Affine
from shapely.geometry import MultiPolygon, shape, mapping
from shapely.ops import unary_union

def mask_to_features(mask: np.ndarray, transform: Affine, source: str = "ai") -> list[dict]:
    groups = defaultdict(list)
    for geom, value in shapes(mask.astype(np.int16), mask=mask >= 0, transform=transform):
        groups[int(value)].append(shape(geom))
    result = []
    for raw_id, geometries in groups.items():
        merged = unary_union(geometries).buffer(0)
        if merged.is_empty: continue
        if merged.geom_type == "Polygon": merged = MultiPolygon([merged])
        if merged.geom_type != "MultiPolygon": continue
        result.append({"class_id": raw_id + 1, "confidence": None, "source": source, "geometry": mapping(merged)})
    return result

def merge_fragments(features: list[dict]) -> list[dict]:
    groups = defaultdict(list)
    for feature in features: groups[feature["class_id"]].append(shape(feature["geometry"]))
    result = []
    for class_id, geometries in groups.items():
        merged = unary_union(geometries).buffer(0)
        if merged.geom_type == "Polygon": merged = MultiPolygon([merged])
        if not merged.is_empty: result.append({"class_id":class_id,"confidence":None,"source":"ai","geometry":mapping(merged)})
    return result

def pixel_to_geo(coords, transform):
    return [tuple(transform * (col, row)) for row, col in coords]
