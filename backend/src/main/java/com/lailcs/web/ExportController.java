package com.lailcs.web;

import com.lailcs.common.TaskState;
import com.lailcs.domain.Rows.TaskRow;
import com.lailcs.dto.StatsDtos.ReportOut;
import com.lailcs.dto.StatsDtos.ReportRequest;
import com.lailcs.repo.PolygonRepository;
import com.lailcs.security.AuthPrincipal;
import com.lailcs.security.CurrentUser;
import com.lailcs.service.ExportService;
import com.lailcs.service.ReportService;
import com.lailcs.service.TaskService;
import org.springframework.core.io.ByteArrayResource;
import org.springframework.core.io.FileSystemResource;
import org.springframework.core.io.Resource;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.UUID;

/** 契约 §4.7：导出三格式 + PDF 报告。 */
@RestController
@RequestMapping("/api/v1/tasks/{taskId}")
public class ExportController {

    private final ExportService export;
    private final ReportService reports;
    private final PolygonRepository polygons;
    private final TaskService tasks;

    public ExportController(ExportService export, ReportService reports,
                            PolygonRepository polygons, TaskService tasks) {
        this.export = export;
        this.reports = reports;
        this.polygons = polygons;
        this.tasks = tasks;
    }

    @GetMapping("/export")
    public ResponseEntity<Resource> export(@CurrentUser AuthPrincipal principal,
                                           @PathVariable UUID taskId,
                                           @RequestParam(defaultValue = "geojson") String format,
                                           @RequestParam(defaultValue = "EPSG:4326") String crs,
                                           @RequestParam(required = false) Integer version,
                                           @RequestParam(required = false) String bbox,
                                           @RequestParam(required = false) String ids) {
        TaskRow task = tasks.getForView(principal, taskId);
        TaskState.ensureAction(task, "read_result");
        int v = version == null ? task.currentVersion() : version;
        var rows = polygons.listByVersion(taskId, v, parseBbox(bbox), null);
        if (ids != null && !ids.isBlank()) {
            var wanted = java.util.Arrays.stream(ids.split(",")).map(String::trim).filter(s -> !s.isEmpty())
                    .map(UUID::fromString).toList();
            rows = rows.stream().filter(r -> wanted.contains(r.featureId())).toList();
        }
        ExportService.ExportResult result = export.export(format, task.name(), v, rows, crs);
        return ResponseEntity.ok()
                .contentType(MediaType.parseMediaType(result.mediaType()))
                .header("Content-Disposition", ExportService.contentDisposition(result.filename()))
                .body(new ByteArrayResource(result.body()));
    }

    @PostMapping("/report")
    public ResponseEntity<ReportOut> createReport(@CurrentUser AuthPrincipal principal,
                                                  @PathVariable UUID taskId,
                                                  @RequestBody(required = false) ReportRequest body) {
        TaskRow task = tasks.getForView(principal, taskId);
        // 报告是"结果"的呈现：只有 reviewing/done 才允许出（与查看多边形、统计、导出同一道门）
        com.lailcs.common.TaskState.ensureAction(task, "read_result");
        ReportRequest req = body == null ? new ReportRequest(null, null) : body;
        int v = req.version() == null ? task.currentVersion() : req.version();
        if (v < 1 || v > task.currentVersion()) {
            throw com.lailcs.common.ApiException.validationError("请选择任务已有的成果版本", null);
        }
        ReportOut out = reports.create(task, v, req.mapSnapshot());
        return ResponseEntity.status(HttpStatus.ACCEPTED).body(out);
    }

    @GetMapping("/report/{reportId}")
    public ResponseEntity<?> getReport(@CurrentUser AuthPrincipal principal,
                                       @PathVariable UUID taskId,
                                       @PathVariable UUID reportId,
                                       @RequestParam(defaultValue = "0") String download) {
        tasks.getForView(principal, taskId);
        ReportOut out = reports.get(reportId);
        if (!taskId.equals(out.taskId())) {
            throw com.lailcs.common.ApiException.notFound("报告");
        }
        if ("1".equals(download) && "ready".equals(out.status())) {
            Path pdf = reports.path(reportId);
            if (!Files.exists(pdf)) {
                throw com.lailcs.common.ApiException.notFound("报告文件");
            }
            return ResponseEntity.ok()
                    .contentType(MediaType.APPLICATION_PDF)
                    .header("Content-Disposition", ExportService.contentDisposition("report.pdf"))
                    .body(new FileSystemResource(pdf));
        }
        return ResponseEntity.ok(out);
    }

    private double[] parseBbox(String text) {
        if (text == null || text.isBlank()) {
            return null;
        }
        String[] parts = text.split(",");
        if (parts.length != 4) {
            throw com.lailcs.common.ApiException.validationError("bbox 必须是 minLon,minLat,maxLon,maxLat", null);
        }
        double[] box = new double[4];
        for (int i = 0; i < 4; i++) {
            box[i] = Double.parseDouble(parts[i].trim());
        }
        return box;
    }
}
