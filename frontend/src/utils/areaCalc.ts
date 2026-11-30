// 【负责人 C】前端面积近似计算(仅属性卡即时显示用)
// 真值以后端 sp_recalc_task_stats(EPSG:4526 投影)为准,本函数只做 Haversine 快速估算,
// 结果与后端差异 >1% 时以后端为准并上报 E 记入测试报告
export function approxAreaM2(_ring: [number, number][]): number {
  // TODO(C): Haversine 球面多边形面积
  return 0;
}
