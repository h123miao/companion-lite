"""逐条数据可信度判定：后端薄封装，判定逻辑唯一实现在成员 D 算法包。

全队统一：trust_state 的 6 个值由 companion_algo.trust.record_trust_state 决定，
后端不得自行判定。这里只负责把 ORM 对象转成算法要求的 dict，并回填到响应。
"""

from companion_algo.trust import record_trust_state

# 响应模型需要的字段（用于把 ORM 对象摊平成响应 dict）
CHECKIN_FIELDS = (
    "id", "user_id", "check_in_at", "mood", "status", "note",
    "data_source", "sync_status", "is_confirmed", "created_at",
)
ACTIVITY_FIELDS = (
    "id", "user_id", "activity_type", "recorded_at", "note",
    "data_source", "sync_status", "is_confirmed", "created_at",
)


def trust_state_for(record) -> str:
    """ORM 签到/活动对象 → dict(data_source/sync_status/is_confirmed) → 6 值字符串。"""
    return record_trust_state(
        {
            "data_source": record.data_source,
            "sync_status": record.sync_status,
            "is_confirmed": bool(record.is_confirmed),
        }
    )


def checkin_out(record) -> dict:
    """签到 ORM → 带 trust_state 的响应 dict。"""
    data = {field: getattr(record, field) for field in CHECKIN_FIELDS}
    data["trust_state"] = trust_state_for(record)
    return data


def activity_out(record) -> dict:
    """活动 ORM → 带 trust_state 的响应 dict。"""
    data = {field: getattr(record, field) for field in ACTIVITY_FIELDS}
    data["trust_state"] = trust_state_for(record)
    return data
