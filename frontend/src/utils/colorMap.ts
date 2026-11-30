// 【负责人 C】9 类配色(class_id -> hex),课设侧 1..7 常用
export const CLASS_COLOR: Record<number, string> = {
  0: '#9e9e9e', // ignore 忽略
  1: '#4caf50', // background 背景(绿地/植被过渡)
  2: '#f44336', // building 建筑
  3: '#3f51b5', // road 道路
  4: '#2196f3', // water 水体
  5: '#ff9800', // barren 裸地
  6: '#8bc34a', // vegetation 植被
  7: '#cddc39', // agricultural 农田
  8: '#e91e63', // vehicle 车辆(课设侧不产出,预留)
};

export const CLASS_NAME: Record<number, string> = {
  0: '忽略', 1: '背景', 2: '建筑', 3: '道路', 4: '水体',
  5: '裸地', 6: '植被', 7: '农田', 8: '车辆',
};
