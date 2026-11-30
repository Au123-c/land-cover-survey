// 【负责人 C】类别选择弹窗(代码实现.md §8 classDialog.ts)
// 画笔保存流程: geoman pm:create -> promptUserForClass() -> 选类别+填修改原因
// -> endpoints.createPolygon({class_id, geometry}) -> 本地图层重渲染
// 9 类选项来自 utils/colorMap.ts 的 CLASS_NAME;class_id=8 灰色禁用(课设不产出)
export async function promptUserForClass(): Promise<{ classId: number; changeLog: string } | null> {
  // TODO(C): 弹窗实现;取消返回 null
  return null;
}
