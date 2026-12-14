import re


BUILDINGS = ("图书馆", "教学楼", "实验楼", "宿舍楼", "学生宿舍", "食堂", "行政楼", "体育馆")
DEVICE_ALIASES = {
    "饮水机": ("饮水机",),
    "开水器": ("开水器",),
    "空调": ("空调",),
    "照明灯": ("照明灯", "日光灯", "灯管", "灯泡", "灯具"),
    "灯": ("灯",),
    "门禁": ("门禁",),
    "电梯": ("电梯",),
    "插座": ("插座",),
    "打印机": ("打印机",),
    "水龙头": ("水龙头",),
    "电脑主机": ("台式电脑主机", "电脑主机", "计算机主机", "主机"),
    "电脑": ("台式电脑", "电脑", "计算机"),
    "显示器": ("显示器", "显示屏", "屏幕"),
    "投影仪": ("投影仪", "投影机"),
    "键盘": ("键盘",),
    "鼠标": ("鼠标",),
    "麦克风": ("麦克风", "话筒"),
    "音响": ("音响", "扬声器"),
    "交换机": ("交换机",),
    "路由器": ("路由器",),
    "电子白板": ("电子白板", "交互白板"),
}
ISSUES = (
    (("无法出水", "不能出水", "出不了水", "不出水", "没水", "不供水", "水流很小"), "无法出水"),
    (("无法启动", "打不开", "启动不了", "开不了", "无法开机", "不能开机", "开不起来"), "无法启动"),
    (("漏水", "渗水", "滴水"), "漏水"),
    (("不亮", "闪烁", "频闪", "无法照明"), "照明异常"),
    (("无法连接", "连不上", "刷卡无反应", "识别失败", "没信号", "无信号", "信号中断"), "无法连接"),
    (("异响", "噪音", "声音很大"), "运行异响"),
    (("不通电", "没电", "跳闸", "漏电", "冒烟", "焦味"), "供电异常"),
    (("卡住", "打不开", "困人"), "运行受阻"),
    (("无法打印", "卡纸", "打印失败"), "打印异常"),
    (("接触不良", "接触异常", "接触有问题", "接触不好"), "接触异常"),
    (("不制冷", "不冷", "制冷不了", "不出冷风"), "制冷异常"),
    (("按键失灵", "按钮失灵", "按键坏了", "按钮不灵"), "按键异常"),
    (("没反应", "无反应", "无响应"), "无响应"),
)
CHINESE_FLOORS = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
AREA_WORDS = (
    "东侧", "西侧", "南侧", "北侧", "东门", "西门", "大厅", "走廊", "卫生间", "楼梯口", "前排", "后排",
)
AREA_ALIASES = {f"{direction}边": f"{direction}侧" for direction in "东西南北"}
URGENT_PRIORITY = ("漏电", "冒烟", "火花", "困人", "焦味", "燃烧", "起火", "着火", "触电")
HIGH_PRIORITY = ("漏水", "渗水", "积水", "停课", "大面积故障")
LOW_PRIORITY = ("轻微", "偶尔", "不影响使用", "不影响正常使用")

_DEVICE_LABELS = {alias: name for name, aliases in DEVICE_ALIASES.items() for alias in aliases}
_DEVICE_WORDS = "|".join(map(re.escape, sorted(_DEVICE_LABELS, key=len, reverse=True)))
# Keep the device mention intact when words like "电脑有几台主机" refer to one set of equipment.
_DEVICE_RE = re.compile(
    r"(?P<host>(?:台式)?(?:电脑|计算机)\s*(?:的|有)?\s*"
    r"(?:(?:好几|几|多|[一二两三四五六七八九十\d]+)\s*台\s*)?主机)"
    rf"|(?P<alias>{_DEVICE_WORDS})"
)
_AREA_RE = re.compile("|".join(map(re.escape, (*AREA_WORDS, *AREA_ALIASES))))
_KNOWN_BUILDING_RE = re.compile("|".join(map(re.escape, BUILDINGS)))
_CN_NUMBER = r"(?:[一二两三四五六七八九]?十[一二三四五六七八九]?|[一二两三四五六七八九])"
_FLOOR_RE = re.compile(
    r"(?<!\d)(?P<digits>\d{1,2})\s*(?:楼层|层|楼|[Ff](?![A-Za-z0-9]))"
    rf"|(?P<chinese>{_CN_NUMBER})\s*(?:楼层|层|楼)"
)
# For an unfamiliar building, look for a name-like phrase and a location boundary,
# such as a room, floor, area, punctuation or a known piece of equipment.
_BUILDING_RE = re.compile(
    r"(?P<name>(?:(?:第)?[A-Za-z0-9]+号?)?[\u4e00-\u9fff]{1,16}?(?:楼|栋|大厦|体育馆|中心|图书馆|馆))"
    rf"(?=\s*(?:$|\d|{_CN_NUMBER}(?:楼|层)|{_AREA_RE.pattern}|{_DEVICE_WORDS}"
    r"|(?:教室|机房|实验室)|[；;，,。.!！?？：:、]))"
)
_PREFIX_RE = re.compile(
    r"^(?:(?:有学生反馈|学生反馈|有同学反馈|同学反馈|老师反馈|"
    r"有人反馈|用户反馈|收到反馈|反馈|请帮忙看看|麻烦看看|帮忙看看|"
    r"报修地点|报修位置|校内|学校的|"
    r"我们学校的|学校里|教室在|故障发生在|位于|地点在|位置在|在|的|是|和|及|与)\s*)+"
)
_ROOM_WORD = r"(?:号教室|教室|号房间|房间|号室|室|号机房|机房)"
_ROOM_MARKED_RE = re.compile(rf"(?<![A-Za-z0-9])(?P<room>[A-Za-z]?\d{{1,4}}(?:-[A-Za-z0-9]{{1,3}})?)\s*{_ROOM_WORD}")
_ROOM_AFTER_LOCATION_RE = re.compile(
    rf"\s*(?P<room>[A-Za-z]?\d{{3,4}}(?:-[A-Za-z0-9]{{1,3}})?)(?![A-Za-z0-9-])(?:\s*{_ROOM_WORD})?"
    r"(?!\s*(?:伏|瓦|摄氏|个人|人|台|个|名|米|分贝|分钟|层|度|栋|号楼|次|%))"
)
_LOCATION_TAIL_RE = re.compile(
    rf"\s*(?:(?:\d{{1,2}}|{_CN_NUMBER})\s*(?:楼层|楼|层|[Ff])\s*)?"
    rf"(?:[A-Za-z]?\d{{3,4}}(?:-[A-Za-z0-9]{{1,3}})?\s*)?"
    rf"(?:{_ROOM_WORD}\s*)?(?:(?:{_AREA_RE.pattern})\s*)?(?:附近|里面|内)?"
)
_SEPARATORS = re.compile(r"\s*(?:[，,、；;。！!？?\n]+|然后|另外|还有|同时|并且|而且|还(?=漏水|跳闸|冒烟|不亮|不能启动))\s*")
_READING_PREFIX = re.compile(r"(?:(?:前排|后排|左边|右边|左侧|右侧|左边的|右边的|前面的|后面的|旁边的|教室里的)\s*)$")
_CONTINUATIONS = tuple(alias for aliases, _ in ISSUES for alias in aliases)
_NEGATED_BEFORE = re.compile(
    r"(?:未见|没有|并未|未|没|无|不曾|否认|排除|不是|并非)\s*"
    r"(?:发现|出现|发生|看到|观察到|检测到|检测出|表现出)?\s*$"
)
_COURTESY_RE = re.compile(r"(?:您好|你好|请帮忙看看|麻烦看看|请尽快(?:处理|维修)|麻烦了|谢谢(?:老师|师傅)?)")
_GENERIC_ISSUES = {"无响应", "按键异常"}
_MAX_INCIDENTS = 12
_MAX_EVIDENCE = 240


def _same_value(values):
    unique = set(values)
    return next(iter(unique)) if len(unique) == 1 else None


def _building_mentions(text: str) -> list[tuple[int, int, str]]:
    mentions = []
    for match in _BUILDING_RE.finditer(text):
        name = match["name"]
        stripped = _PREFIX_RE.sub("", name)
        # "二楼" is a floor; "后排灯泡" is not a building name.
        if stripped and not _FLOOR_RE.fullmatch(stripped):
            mentions.append((match.end() - len(stripped), match.end(), stripped))
    for match in _KNOWN_BUILDING_RE.finditer(text):
        if not any(start <= match.start() and match.end() <= end for start, end, _ in mentions):
            mentions.append((match.start(), match.end(), match.group()))
    return sorted(mentions)


def _floor_number(chinese: str) -> int:
    head, sep, tail = chinese.partition("十")
    if not sep:
        return CHINESE_FLOORS[head]
    return (CHINESE_FLOORS[head] if head else 1) * 10 + CHINESE_FLOORS.get(tail, 0)


def _locations(text: str, buildings: list[tuple[int, int, str]]) -> tuple:
    floor_mentions = [(m.start(), m.end(), f"{int(m['digits']) if m['digits'] else _floor_number(m['chinese'])}F")
                      for m in _FLOOR_RE.finditer(text)
                      if not any(s <= m.start() and m.end() <= e for s, e, _ in buildings)]
    room_mentions = {m["room"].upper() for m in _ROOM_MARKED_RE.finditer(text)}
    for _, offset, _ in (*buildings, *floor_mentions):
        if match := _ROOM_AFTER_LOCATION_RE.match(text, offset):
            room_mentions.add(match["room"].upper())
    building = _same_value(name for _, _, name in buildings)
    floor = _same_value(name for _, _, name in floor_mentions)
    room = _same_value(room_mentions)
    conflicts = set()
    if len(room_mentions) > 1:
        conflicts.add("room")
    if len({name for _, _, name in floor_mentions}) > 1:
        conflicts.add("floor")
    if len({name for _, _, name in buildings}) > 1:
        conflicts.update(("building", "floor", "area", "room"))
    return building, floor, room, conflicts


def _contains_asserted(text: str, words) -> bool:
    return any(not _NEGATED_BEFORE.search(text[max(0, m.start() - 24):m.start()])
               for word in words for m in re.finditer(re.escape(word), text))


def _issue(text: str, device: str | None = None) -> str | None:
    label = next((label for aliases, label in ISSUES if _contains_asserted(text, aliases)), None)
    if label == "照明异常" and device not in (None, "灯", "照明灯"):
        if any(word in text for word in ("指示灯", "电源灯", "状态灯")):
            return "指示灯异常"
        if device in ("电脑", "电脑主机", "显示器", "投影仪", "电子白板"):
            return "显示异常"
    return label


def _priority(text: str) -> str:
    for label, words in (("urgent", URGENT_PRIORITY), ("high", HIGH_PRIORITY)):
        if _contains_asserted(text, words):
            return label
    if any(word in text for word in LOW_PRIORITY):
        return "low"
    return "normal"


def _segments(text: str):
    """Yield exact offsets and whether a paragraph or strong separator precedes a fragment."""
    start = 0
    strong = False
    for separator in _SEPARATORS.finditer(text):
        if text[start:separator.start()].strip():
            yield start, separator.start(), strong
        start = separator.end()
        strong = any(x in separator.group() for x in "；;。！!？?\n") or separator.group().strip() in {
            "然后", "另外", "还有", "同时", "并且", "而且",
        }
    if text[start:].strip():
        yield start, len(text), strong


def _device_piece_starts(text: str, start: int, matches, buildings: list[tuple[int, int, str]]) -> list[int]:
    starts = [start]
    for prior, current in zip(matches, matches[1:]):
        lo, hi = start + prior.end(), start + current.start()
        # A new location belongs to the following device, not the previous issue.
        candidates = [s for s, _, _ in buildings if lo <= s < hi]
        local_prefix = _READING_PREFIX.search(text[lo:hi])
        if local_prefix:
            candidates.append(lo + local_prefix.start())
        starts.append(min(candidates, default=hi))
    return starts


def _device_matches(segment: str):
    matches = []
    for match in _DEVICE_RE.finditer(segment):
        if matches:
            preceding = segment[:match.start()]
            if match["alias"] == "灯" and preceding.endswith(("指示", "电源", "状态", "信号")):
                continue
            before = matches[-1]
            if match["alias"] == "灯泡" and before["alias"] in ("投影仪", "投影机"):
                if segment[before.end():match.start()].strip() in ("", "的"):
                    continue
        matches.append(match)
    return matches


def device_mentions(text: str) -> set[str]:
    """Identify devices with the same alias handling used by the local extractor."""
    return {
        "电脑主机" if match["host"] else _DEVICE_LABELS[match["alias"]]
        for match in _device_matches(text)
    }


def _just_location(text: str, start: int, end: int, buildings: list[tuple[int, int, str]]) -> bool:
    return any(start <= left < right <= end
               and not _PREFIX_RE.sub("", text[start:left].strip())
               and _LOCATION_TAIL_RE.fullmatch(text[right:end])
               for left, right, _ in buildings)


def _incidents(text: str, buildings: list[tuple[int, int, str]]) -> list[dict]:
    items: list[dict] = []
    context_start = None

    def add(start: int, end: int, device: str | None, issue: str | None) -> None:
        items.append({"start": start, "end": end, "device": device, "issue": issue})

    for start, end, strong in _segments(text):
        segment = text[start:end]
        if _COURTESY_RE.fullmatch(segment.strip()):
            continue
        if _just_location(text, start, end, buildings):
            context_start = start if context_start is None else context_start
            continue
        evidence_start = start if context_start is None else context_start
        context_start = None
        matches = _device_matches(segment)
        if matches:
            starts = _device_piece_starts(text, start, matches, buildings)
            starts[0] = evidence_start
            for left, right, match in zip(starts, [*starts[1:], end], matches):
                device = "电脑主机" if match["host"] else _DEVICE_LABELS[match["alias"]]
                # Recognize the fault to the right of this device only; avoid using another
                # device's words or an introductory phrase to assign this device a fault.
                add(left, right, device, _issue(text[start + match.end():right], device))
            continue

        issue = _issue(segment)
        prev = items[-1] if items else None
        if not strong and prev and issue and prev["device"] and segment.lstrip().startswith(_CONTINUATIONS):
            if prev["issue"] in _GENERIC_ISSUES or prev["issue"] in (None, issue):
                prev["end"] = end
                prev["issue"] = issue
            else:
                add(evidence_start, end, prev["device"], issue)
        elif not strong and prev and not issue and any(word in segment for word in URGENT_PRIORITY):
            if not _contains_asserted(segment, URGENT_PRIORITY):
                prev["end"] = end
            else:
                add(evidence_start, end, None, issue)
        else:
            # Keep unclear snippets for confirmation instead of inventing a device or dropping them.
            add(evidence_start, end, None, issue)

    return [
        {"device": item["device"], "issue": item["issue"],
         "evidence": text[item["start"]:item["end"]].strip()[:_MAX_EVIDENCE]}
        for item in items[:_MAX_INCIDENTS]
    ]


def extract_report(text: str) -> dict:
    """Extract rule-based location and incident candidates without altering the original words."""
    clean = (text or "").strip()
    buildings = _building_mentions(clean)
    building, floor, room, location_conflicts = _locations(clean, buildings)
    areas = [AREA_ALIASES.get(m.group(), m.group()) for m in _AREA_RE.finditer(clean)
             if m.group() not in ("前排", "后排")]
    area = _same_value(areas)
    if len(set(areas)) > 1:
        location_conflicts.add("area")
    # The legacy columns denote the common location. Don't mix fragments from separate buildings.
    if len({name for _, _, name in buildings}) > 1:
        building = floor = room = area = None
    incidents = _incidents(clean, buildings)
    first = next(iter(incidents), {})
    device, issue = first.get("device"), first.get("issue")
    required = [("building", building), ("device", device), ("issue", issue)]
    if not room:
        required[1:1] = [("floor", floor), ("area", area)]
    return {
        "building": building,
        "floor": floor,
        "area": area,
        "room": room,
        "location": "".join(part for part in (building, floor, room, area) if part),
        "device": device,
        "issue": issue,
        "incidents": incidents,
        "priority": _priority(clean),
        "missing_fields": [field for field, value in required if not value],
        "location_conflicts": sorted(location_conflicts),
    }
