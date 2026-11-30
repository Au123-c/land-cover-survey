"""【负责人 A】B→A 的推理完成内部回调——签名已定,只填 TODO。

数据格式见 docs/00-handoff-formats.md §1:推理容器(B)跑完全部 patch 后,
POST 本端点把矢量化后的 features 交回,A 的 Celery 任务消费它写库。
只允许容器网络内调用(不经过 nginx,不暴露到宿主机);不加 JWT,但
TODO(A): 校验 X-Internal-Token 请求头与 config 里的密钥一致,防伪造。
"""
from fastapi import APIRouter, HTTPException

from app.schemas import InferDonePayload

router = APIRouter(tags=["internal"])


@router.post("/infer/{inference_id}/done", status_code=202)
def infer_done(inference_id: str, payload: InferDonePayload) -> dict:
    """TODO(A) 三步:
    1) 校验 X-Internal-Token;inference_id 必须存在于 inferences 表且 status=running
    2) features 塞进 Redis key 'features:{inference_id}'(等待中的 run_inference 任务消费)
       ——不要在这里直接写库,写库职责在 inference_task.py,保持单一路径
    3) return {"status": "accepted"}
    """
    raise HTTPException(status_code=501, detail="TODO by A")
