package com.lailcs.service;

import com.lailcs.common.Classes;
import com.lailcs.domain.Rows.ImageRow;
import com.lailcs.repo.PolygonRepository.FeatureRow;
import org.geotools.geojson.geom.GeometryJSON;
import org.locationtech.jts.geom.Coordinate;
import org.locationtech.jts.geom.Envelope;
import org.locationtech.jts.geom.Geometry;
import org.locationtech.jts.geom.LineString;
import org.locationtech.jts.geom.Polygon;

import javax.imageio.ImageIO;
import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.Font;
import java.awt.RenderingHints;
import java.awt.geom.Path2D;
import java.awt.geom.Rectangle2D;
import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;

/** 绘制指定版本的图斑，尚未绘制图斑时显示可定位的影像范围。 */
final class ReportMapRenderer {

    private static final int WIDTH = 960;
    private static final int HEIGHT = 352;
    private static final Color INK = new Color(38, 56, 67);

    private ReportMapRenderer() {}

    private record Shape(Geometry geometry, Color color) {}

    static byte[] png(List<FeatureRow> rows, List<ImageRow> images) throws IOException {
        Envelope bounds = new Envelope();
        List<Shape> shapes = new ArrayList<>();
        var json = new GeometryJSON();
        for (FeatureRow row : rows) {
            Geometry geometry = json.read(row.geomJson());
            if (geometry.isEmpty()) continue;
            shapes.add(new Shape(geometry, Color.decode(Classes.color(row.classId()))));
            bounds.expandToInclude(geometry.getEnvelopeInternal());
        }

        List<Envelope> footprints = new ArrayList<>();
        if (shapes.isEmpty()) {
            for (ImageRow image : images) {
                if (image.minLon() == null || image.minLat() == null || image.maxLon() == null || image.maxLat() == null) continue;
                var footprint = new Envelope(image.minLon(), image.maxLon(), image.minLat(), image.maxLat());
                footprints.add(footprint);
                bounds.expandToInclude(footprint);
            }
        }
        if (bounds.isNull()) return null;

        double south = mercatorY(bounds.getMinY());
        double north = mercatorY(bounds.getMaxY());
        double scale = Math.min((WIDTH - 96) / Math.max(1e-9, Math.toRadians(bounds.getWidth())),
                (HEIGHT - 68) / Math.max(1e-9, north - south));
        var frame = new Frame(Math.toRadians(bounds.centre().x), (south + north) / 2, scale);
        var canvas = new BufferedImage(WIDTH, HEIGHT, BufferedImage.TYPE_INT_RGB);
        var graphics = canvas.createGraphics();
        try {
            graphics.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
            graphics.setColor(new Color(244, 247, 249));
            graphics.fillRect(0, 0, WIDTH, HEIGHT);
            graphics.setColor(new Color(218, 226, 232));
            graphics.drawRect(0, 0, WIDTH - 1, HEIGHT - 1);

            for (Envelope footprint : footprints) {
                double x = frame.x(footprint.getMinX());
                double y = frame.y(footprint.getMaxY());
                var box = new Rectangle2D.Double(x, y, frame.x(footprint.getMaxX()) - x, frame.y(footprint.getMinY()) - y);
                graphics.setColor(new Color(215, 229, 241));
                graphics.fill(box);
                graphics.setColor(new Color(49, 91, 124));
                graphics.draw(box);
            }
            for (Shape shape : shapes) {
                for (int i = 0; i < shape.geometry().getNumGeometries(); i++) {
                    if (!(shape.geometry().getGeometryN(i) instanceof Polygon polygon)) continue;
                    var path = new Path2D.Double(Path2D.WIND_EVEN_ODD);
                    frame.addRing(path, polygon.getExteriorRing());
                    for (int h = 0; h < polygon.getNumInteriorRing(); h++) {
                        frame.addRing(path, polygon.getInteriorRingN(h));
                    }
                    graphics.setColor(shape.color());
                    graphics.fill(path);
                    graphics.setColor(shape.color().darker());
                    graphics.draw(path);
                }
            }

            graphics.setColor(INK);
            graphics.setFont(new Font(Font.SANS_SERIF, Font.BOLD, 17));
            graphics.drawString("N", WIDTH - 28, 21);
            graphics.setStroke(new BasicStroke(2));
            int arrowX = WIDTH - 22;
            graphics.drawLine(arrowX, 27, arrowX, 47);
            graphics.drawLine(arrowX, 27, arrowX - 5, 34);
            graphics.drawLine(arrowX, 27, arrowX + 5, 34);
        } finally {
            graphics.dispose();
        }
        var bytes = new ByteArrayOutputStream();
        ImageIO.write(canvas, "png", bytes);
        return bytes.toByteArray();
    }

    private static double mercatorY(double lat) {
        double clamped = Math.max(-85.0511, Math.min(85.0511, lat));
        return Math.log(Math.tan(Math.PI / 4 + Math.toRadians(clamped) / 2));
    }

    private record Frame(double centerLon, double centerLat, double scale) {
        private double x(double lon) { return WIDTH / 2.0 + (Math.toRadians(lon) - centerLon) * scale; }
        private double y(double lat) { return HEIGHT / 2.0 - (mercatorY(lat) - centerLat) * scale; }

        private void addRing(Path2D path, LineString ring) {
            Coordinate[] points = ring.getCoordinates();
            if (points.length == 0) return;
            path.moveTo(x(points[0].x), y(points[0].y));
            for (int i = 1; i < points.length; i++) path.lineTo(x(points[i].x), y(points[i].y));
            path.closePath();
        }
    }
}
