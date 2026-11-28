"""逐条数据可信度判定（Record-level Trust）。

本模块是全队可信度判定的唯一实现：后端与 Android 只消费结果，不得自行判定。
trust_state 的 6 个值为全队统一枚举，禁止改写：
    normal, missing_unknown, device_offline, sync_delay, user_feedback, insufficient

判定规则（优先级从高到低，命中即返回，不再向下判断）：
    1) data_source == "manual"          -> user_feedback
       本人明确填写的记录最可信，即使同步状态是 pending 也以本人表述为准。
    2) context.device_online == False  -> device_offline
       已确认设备离线时，缺少设备数据不能解释为用户没有活动。
    3) sync_status == "pending"         -> sync_delay
       数据尚未上传，属于同步延迟，不是数据缺失，更不是危险信号。
    4) sync_status == "failed"          -> missing_unknown
       上传失败，原因未知，不做进一步推断。
    5) device + synced + is_confirmed  -> normal
       设备数据已同步且经过本人确认，视为正常记录。
    6) 其余                             -> missing_unknown
       兜底：信息不足时一律保守处理，禁止把未知状态判成危险。

安全边界：本函数只判断"数据可不可信"，不判断用户是否健康或是否有危险。
"""

from __future__ import annotations


def record_trust_state(record: dict, context: dict | None = None) -> str:
    """对单条记录返回 trust_state（6 值英文枚举之一）。

    参数：
        record:  {"data_source": "manual|device",
                  "sync_status": "synced|pending|failed",
                  "is_confirmed": bool}
        context: {"device_online": bool|None}，可选；缺省时不做离线判断。
    """
    record = record or {}
    context = context or {}

    data_source = record.get("data_source")
    sync_status = record.get("sync_status")
    is_confirmed = bool(record.get("is_confirmed", False))

    # 1) 本人主动填写的记录，优先级最高
    if data_source == "manual":
        return "user_feedback"

    # 2) 已确认设备离线
    if context.get("device_online") is False:
        return "device_offline"

    # 3) 同步延迟
    if sync_status == "pending":
        return "sync_delay"

    # 4) 同步失败，原因未知
    if sync_status == "failed":
        return "missing_unknown"

    # 5) 设备数据 + 已同步 + 本人确认
    if data_source == "device" and sync_status == "synced" and is_confirmed:
        return "normal"

    # 6) 其余情况一律保守处理
    return "missing_unknown"
