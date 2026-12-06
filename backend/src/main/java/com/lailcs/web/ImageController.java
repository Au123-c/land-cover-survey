package com.lailcs.web;

import com.lailcs.dto.ImageDtos.ImageList;
import com.lailcs.dto.ImageDtos.ImageOut;
import com.lailcs.dto.ImageDtos.UploadResult;
import com.lailcs.security.AuthPrincipal;
import com.lailcs.security.CurrentUser;
import com.lailcs.service.ImageService;
import com.lailcs.service.TaskService;
import org.springframework.core.io.FileSystemResource;
import org.springframework.core.io.Resource;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.nio.file.Path;
import java.util.List;
import java.util.UUID;

/** 契约 §4.3：影像上传 / 列表 / 删除 / 预览。 */
@RestController
public class ImageController {

    private final ImageService images;
    private final TaskService tasks;

    public ImageController(ImageService images, TaskService tasks) {
        this.images = images;
        this.tasks = tasks;
    }

    @PostMapping("/api/v1/tasks/{taskId}/images")
    public ResponseEntity<UploadResult> upload(@CurrentUser AuthPrincipal principal,
                                               @PathVariable UUID taskId,
                                               @RequestParam("files") List<MultipartFile> files) throws IOException {
        tasks.getForEdit(principal, taskId, true);
        return ResponseEntity.status(HttpStatus.CREATED).body(images.upload(taskId, files));
    }

    @GetMapping("/api/v1/tasks/{taskId}/images")
    public ImageList list(@CurrentUser AuthPrincipal principal, @PathVariable UUID taskId) {
        tasks.getForView(principal, taskId);
        return new ImageList(images.list(taskId).stream().map(images::toImageOut).toList());
    }

    @DeleteMapping("/api/v1/images/{imageId}")
    public ResponseEntity<Void> delete(@CurrentUser AuthPrincipal principal, @PathVariable UUID imageId)
            throws IOException {
        var image = images.get(imageId);
        tasks.getForEdit(principal, image.taskId(), true);
        images.delete(imageId);
        return ResponseEntity.status(HttpStatus.NO_CONTENT).build();
    }

    /**
     * 预览图。Leaflet 的 ImageOverlay 不能带自定义头，所以这里额外接受 ?token=，
     * 其余接口一律只认 Authorization（契约 §4.3）。
     */
    @GetMapping("/api/v1/images/{imageId}/preview")
    public ResponseEntity<Resource> preview(@PathVariable UUID imageId) {
        var image = images.get(imageId);
        if (image.previewPath() == null) {
            throw com.lailcs.common.ApiException.notFound("预览图");
        }
        Path path = Path.of(image.previewPath());
        if (!java.nio.file.Files.exists(path)) {
            throw com.lailcs.common.ApiException.notFound("预览图");
        }
        return ResponseEntity.ok()
                .contentType(MediaType.IMAGE_PNG)
                .body(new FileSystemResource(path));
    }
}
