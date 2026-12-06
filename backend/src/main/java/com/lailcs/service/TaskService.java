package com.lailcs.service;

import com.lailcs.common.ApiException;
import com.lailcs.common.TaskState;
import com.lailcs.domain.Rows.ReviewRow;
import com.lailcs.domain.Rows.TaskRow;
import com.lailcs.dto.AuthDtos.PageResult;
import com.lailcs.dto.AuthDtos.ReviewRecordOut;
import com.lailcs.dto.AuthDtos.UserBrief;
import com.lailcs.dto.TaskDtos.ReviewIn;
import com.lailcs.dto.TaskDtos.SubmitIn;
import com.lailcs.dto.TaskDtos.TaskCreate;
import com.lailcs.dto.TaskDtos.TaskOut;
import com.lailcs.dto.TaskDtos.TaskPatch;
import com.lailcs.repo.TaskRepository;
import com.lailcs.repo.UserRepository;
import com.lailcs.repo.VersionRepository;
import com.lailcs.security.AuthPrincipal;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/** 任务业务：CRUD、权限、提交审核、审核。 */
@Service
public class TaskService {

    private final TaskRepository tasks;
    private final UserRepository users;
    private final VersionRepository versions;

    public TaskService(TaskRepository tasks, UserRepository users, VersionRepository versions) {
        this.tasks = tasks;
        this.users = users;
        this.versions = versions;
    }

    // ---------------- 权限入口 ----------------

    /**
     * 查看任务：surveyor 看别人的任务返回 404（不暴露"存在但无权"），reviewer / admin 可看全部。
     */
    public TaskRow getForView(AuthPrincipal principal, UUID taskId) {
        TaskRow task = tasks.findById(taskId).orElseThrow(() -> ApiException.notFound("任务"));
        if (principal.canSeeAllTasks()) {
            return task;
        }
        if (!task.ownerId().equals(principal.id())) {
            throw ApiException.notFound("任务");
        }
        return task;
    }

    /** 编辑任务：owner / reviewer / admin。 */
    public TaskRow getForEdit(AuthPrincipal principal, UUID taskId, boolean lock) {
        TaskRow task = lock ? tasks.findByIdForUpdate(taskId).orElse(null) : tasks.findById(taskId).orElse(null);
        if (task == null) {
            throw ApiException.notFound("任务");
        }
        boolean allowed = principal.canSeeAllTasks() || task.ownerId().equals(principal.id());
        if (!allowed) {
            throw ApiException.forbidden("无权编辑该任务");
        }
        return task;
    }

    /** owner 专属操作（改名、删除、提交审核）：surveyor 非本人 → 404，reviewer → 403。 */
    public TaskRow getForOwnerAction(AuthPrincipal principal, UUID taskId, boolean lock) {
        TaskRow task = lock ? tasks.findByIdForUpdate(taskId).orElse(null) : tasks.findById(taskId).orElse(null);
        if (task == null) {
            throw ApiException.notFound("任务");
        }
        if (principal.isAdmin()) {
            return task;
        }
        if (task.ownerId().equals(principal.id())) {
            return task;
        }
        if (principal.isReviewer()) {
            throw ApiException.forbidden("只有任务创建者可以执行该操作");
        }
        throw ApiException.notFound("任务");
    }

    // ---------------- 用例 ----------------

    @Transactional
    public TaskOut create(AuthPrincipal principal, TaskCreate body) {
        String name = body.name() == null ? "" : body.name().trim();
        if (name.isEmpty()) {
            throw ApiException.validationError("任务名称不能为空", List.of(ApiException.fieldError("name", "不能为空")));
        }
        UUID id = UUID.randomUUID();
        try {
            tasks.insert(id, name, body.description(), body.assignee(), body.deadline(), principal.id());
        } catch (DataIntegrityViolationException e) {
            // 任务名全局唯一（tasks.name UNIQUE）
            throw ApiException.taskNameDuplicated();
        }
        return toTaskOut(tasks.findById(id).orElseThrow(() -> ApiException.notFound("任务")));
    }

    public PageResult<TaskOut> list(AuthPrincipal principal, int page, int pageSize, String statusCsv,
                                    String keyword, Boolean mine, String sort) {
        List<String> statuses = new ArrayList<>();
        if (statusCsv != null && !statusCsv.isBlank()) {
            for (String s : statusCsv.split(",")) {
                if (!s.isBlank()) {
                    statuses.add(s.trim());
                }
            }
        }
        // surveyor 只看自己的；任何人都可以显式 mine=true 只看自己的
        UUID ownerFilter = (principal.isSurveyor() || Boolean.TRUE.equals(mine)) ? principal.id() : null;

        int safePage = Math.max(page, 1);
        int safeSize = Math.min(Math.max(pageSize, 1), 100);
        long total = tasks.count(ownerFilter, statuses, keyword);
        List<TaskOut> items = tasks.list(ownerFilter, statuses, keyword, sort, (safePage - 1) * safeSize, safeSize)
                .stream().map(this::toTaskOut).toList();
        return new PageResult<>(items, total, safePage, safeSize);
    }

    public TaskOut get(AuthPrincipal principal, UUID taskId) {
        return toTaskOut(getForView(principal, taskId));
    }

    @Transactional
    public TaskOut patch(AuthPrincipal principal, UUID taskId, TaskPatch body) {
        TaskRow task = getForOwnerAction(principal, taskId, true);
        TaskState.ensureAction(task, "patch_task");

        Map<String, Object> fields = new LinkedHashMap<>();
        if (body.name() != null) {
            String name = body.name().trim();
            if (name.isEmpty()) {
                throw ApiException.validationError("任务名称不能为空", List.of(ApiException.fieldError("name", "不能为空")));
            }
            fields.put("name", name);
        }
        if (body.description() != null) {
            fields.put("description", body.description());
        }
        if (body.assignee() != null) {
            fields.put("assignee", body.assignee());
        }
        if (body.deadline() != null) {
            fields.put("deadline", body.deadline());
        }
        try {
            tasks.updateFields(taskId, fields);
        } catch (DataIntegrityViolationException e) {
            throw ApiException.taskNameDuplicated();
        }
        return toTaskOut(tasks.findById(taskId).orElseThrow(() -> ApiException.notFound("任务")));
    }

    @Transactional
    public void delete(AuthPrincipal principal, UUID taskId) {
        TaskRow task = getForOwnerAction(principal, taskId, true);
        TaskState.ensureAction(task, "delete_task");
        // 影像行与多边形靠外键 CASCADE；文件由 controller 在事务提交后清理
        tasks.delete(taskId);
    }

    /**
     * 提交审核：状态不变（仍在 reviewing），版本号也不变 —— 只写一条 reviews 审计。
     * 这是契约 §4.5 的硬要求：审核结论与提交动作不属于"内容变更"。
     */
    @Transactional
    public TaskOut submit(AuthPrincipal principal, UUID taskId, SubmitIn body) {
        TaskRow task = getForOwnerAction(principal, taskId, true);
        TaskState.ensureAction(task, "review");
        String comment = body == null ? null : body.comment();
        versions.insertReview(taskId, task.currentVersion(), "submit", comment, principal.id());
        return toTaskOut(tasks.findById(taskId).orElseThrow(() -> ApiException.notFound("任务")));
    }

    /** 审核：approve → done；reject 留在 reviewing 且必须写意见。 */
    @Transactional
    public TaskOut review(AuthPrincipal principal, UUID taskId, ReviewIn body) {
        if (!principal.canSeeAllTasks()) {
            throw ApiException.forbidden("只有审核员或管理员可以审核");
        }
        TaskRow task = tasks.findByIdForUpdate(taskId).orElseThrow(() -> ApiException.notFound("任务"));
        TaskState.ensureAction(task, "review");

        String action = body.action();
        if ("reject".equals(action) && (body.comment() == null || body.comment().isBlank())) {
            throw ApiException.validationError("驳回必须填写意见",
                    List.of(ApiException.fieldError("comment", "驳回必须填写意见")));
        }
        versions.insertReview(taskId, task.currentVersion(), action, body.comment(), principal.id());
        if ("approve".equals(action)) {
            transition(task, TaskState.DONE);
        }
        return toTaskOut(tasks.findById(taskId).orElseThrow(() -> ApiException.notFound("任务")));
    }

    // ---------------- 内部工具 ----------------

    /** 统一的状态流转入口：非法流转 → 409 TASK_STATE_INVALID。 */
    public void transition(TaskRow task, String to) {
        if (!TaskState.canTransition(task.status(), to)) {
            throw ApiException.stateInvalid(task.status());
        }
        tasks.updateStatus(task.id(), to);
    }

    public TaskOut toTaskOut(TaskRow task) {
        UserBrief owner = users.findById(task.ownerId())
                .map(u -> new UserBrief(u.id(), u.username()))
                .orElse(null);
        long imageCount = tasks.countImages(task.id());
        List<Double> bbox = task.minLon() == null ? null
                : List.of(task.minLon(), task.minLat(), task.maxLon(), task.maxLat());
        ReviewRecordOut lastReview = versions.lastReview(task.id()).map(this::toReviewRecord).orElse(null);
        return new TaskOut(task.id(), task.name(), task.description(), task.assignee(), task.deadline(),
                task.status(), owner, task.currentVersion(), (int) imageCount, bbox, lastReview,
                task.createdAt(), task.updatedAt());
    }

    private ReviewRecordOut toReviewRecord(ReviewRow r) {
        UserBrief by = r.userId() == null ? null : new UserBrief(r.userId(), r.username());
        return new ReviewRecordOut(r.action(), r.comment(), by, r.createdAt());
    }
}
