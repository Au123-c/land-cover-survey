"""【负责人 B】mmseg 模型加载与推理
- mmpretrain 加载 ConvNeXt-B 主干 + mmseg UPerNet 头,加载 MODEL_PATH .pth
- 输出 7 类 logits -> softmax -> argmax
- 注意类别映射: mmseg 0..6 -> SQL class_id 1..7 (错一位统计全错,见课设说明 §3.3)
"""
