import json
import os

import httpx


PRIORITY_LABELS = {"low": "低", "normal": "普通", "high": "高", "urgent": "紧急"}
FIELD_LABELS = {
    "building": "楼栋",
    "floor": "楼层",
    "area": "区域",
    "device": "设备",
    "issue": "故障现象",
}


def build_template_draft(
    text: str,
    fields: dict,
    related: list[dict],
    priority: str | None = None,
    narrative: str | None = None,
    provider: str = "template",
) -> dict:
    priority = priority or fields.get("priority") or "normal"
    priority_label = PRIORITY_LABELS.get(priority, "普通")
    location = fields.get("location") or "待补充"
    device = fields.get("device") or "待补充"
    issue = fields.get("issue") or "待核实"
    parts = [part for part in (fields.get("building"), fields.get("floor"), fields.get("area")) if part]
    location = " / ".join(parts) or location

    missing = [FIELD_LABELS.get(item, item) for item in fields.get("missing_fields", [])]
    missing_text = f"待补充或由值班人员核实：{'、'.join(missing)}" if missing else "无"
    lines = [
        "校园设施维修工单",
        "工单编号：保存后生成",
        "处理状态：保存后由工单列表显示最新状态",
        f"最终优先级：{priority_label}",
    ]
    suggested_priority = fields.get("suggested_priority", fields.get("priority"))
    if suggested_priority and suggested_priority != priority:
        lines.append(f"系统建议优先级：{PRIORITY_LABELS.get(suggested_priority, '普通')}（已由报修人调整）")
    lines.extend([
        "",
        "一、报修信息",
        f"报修事项：{location} {device} - {issue}",
        f"故障地点：{location}",
        f"设备类别：{device}",
        f"故障现象：{issue}",
        "",
        "二、现场描述",
        text.strip(),
    ])
    if narrative and narrative.strip():
        lines.extend(["", "事项摘要（待现场核实）：", narrative.strip()[:600]])
    lines.extend([
        "",
        "三、待核实信息",
        missing_text,
    ])
    if related:
        lines.extend(["", "四、关联参考（仅供核查，不代表已确认重复）", related[0].get("raw_text", "")])
        treatment_heading = "五、处置提示"
        record_heading = "六、处理记录"
        result_heading = "七、处理结果"
    else:
        treatment_heading = "四、处置提示"
        record_heading = "五、处理记录"
        result_heading = "六、处理结果"
    lines.extend([
        "",
        treatment_heading,
        "请值班人员核对现场情况后安排维修；未确认的原因、责任人和完成时限不写入工单。紧急事项请同时联系值班人员。",
        "",
        record_heading,
        "待维修人员填写。",
        "",
        result_heading,
        "待处理完成后填写。",
    ])
    title = f"{location} {device}维修工单".strip()
    if issue not in {"待核实", "故障现象待补充"}:
        title = f"{location} {device}{issue}维修工单".strip()
    return {"title": title[:160], "summary": "\n".join(lines), "provider": provider}


def generate_draft(text: str, fields: dict, related: list[dict], priority: str | None = None) -> dict:
    selected_priority = priority or fields.get("priority") or "normal"
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return build_template_draft(text, fields, related, selected_priority)

    base_url = os.getenv("OPENAI_BASE_URL", "https://maas.qianwenaiapi.com/compatible-mode/v1").rstrip("/")
    model = os.getenv("OPENAI_MODEL", "qwen3.8-max")
    candidates = "\n".join(f"- {row.get('raw_text', '')}" for row in related[:3]) or "无匹配历史记录"
    payload = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": "你是校园维修工单文案助手。仅根据已知事实润色一段中文事项摘要，不输出整份工单；不得推测根因、责任人、维修动作或完成时间，未知写待核实。只返回 JSON，键为 title、summary。"},
            {"role": "user", "content": f"用户最终选择的优先级：{selected_priority}\n报修原文：{text}\n结构化字段：{fields}\n已选关联参考：{candidates}"},
        ],
        "response_format": {"type": "json_object"},
    }
    try:
        response = httpx.post(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
            timeout=45.0,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        result = json.loads(content)
        narrative = str(result.get("summary", "")).strip()
        title = str(result.get("title", "")).strip()
        draft = build_template_draft(text, fields, related, selected_priority, narrative, model)
        if title:
            draft["title"] = title[:160]
        return draft
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        return build_template_draft(text, fields, related, selected_priority, provider="template_fallback")
