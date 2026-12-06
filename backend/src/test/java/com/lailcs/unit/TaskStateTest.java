package com.lailcs.unit;

import com.lailcs.common.ApiException;
import com.lailcs.common.TaskState;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** 状态机是契约 §2.2 的直译，改动这里等于改契约。 */
class TaskStateTest {

    @Test
    void allowsDeclaredTransitions() {
        assertTrue(TaskState.canTransition(TaskState.PENDING, TaskState.UPLOADING));
        assertTrue(TaskState.canTransition(TaskState.UPLOADING, TaskState.INFERRING));
        assertTrue(TaskState.canTransition(TaskState.INFERRING, TaskState.REVIEWING));
        assertTrue(TaskState.canTransition(TaskState.REVIEWING, TaskState.DONE));
    }

    @Test
    void rejectsIllegalTransitions() {
        assertFalse(TaskState.canTransition(TaskState.PENDING, TaskState.INFERRING));
        assertFalse(TaskState.canTransition(TaskState.DONE, TaskState.UPLOADING));
        ApiException e = assertThrows(ApiException.class,
                () -> TaskState.ensureAction(TaskState.PENDING, "infer"));
        assertEquals(409, e.getStatus());
        assertEquals("TASK_STATE_INVALID", e.getCode());
    }

    @Test
    void polygonEditsOnlyInReviewing() {
        assertDoesNotThrow(() -> TaskState.ensureAction(TaskState.REVIEWING, "edit_polygon"));
        assertThrows(ApiException.class, () -> TaskState.ensureAction(TaskState.UPLOADING, "edit_polygon"));
        // 查看结果 reviewing / done 都允许
        assertDoesNotThrow(() -> TaskState.ensureAction(TaskState.REVIEWING, "read_result"));
        assertDoesNotThrow(() -> TaskState.ensureAction(TaskState.DONE, "read_result"));
        assertThrows(ApiException.class, () -> TaskState.ensureAction(TaskState.INFERRING, "read_result"));
    }

    @Test
    void uploadAndInferWindows() {
        assertDoesNotThrow(() -> TaskState.ensureAction(TaskState.FAILED, "upload"));
        assertDoesNotThrow(() -> TaskState.ensureAction(TaskState.FAILED, "infer"));
        assertThrows(ApiException.class, () -> TaskState.ensureAction(TaskState.REVIEWING, "infer"));
        // 取消只允许在 inferring
        assertDoesNotThrow(() -> TaskState.ensureAction(TaskState.INFERRING, "cancel"));
        assertThrows(ApiException.class, () -> TaskState.ensureAction(TaskState.UPLOADING, "cancel"));
    }
}
