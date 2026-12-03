"""算法接入层（薄壳）：所有统计与规则判定委托给成员 D 的 companion_algo.analyze。

后端只负责把数据库记录组装成算法输入 dict、把算法输出映射成 baseline_profiles
表的字段；本文件不再自行实现中位数 / 波动 / 有效天数 / 变化识别，避免两套口径。
"""

from __future__ import annotations

import json
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

from companion_algo import analyze
from companion_algo.schema import ACTIVITY_TYPES

# IANA 时区名 → UTC 偏移小时数（D 算法用数值偏移计算本地日期）。
# 兜底表用于 Windows 未装 tzdata 的情况。
_FALLBACK_OFFSETS = {
    "UTC": 0.0,
    "Asia/Shanghai": 8.0,
    "Asia/Chongqing": 8.0,
    "Asia/Hong_Kong": 8.0,
}


def _offset_hours(timezone_name: str) -> float:
    """把 IANA 时区名转成 UTC 偏移小时（D 算法配置需要数值偏移）。"""
    try:
        offset = datetime.now(ZoneInfo(timezone_name)).utcoffset()
        if offset is not None:
            return offset.total_seconds() / 3600
    except Exception:
        pass
    return _FALLBACK_OFFSETS.get(timezone_name, 8.0)


def _iso_utc(value) -> str | None:
    """把数据库里的 UTC naive datetime 转成算法要求的 ISO 8601 Z 字符串。"""
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return str(value)


def _hhmm_to_time(value: str | None) -> time | None:
    """算法输出的 'HH:MM' → Python time（写入 Time 列 / 响应序列化为 HH:MM:SS）。"""
    if not value:
        return None
    try:
        hour, minute = str(value).split(":")[:2]
        return time(hour=int(hour), minute=int(minute))
    except (ValueError, TypeError):
        return None


def _build_input(
    checkins: list[dict],
    activities: list[dict],
    feedbacks: list[dict],
    health_records: list[dict],
    window_days: int,
    timezone_name: str,
) -> dict:
    """把数据库查询结果组装成 analyze() 的输入契约（见 algorithm/README.md）。"""
    # activity_type 直接传库里的英文 8 值；未知值归为 other，不自行造词。
    activity_dicts = []
    for item in activities:
        activity_type = item.get("activity_type", "other")
        if activity_type not in ACTIVITY_TYPES:
            activity_type = "other"
        activity_dicts.append({
            "activity_type": activity_type,
            "recorded_at": _iso_utc(item.get("recorded_at")),
            "note": item.get("note") or "",
            "data_source": item.get("data_source") or "manual",
            "sync_status": item.get("sync_status") or "synced",
        })

    return {
        "user_id": 0,
        "as_of": _iso_utc(datetime.now(timezone.utc)),
        "simulated": False,
        "checkins": [
            {
                "check_in_at": _iso_utc(item.get("check_in_at")),
                "mood": item.get("mood") or "normal",
                "status": item.get("status") or "normal",
                "note": item.get("note") or "",
                "data_source": item.get("data_source") or "manual",
                "sync_status": item.get("sync_status") or "synced",
                "confirmed": bool(item.get("is_confirmed", True)),
            }
            for item in checkins
        ],
        "activities": activity_dicts,
        "feedbacks": [
            {
                "feedback_type": item.get("feedback_type") or "",
                "created_at": _iso_utc(item.get("created_at")),
                "note": "",
                "share_with_family": False,
            }
            for item in feedbacks
        ],
        "health_records": [
            {
                "metric": item.get("data_type") or "steps",
                "value": float(item.get("value") or 0),
                "collected_at": _iso_utc(item.get("collected_at")),
                "uploaded_at": _iso_utc(item.get("uploaded_at")),
                "data_source": item.get("data_source") or "device",
                "valid": bool(item.get("is_valid", True)),
                "sync_status": item.get("sync_status") or "synced",
            }
            for item in health_records
        ],
        "config": {
            "baseline_window_days": window_days,
            "timezone_offset_hours": _offset_hours(timezone_name),
        },
    }


def compute_baseline(
    checkins: list[dict],
    activities: list[dict],
    feedbacks: list[dict],
    health_records: list[dict],
    window_days: int = 14,
    timezone_name: str = "UTC",
) -> dict:
    """调用 D 的 analyze()，把输出的 baseline 映射为 baseline_profiles 表字段。

    数据不足时所有结论字段为 None，只保留 coverage_days 供 valid_days 展示，
    不产出任何中位数 / 波动 / 活动均值等结论。
    """
    result = analyze(
        _build_input(checkins, activities, feedbacks, health_records, window_days, timezone_name)
    )
    baseline = result["baseline"]
    window = baseline.get("typical_checkin_window") or {}

    sufficient = bool(baseline.get("sufficient"))
    return {
        "window_days": baseline.get("window_days", window_days),
        "valid_days": baseline.get("coverage_days", 0),
        "data_sufficient": sufficient,
        "checkin_time_median": _hhmm_to_time(baseline.get("checkin_time_median")) if sufficient else None,
        "checkin_time_mean": _hhmm_to_time(baseline.get("checkin_time_mean")) if sufficient else None,
        "checkin_time_stddev": baseline.get("checkin_time_std_minutes") if sufficient else None,
        "checkin_iqr_min": _hhmm_to_time(window.get("start")) if sufficient else None,
        "checkin_iqr_max": _hhmm_to_time(window.get("end")) if sufficient else None,
        "avg_daily_activities": baseline.get("daily_activity_mean") if sufficient else None,
        "avg_weekly_activities": baseline.get("active_days_per_week") if sufficient else None,
        # D 的基线输出不含步数字段，保持 None（不自行编造口径）。
        "avg_daily_steps": None,
        # 数据不足时只保留覆盖天数，不输出任何分布/结论
        "feedback_distribution": json.dumps(
            (baseline.get("feedback_distribution") or {}) if sufficient else {},
            ensure_ascii=False,
        ),
    }


# D 的 rule_id → 后端 care_events 的 (event_type, trigger_rule, concern_level)
_RULE_MAP = {
    "R1_CHECKIN_TIME_DEVIATION": ("checkin_delay", "rule_checkin_time_deviation", "low"),
    "R2_ACTIVITY_COUNT_DROP": ("activity_drop", "rule_activity_count_drop", "low"),
    "R3_CONSECUTIVE_MISSING_CHECKINS": ("checkin_delay", "rule_consecutive_missing_checkins", "medium"),
    "R4_CONSECUTIVE_NEGATIVE_FEEDBACK": ("feedback_concern", "rule_feedback_consecutive", "medium"),
    "R5_USER_REQUESTS_FAMILY_CONTACT": ("user_request", "rule_user_requests_family_contact", "high"),
}


def detect_changes(
    baseline: dict,
    checkins: list[dict],
    feedbacks: list[dict],
    timezone_name: str = "UTC",
) -> list[dict]:
    """调用 D 的 analyze()，把 changes.detected 映射成关怀事件字段。

    数据不足时不创建任何事件，也不返回任何变化结论。
    """
    if not baseline.get("data_sufficient"):
        return []

    result = analyze(
        _build_input(checkins, [], feedbacks, [], baseline.get("window_days", 14), timezone_name)
    )
    if not result["baseline"].get("sufficient") or result["credibility"].get("insufficient"):
        return []

    events = []
    for change in result["changes"]["detected"]:
        event_type, trigger_rule, concern_level = _RULE_MAP.get(
            change["rule_id"], ("user_request", "rule_unknown", "low")
        )
        events.append({
            "event_type": event_type,
            "trigger_rule": trigger_rule,
            "concern_level": concern_level,
            "reason": change["reason"],
            "evidence": json.dumps(change.get("data_used") or {}, ensure_ascii=False),
        })
    return events
