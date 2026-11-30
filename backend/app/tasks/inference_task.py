"""【负责人 A+B 共同】异步推理主流程
流程: 更新状态 inferring -> 调推理服务(逐 patch) -> vectorize_service 写库 -> 进度写 inferences.progress(不能只走 WebSocket!) -> 状态 reviewing
失败: error_message 落库,状态 failed,允许重新触发
"""
