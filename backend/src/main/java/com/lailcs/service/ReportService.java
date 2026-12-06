package com.lailcs.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.lailcs.common.ApiException;
import com.lailcs.common.Classes;
import com.lailcs.config.AppProperties;
import com.lailcs.domain.Rows.ImageRow;
import com.lailcs.domain.Rows.TaskRow;
import com.lailcs.dto.StatsDtos.ReportOut;
import com.lailcs.repo.ImageRepository;
import com.lailcs.repo.StatsRepository;
import com.lailcs.repo.StatsRepository.StatsRow;
import com.lowagie.text.Document;
import com.lowagie.text.Element;
import com.lowagie.text.Font;
import com.lowagie.text.PageSize;
import com.lowagie.text.Paragraph;
import com.lowagie.text.Phrase;
import com.lowagie.text.pdf.BaseFont;
import com.lowagie.text.pdf.PdfPCell;
import com.lowagie.text.pdf.PdfPTable;
import com.lowagie.text.pdf.PdfWriter;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.io.FileOutputStream;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.Duration;
import java.util.List;
import java.util.UUID;

/**
 * PDF 报告。
 *
 * <p>报告状态不建表：一次报告就是"一个文件 + 一个 Redis 键"，7 天后自动过期
 * （契约 §4.7 的 Report 数据结构决定了它不需要参与版本/审计）。
 *
 * <p>中文依赖字体：OpenPDF 自带的 Helvetica 没有中文字形，容器里也没有 CJK 字体时
 * 会退化成英文 key（building/road/...），保证报告永远能生成而不是 500。
 */
@Service
public class ReportService {

    private static final Logger log = LoggerFactory.getLogger(ReportService.class);
    private static final String KEY = "report:";
    /** 打包在 jar 里的中文字体，见 resources/fonts/。 */
    private static final String CJK_FONT_RESOURCE = "/fonts/NotoSansSC-Regular.otf";

    private final StringRedisTemplate redis;
    private final StatsRepository stats;
    private final ImageRepository images;
    private final AppProperties props;
    private final ObjectMapper json;

    public ReportService(StringRedisTemplate redis, StatsRepository stats, ImageRepository images,
                         AppProperties props, ObjectMapper json) {
        this.redis = redis;
        this.stats = stats;
        this.images = images;
        this.props = props;
        this.json = json;
    }

    public ReportOut create(TaskRow task, int version, String mapSnapshot) {
        UUID reportId = UUID.randomUUID();
        ObjectNode node = json.createObjectNode();
        node.put("id", reportId.toString());
        node.put("task_id", task.id().toString());
        node.put("version", version);
        node.put("status", "pending");
        node.put("created_at", java.time.OffsetDateTime.now().toString());
        store(reportId, node);
        // 同步生成：报告只有一页表格，几毫秒完成，省掉一个 worker 队列
        try {
            Path file = path(reportId);
            Files.createDirectories(file.getParent());
            buildPdf(task, version, file, mapSnapshot);
            node.put("status", "ready");
            node.put("download_url", "/api/v1/tasks/" + task.id() + "/report/" + reportId + "?download=1");
            store(reportId, node);
        } catch (Exception e) {
            log.error("生成报告失败 report={}", reportId, e);
            node.put("status", "failed");
            node.put("error", String.valueOf(e.getMessage()));
            store(reportId, node);
        }
        return read(reportId);
    }

    public ReportOut get(UUID reportId) {
        return read(reportId);
    }

    public Path path(UUID reportId) {
        return Path.of(props.getReportDir(), reportId + ".pdf");
    }

    private ReportOut read(UUID reportId) {
        String text = redis.opsForValue().get(KEY + reportId);
        if (text == null) {
            throw ApiException.notFound("报告");
        }
        try {
            JsonNode node = json.readTree(text);
            return new ReportOut(reportId, UUID.fromString(node.path("task_id").asText()),
                    node.path("version").asInt(), node.path("status").asText(),
                    node.hasNonNull("download_url") ? node.path("download_url").asText() : null,
                    node.hasNonNull("error") ? node.path("error").asText() : null,
                    java.time.OffsetDateTime.parse(node.path("created_at").asText()));
        } catch (Exception e) {
            throw ApiException.internalError();
        }
    }

    private void store(UUID reportId, ObjectNode node) {
        redis.opsForValue().set(KEY + reportId, node.toString(), Duration.ofDays(7));
    }

    // ---------------- PDF ----------------

    @Transactional(readOnly = true)
    public void buildPdf(TaskRow task, int version, Path out, String mapSnapshot) throws Exception {
        Font title = font(18, Font.BOLD);
        Font body = font(11, Font.NORMAL);
        Font head = font(11, Font.BOLD);

        Document doc = new Document(PageSize.A4, 48, 48, 54, 48);
        PdfWriter.getInstance(doc, new FileOutputStream(out.toFile()));
        doc.open();
        Paragraph p = new Paragraph("地表覆盖调查报告", title);
        p.setAlignment(Element.ALIGN_CENTER);
        doc.add(p);
        doc.add(new Paragraph(" ", body));

        PdfPTable info = new PdfPTable(new float[]{1.2f, 2.8f});
        info.setWidthPercentage(100);
        addRow(info, "任务名称", task.name(), head, body);
        addRow(info, "任务 ID", task.id().toString(), head, body);
        addRow(info, "版本", "v" + version, head, body);
        addRow(info, "状态", task.status(), head, body);
        addRow(info, "生成时间", java.time.OffsetDateTime.now().toString(), head, body);
        doc.add(info);

        // 地图截图（选填）：前端把当前地图 canvas 转 base64 PNG 传进来，直接嵌进报告
        byte[] snapshot = decodeSnapshot(mapSnapshot);
        if (snapshot != null) {
            try {
                com.lowagie.text.Image img = com.lowagie.text.Image.getInstance(snapshot);
                img.scaleToFit(500, 320);
                img.setAlignment(Element.ALIGN_CENTER);
                doc.add(new Paragraph("调查区域示意图", head));
                doc.add(img);
                doc.add(new Paragraph(" ", body));
            } catch (Exception e) {
                log.warn("地图截图解析失败，忽略该图: {}", e.toString());
            }
        }

        List<ImageRow> imgs = images.listByTask(task.id());
        doc.add(new Paragraph("影像清单（" + imgs.size() + " 张）", head));
        PdfPTable imageTable = new PdfPTable(new float[]{2.4f, 1.2f, 1.2f, 1.2f});
        imageTable.setWidthPercentage(100);
        for (String h : new String[]{"文件名", "尺寸", "坐标系", "分辨率"}) {
            imageTable.addCell(cell(h, head));
        }
        for (ImageRow img : imgs) {
            imageTable.addCell(cell(img.filename(), body));
            imageTable.addCell(cell(img.width() + "×" + img.height(), body));
            imageTable.addCell(cell(img.crs(), body));
            imageTable.addCell(cell(String.valueOf(img.resolutionM()), body));
        }
        doc.add(imageTable);
        doc.add(new Paragraph(" ", body));

        List<StatsRow> rows = stats.recalc(task.id(), version, null, null);
        double total = rows.stream().mapToDouble(StatsRow::areaM2).sum();
        doc.add(new Paragraph("面积统计（合计 " + String.format("%.2f", total) + " m²）", head));
        PdfPTable statTable = new PdfPTable(new float[]{1.1f, 1.9f, 1.5f, 1.3f, 1.0f});
        statTable.setWidthPercentage(100);
        for (String h : new String[]{"class_id", "类别", "面积 m²", "面积 亩", "占比"}) {
            statTable.addCell(cell(h, head));
        }
        for (StatsRow row : rows) {
            statTable.addCell(cell(String.valueOf(row.classId()), body));
            statTable.addCell(cell(Classes.cnName(row.classId()), body));
            statTable.addCell(cell(String.format("%.2f", row.areaM2()), body));
            statTable.addCell(cell(String.format("%.2f", row.areaMu()), body));
            statTable.addCell(cell(total <= 0 ? "0%" : String.format("%.1f%%", row.areaM2() / total * 100), body));
        }
        doc.add(statTable);
        doc.close();
    }

    /**
     * 解析前端传来的地图截图：接受纯 base64，也接受 data:image/png;base64,xxx 形式。
     * 空值返回 null（契约 §4.7 里 map_snapshot 是选填）。
     */
    private static byte[] decodeSnapshot(String raw) {
        if (raw == null || raw.isBlank()) {
            return null;
        }
        String text = raw.trim();
        int comma = text.indexOf(',');
        if (text.startsWith("data:") && comma > 0) {
            text = text.substring(comma + 1);
        }
        try {
            return java.util.Base64.getDecoder().decode(text);
        } catch (IllegalArgumentException e) {
            return null;
        }
    }

    private void addRow(PdfPTable table, String key, String value, Font head, Font body) {
        table.addCell(cell(key, head));
        table.addCell(cell(value == null ? "-" : value, body));
    }

    private PdfPCell cell(String text, Font font) {
        PdfPCell cell = new PdfPCell(new Phrase(text == null ? "" : text, font));
        cell.setPadding(4);
        return cell;
    }

    /**
     * 中文字体：优先用打包在 jar 里的 NotoSansSC（fonts/NotoSansSC-Regular.otf）。
     *
     * <p>为什么不直接用 "STSong-Light"：那是 PDF 阅读器内置的亚洲字体，OpenPDF 只写名字不嵌字体，
     * 一旦阅读器没有该字体就整页变方块/空白（Chrome 内置 PDF 阅读器基本必现）。
     * 自带 TTF/OTF 并用 IDENTITY_H + EMBEDDED 才能真正保证中文显示。
     * 只有 classpath 里找不到字体时，才退回 Helvetica（英文可读，中文会丢，但不 500）。
     */
    private Font font(float size, int style) {
        BaseFont bf = cjkFont();
        return bf == null ? new Font(Font.HELVETICA, size, style) : new Font(bf, size, style);
    }

    private static volatile BaseFont cjkCache;

    private static BaseFont cjkFont() {
        BaseFont local = cjkCache;
        if (local != null) {
            return local;
        }
        synchronized (ReportService.class) {
            if (cjkCache != null) {
                return cjkCache;
            }
            try (InputStream in = ReportService.class.getResourceAsStream(CJK_FONT_RESOURCE)) {
                if (in == null) {
                    log.warn("classpath 里没有 {}，PDF 中文将退化为英文类名", CJK_FONT_RESOURCE);
                    return null;
                }
                // BaseFont 需要文件路径：把 classpath 资源落到临时文件（进程内一次）
                Path tmp = Files.createTempFile("lailcs-cjk-", ".otf");
                tmp.toFile().deleteOnExit();
                Files.copy(in, tmp, StandardCopyOption.REPLACE_EXISTING);
                cjkCache = BaseFont.createFont(tmp.toString(), BaseFont.IDENTITY_H, BaseFont.EMBEDDED);
                return cjkCache;
            } catch (Exception e) {
                log.warn("加载中文字体失败，PDF 中文将退化为英文类名: {}", e.toString());
                return null;
            }
        }
    }
}
