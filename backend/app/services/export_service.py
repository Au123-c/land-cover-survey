"""导出（契约 28）：GeoJSON / Shapefile / KML，以及 PDF 报告用的数据。

属性字段固定 10 个短名（契约 §4.7）：poly_id, cls_id, cls_name, conf, source,
area_m2, area_mu, version, mod_by, mod_at。
"""
import json
import shutil
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import quote
from uuid import UUID
from xml.sax.saxutils import escape

from sqlalchemy.orm import Session

from app.constants import CHANGE_TYPES, CLASSES
from app.errors import validation_error
from app.schemas import PolygonFeature
from app.services import polygon_service

EXPORT_FIELDS = [
    "poly_id",
    "cls_id",
    "cls_name",
    "conf",
    "source",
    "area_m2",
    "area_mu",
    "version",
    "mod_by",
    "mod_at",
]

EXT = {"geojson": "geojson", "shapefile": "shp", "kml": "kml"}
MEDIA = {
    "geojson": "application/geo+json",
    "shapefile": "application/zip",
    "kml": "application/vnd.google-earth.kml+xml",
}


def content_disposition(filename: str) -> str:
    """RFC 5987：中文任务名必须走 filename*，否则浏览器存成乱码。"""
    ascii_fallback = filename.encode("ascii", "ignore").decode() or "export"
    return (
        f'attachment; filename="{ascii_fallback}"; '
        f"filename*=UTF-8''{quote(filename)}"
    )


def _props(feature: PolygonFeature) -> dict:
    p = feature.properties
    return {
        "poly_id": str(p.id),
        "cls_id": int(p.class_id),
        "cls_name": CLASSES.get(int(p.class_id), ("unknown", "未知", "#000000"))[1],
        "conf": None if p.confidence is None else round(float(p.confidence), 4),
        "source": p.source,
        "area_m2": round(float(p.area_m2), 2),
        "area_mu": round(float(p.area_mu), 4),
        "version": int(p.updated_in_version),
        "mod_by": p.modified_by.username if p.modified_by else None,
        "mod_at": p.modified_at.isoformat() if p.modified_at else None,
    }


def _reproject(geometry: dict, dst_crs: str) -> dict:
    """仅支持 4326 ↔ 4526（导出的两种合法取值）。"""
    from pyproj import Transformer

    transformer = Transformer.from_crs("EPSG:4326", dst_crs, always_xy=True)

    def walk(coords):
        if isinstance(coords[0], (int, float)):
            x, y = transformer.transform(coords[0], coords[1])
            return [round(x, 3), round(y, 3)]
        return [walk(c) for c in coords]

    return {"type": geometry["type"], "coordinates": walk(geometry["coordinates"])}


def export(
    db: Session,
    task,
    *,
    fmt: str = "geojson",
    version: int | None = None,
    bbox: list[float] | None = None,
    ids: list[UUID] | None = None,
    crs: str = "EPSG:4326",
) -> tuple[Path, str, str, Path]:
    """返回 (临时目录, 文件名, media_type, 文件路径)；调用方负责 BackgroundTask 清理。"""
    fmt = (fmt or "geojson").lower()
    if fmt not in EXT:
        raise validation_error("format 只能是 geojson、shapefile 或 kml")
    if crs not in ("EPSG:4326", "EPSG:4526"):
        raise validation_error("crs 只能是 EPSG:4326 或 EPSG:4526")
    if fmt == "kml" and crs != "EPSG:4326":
        raise validation_error("KML 只支持 EPSG:4326", [{"field": "crs", "message": "KML 仅 4326"}])

    target_version = int(version if version is not None else task.current_version)
    features = polygon_service.list_features(
        db, task.id, target_version, bbox=bbox, ids=ids
    )

    tmpdir = Path(tempfile.mkdtemp(prefix="laics-export-"))
    stem = f"{task.name}_v{target_version}"
    filename = f"{stem}.{EXT[fmt]}"

    if fmt == "geojson":
        payload = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "id": str(f.properties.id),
                    "geometry": (
                        f.geometry if crs == "EPSG:4326" else _reproject(f.geometry, crs)
                    ),
                    "properties": _props(f),
                }
                for f in features
            ],
        }
        path = tmpdir / filename
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return tmpdir, filename, MEDIA["geojson"], path

    if fmt == "shapefile":
        import geopandas as gpd

        rows = []
        geoms = []
        from shapely.geometry import shape

        for f in features:
            rows.append(_props(f))
            geom = shape(f.geometry)
            geoms.append(geom if crs == "EPSG:4326" else shape(_reproject(f.geometry, crs)))
        gdf = gpd.GeoDataFrame(rows, geometry=geoms, crs=crs)
        shp_dir = tmpdir / "shp"
        shp_dir.mkdir()
        gdf.to_file(shp_dir / "export.shp", driver="ESRI Shapefile", encoding="utf-8")
        # GeoPandas 的 .cpg 默认写 ASCII，这里强制 UTF-8，否则 QGIS 中文乱码
        cpg = shp_dir / "export.cpg"
        cpg.write_text("UTF-8", encoding="ascii")
        zip_path = tmpdir / filename
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for item in sorted(shp_dir.iterdir()):
                zf.write(item, arcname=item.name)
        shutil.rmtree(shp_dir, ignore_errors=True)
        return tmpdir, filename, MEDIA["shapefile"], zip_path

    # KML
    path = tmpdir / filename
    _write_kml(path, task, features, target_version)
    return tmpdir, filename, MEDIA["kml"], path


_KML_STYLE = """  <Style id="c{cid}">
    <LineStyle><color>ff000000</color><width>1</width></LineStyle>
    <PolyStyle><color>7f{color}</color></PolyStyle>
  </Style>
"""


def _kml_color(hex_color: str) -> str:
    """#RRGGBB → KML 的 aabbggrr。"""
    h = hex_color.lstrip("#")
    return f"{h[4:6]}{h[2:4]}{h[0:2]}"


def _write_kml(path: Path, task, features: list[PolygonFeature], version: int) -> None:
    used = sorted({int(f.properties.class_id) for f in features})
    styles = "".join(
        _KML_STYLE.format(
            cid=cid, color=_kml_color(CLASSES.get(cid, ("", "", "#D9D9D9"))[2])
        )
        for cid in used
    )
    placemarks = []
    for f in features:
        p = f.properties
        coords = _kml_coords(f.geometry)
        name = f"{CLASSES.get(int(p.class_id), ('unknown', '未知', '#000000'))[1]} {round(float(p.area_m2), 1)}m2"
        placemarks.append(
            f"""    <Placemark>
      <name>{escape(name)}</name>
      <styleUrl>#c{int(p.class_id)}</styleUrl>
      <description><![CDATA[poly_id={p.id} cls_id={int(p.class_id)} area_m2={round(float(p.area_m2), 2)} source={p.source} version={int(p.updated_in_version)}]]></description>
      <Polygon><outerBoundaryIs><LinearRing><coordinates>{coords}</coordinates></LinearRing></outerBoundaryIs></Polygon>
    </Placemark>
"""
        )
    body = f"""<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2">
  <Document>
    <name>{escape(task.name)}</name>
    <description><![CDATA[版本 v{version}，图斑 {len(features)} 个]]></description>
{styles}{''.join(placemarks)}  </Document>
</kml>
"""
    path.write_text(body, encoding="utf-8")


def _kml_coords(geometry: dict) -> str:
    def rings(coords):
        if coords and isinstance(coords[0][0], (int, float)):
            yield coords
        else:
            for c in coords:
                yield from rings(c)

    parts = []
    for ring in rings(geometry["coordinates"]):
        parts.append(" ".join(f"{x},{y},0" for x, y in ring))
    return " ".join(parts)


def report_data(db: Session, task, version: int | None) -> dict:
    """PDF 报告用：任务信息 + 面积表 + 版本/审核记录。"""
    from sqlalchemy import select

    from app.db.models import Image, Review, User, Version
    from app.services import stats_service, task_service

    target = int(version if version is not None else task.current_version)
    stats = stats_service.get_stats(db, task, version=target)
    task_out = task_service.to_task_schema(db, task)
    images = list(
        db.execute(select(Image).where(Image.task_id == task.id)).scalars()
    )
    versions = list(
        db.execute(
            select(Version)
            .where(Version.task_id == task.id)
            .order_by(Version.version.asc())
        ).scalars()
    )
    reviews = list(
        db.execute(
            select(Review, User)
            .join(User, User.id == Review.reviewer_id)
            .where(Review.task_id == task.id)
            .order_by(Review.created_at.asc())
        ).all()
    )
    return {
        "task": task_out,
        "version": target,
        "stats": stats,
        "images": images,
        "versions": versions,
        "reviews": reviews,
    }
