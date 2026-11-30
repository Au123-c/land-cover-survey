// 【负责人 C】撤销栈(AC-07: 至少 20 步)
// 监听 geoman 的 pm:create / pm:update / pm:remove / pm:cut 事件
// 每个操作 push {type, layerId, before, after};Ctrl+Z 弹栈执行逆操作,Ctrl+Y 重做
export interface UndoEntry {
  type: 'create' | 'update' | 'remove' | 'cut';
  layerId: string;
  before: unknown | null;  // 操作前的 layer 快照
  after: unknown | null;   // 操作后的 layer 快照
}

const stack: UndoEntry[] = [];
const redoStack: UndoEntry[] = [];
const MAX_DEPTH = 20;

export function push(entry: UndoEntry): void {
  stack.push(entry);
  if (stack.length > MAX_DEPTH) stack.shift();
  redoStack.length = 0; // 新操作清空 redo 分支
}

// TODO(C): undo()/redo() 执行逆操作并同步调 endpoints.patchPolygon
export function undo(): UndoEntry | undefined { return stack.pop(); }
export function redo(): UndoEntry | undefined { return redoStack.pop(); }
