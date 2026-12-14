import re


BUILDINGS = ("图书馆", "教学楼", "实验楼", "宿舍楼", "学生宿舍", "食堂", "行政楼", "体育馆")
DEVICES = ("饮水机", "开水器", "空调", "照明灯", "灯", "门禁", "电梯", "插座", "打印机", "水龙头")
ISSUES = (
    (("无法出水", "不能出水", "出不了水", "不出水", "没水", "不供水", "水流很小"), "无法出水"),
    (("无法启动", "打不开", "启动不了", "开不了", "无法开机"), "无法启动"),
    (("漏水", "渗水", "滴水"), "漏水"),
    (("不亮", "闪烁", "频闪", "无法照明"), "照明异常"),
    (("无法连接", "连不上", "刷卡无反应", "识别失败"), "无法连接"),
    (("异响", "噪音", "声音很大"), "运行异响"),
    (("不通电", "没电", "跳闸", "漏电"), "供电异常"),
    (("卡住", "打不开", "困人"), "运行受阻"),
    (("无法打印", "卡纸", "打印失败"), "打印异常"),
)
CHINESE_FLOORS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
AREA_WORDS = ("东侧", "西侧", "南侧", "北侧", "东门", "西门", "大厅", "走廊", "卫生间", "楼梯口")
AREA_ALIASES = {f"{direction}边": f"{direction}侧" for direction in "东西南北"}
URGENT_PRIORITY = ("漏电", "冒烟", "火花", "困人", "焦味", "燃烧", "起火", "着火", "触电")
HIGH_PRIORITY = ("漏水", "渗水", "积水", "停课", "大面积故障")
LOW_PRIORITY = ("轻微", "偶尔", "不影响使用", "不影响正常使用")


def _first_match(text: str, values: tuple[str, ...]) -> str | None:
    return next((value for value in values if value in text), None)


def _floor(text: str) -> str | None:
    match = re.search(r"(?<!\d)(\d{1,2})\s*(?:楼层|层|楼|[Ff](?![A-Za-z0-9]))", text)
    if match:
        return f"{int(match.group(1))}F"
    for word, number in CHINESE_FLOORS.items():
        if re.search(rf"{word}\s*(?:层|楼层|楼)", text):
            return f"{number}F"
    return None


def extract_report(text: str) -> dict:
    """Extract campus repair fields with a small, inspectable domain lexicon."""
    clean = re.sub(r"\s+", " ", text or "").strip()
    building = _first_match(clean, BUILDINGS)
    floor = _floor(clean)
    area = _first_match(clean, AREA_WORDS) or AREA_ALIASES.get(_first_match(clean, tuple(AREA_ALIASES)))
    device = _first_match(clean, DEVICES)
    issue = next((label for aliases, label in ISSUES if any(alias in clean for alias in aliases)), None)
    if issue is None and "没反应" in clean:
        issue = "无响应"
    if any(word in clean for word in URGENT_PRIORITY):
        priority = "urgent"
    elif any(word in clean for word in HIGH_PRIORITY):
        priority = "high"
    elif any(word in clean for word in LOW_PRIORITY):
        priority = "low"
    else:
        priority = "normal"
    location_parts = [part for part in (building, floor, area) if part]
    missing_fields = [
        field for field, value in (
            ("building", building), ("floor", floor), ("area", area), ("device", device), ("issue", issue)
        ) if not value
    ]
    return {
        "building": building,
        "floor": floor,
        "area": area,
        "location": "".join(location_parts),
        "device": device,
        "issue": issue,
        "priority": priority,
        "missing_fields": missing_fields,
    }
