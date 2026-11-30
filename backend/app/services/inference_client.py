"""【负责人 A】调用推理容器的 HTTP 客户端
- POST {INFERENCE_URL}/infer  传 image 路径 + window
- 推理容器负责切片,本客户端只做调用与超时重试
"""
