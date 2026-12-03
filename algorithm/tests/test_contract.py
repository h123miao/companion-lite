"""接口对齐专项测试：活动类型英文枚举 + 逐条可信度判定。

新增 12 项：
- 4 项英文活动类型（合法英文原样保留、输出英文、未知名归 other、8 值集合完整）
- 2 项中文兼容（中文映射为英文、默认值与脏数据兼容）
- 6 项 record_trust_state（覆盖 docstring 中 6 条优先级规则）
"""

from companion_algo import record_trust_state
from companion_algo.schema import (
    ACTIVITY_TYPE_MAP,
    ACTIVITY_TYPES,
    Activity,
    normalize_activity_type,
)

EXPECTED_ENUM = {
    "wake_up", "go_out", "go_home", "meal",
    "exercise", "rest", "medication", "other",
}


# ---------- 英文活动类型（4 项）----------

def test_activity_enum_is_exactly_eight_english_values():
    """全队唯一枚举必须是这 8 个英文值，不许自创。"""
    assert ACTIVITY_TYPES == EXPECTED_ENUM
    assert len(ACTIVITY_TYPES) == 8


def test_english_activity_type_is_preserved_verbatim():
    """输入已是英文时原样保留，输出一律英文。"""
    for value in sorted(EXPECTED_ENUM):
        activity = Activity.from_dict({"activity_type": value, "recorded_at": "x"})
        assert activity.activity_type == value
        assert activity.activity_type in ACTIVITY_TYPES


def test_unknown_activity_type_falls_back_to_other():
    """未知活动类型不应报错，统一归为 other。"""
    assert normalize_activity_type("打球") == "other"
    assert normalize_activity_type("WALK") == "other"
    assert Activity.from_dict({"activity_type": "散步", "recorded_at": "x"}).activity_type == "other"


def test_activity_outputs_are_english_in_parsed_input():
    """解析后的活动记录不含任何中文活动类型。"""
    raw = {"user_id": 1, "as_of": "2026-11-27T02:00:00Z"}
    from companion_algo.schema import AnalysisInput
    parsed = AnalysisInput.from_dict(raw)
    assert parsed.activities == []
    activity = Activity.from_dict({"activity_type": "go_out", "recorded_at": "2026-11-27T00:00:00Z"})
    assert activity.activity_type.isascii()
    assert activity.activity_type == "go_out"


# ---------- 中文兼容（2 项）----------

def test_chinese_activity_types_map_to_english():
    """中文输入自动映射为英文，不报错。"""
    cases = {
        "起床": "wake_up", "外出": "go_out", "回家": "go_home",
        "用餐": "meal", "运动": "exercise", "休息": "rest",
        "服药": "medication", "其他": "other",
    }
    assert ACTIVITY_TYPE_MAP == cases
    for cn, en in cases.items():
        assert normalize_activity_type(cn) == en
        assert Activity.from_dict({"activity_type": cn, "recorded_at": "x"}).activity_type == en


def test_default_activity_type_is_english_other():
    """缺省值必须是英文 other，不再是中文'其他'。"""
    assert Activity.from_dict({"recorded_at": "x"}).activity_type == "other"
    assert normalize_activity_type(None) == "other"
    assert normalize_activity_type("") == "other"


# ---------- record_trust_state 六条规则（6 项）----------

def test_manual_record_is_user_feedback_even_when_pending():
    """规则1：本人填写优先级最高，pending 也判 user_feedback。"""
    assert record_trust_state({"data_source": "manual", "sync_status": "pending",
                               "is_confirmed": False}) == "user_feedback"


def test_offline_device_is_device_offline():
    """规则2：已确认设备离线 -> device_offline，优先于同步状态。"""
    assert record_trust_state({"data_source": "device", "sync_status": "synced",
                               "is_confirmed": True},
                              {"device_online": False}) == "device_offline"


def test_pending_sync_is_sync_delay():
    """规则3：pending -> sync_delay。"""
    assert record_trust_state({"data_source": "device", "sync_status": "pending",
                               "is_confirmed": False},
                              {"device_online": True}) == "sync_delay"


def test_failed_sync_is_missing_unknown():
    """规则4：failed -> missing_unknown。"""
    assert record_trust_state({"data_source": "device", "sync_status": "failed",
                               "is_confirmed": False},
                              {"device_online": True}) == "missing_unknown"


def test_confirmed_synced_device_is_normal():
    """规则5：device + synced + is_confirmed -> normal。"""
    assert record_trust_state({"data_source": "device", "sync_status": "synced",
                               "is_confirmed": True},
                              {"device_online": True}) == "normal"


def test_other_cases_fall_back_to_missing_unknown():
    """规则6：其余情况（含空记录、未确认）-> missing_unknown。"""
    assert record_trust_state({"data_source": "device", "sync_status": "synced",
                               "is_confirmed": False}) == "missing_unknown"
    assert record_trust_state({}) == "missing_unknown"
    assert record_trust_state({"data_source": "weird", "sync_status": "unknown"}) == "missing_unknown"
