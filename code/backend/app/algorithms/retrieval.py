import math
import re
from collections import Counter

from .extraction import extract_report


def _tokens(text: str) -> list[str]:
    text = (text or "").lower()
    try:
        import jieba
        words = [word.strip() for word in jieba.cut(text) if word.strip()]
    except ImportError:
        words = re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", text)
    chars = re.sub(r"[^\u4e00-\u9fff]", "", text)
    bigrams = [chars[i:i + 2] for i in range(max(0, len(chars) - 1))]
    return words + bigrams


def _cosine_tfidf(query: str, documents: list[str]) -> list[float]:
    tokenized = [_tokens(query)] + [_tokens(doc) for doc in documents]
    document_frequency = Counter(token for row in tokenized for token in set(row))
    total = len(tokenized)

    def vector(row: list[str]) -> dict[str, float]:
        counts = Counter(row)
        return {
            token: (1 + math.log(count)) * (math.log((total + 1) / (document_frequency[token] + 1)) + 1)
            for token, count in counts.items()
        }

    vectors = [vector(row) for row in tokenized]
    q = vectors[0]
    q_norm = math.sqrt(sum(value * value for value in q.values())) or 1.0
    scores = []
    for doc in vectors[1:]:
        norm = math.sqrt(sum(value * value for value in doc.values())) or 1.0
        dot = sum(value * doc.get(token, 0.0) for token, value in q.items())
        scores.append(dot / (q_norm * norm))
    return scores


def rank_reports(query: str, reports: list[dict], limit: int = 5, *, query_fields: dict | None = None) -> list[dict]:
    """Hybrid character/term TF-IDF retrieval with small domain-field boosts."""
    if not reports:
        return []
    lexical = _cosine_tfidf(query, [row.get("raw_text", "") for row in reports])
    query_fields = extract_report(query) if query_fields is None else query_fields
    ranked = []
    for report, lexical_score in zip(reports, lexical):
        score = 0.72 * lexical_score
        reasons = []
        for field, weight, label in (
            ("building", 0.12, "同一楼栋"), ("device", 0.12, "同类设备"),
            ("issue", 0.10, "相似现象"), ("floor", 0.04, "同一楼层"), ("area", 0.06, "同一区域"),
        ):
            value = report.get(field)
            if value and value == query_fields.get(field):
                score += weight
                reasons.append(label)
            elif value and query_fields.get(field) and field in {"building", "floor", "area"}:
                score -= weight
        if score >= 0.20:
            ranked.append({**report, "score": round(min(score, 1.0), 4), "match_reasons": reasons})
    ranked.sort(key=lambda row: (-row["score"], row.get("id") or 0))
    return ranked[:limit]

def rank_by_incident(text: str, reports: list[dict], fields: dict, limit: int) -> list[dict]:
    """Keep the best incident match per historical report; do not auto-associate."""
    incidents = fields.get("incidents") or []
    if not incidents:
        return rank_reports(text, reports, limit, query_fields=fields)

    matches_by_id = {}
    for index, item in enumerate(incidents, 1):
        # Use checked fields as the query. Original evidence may contain a term
        # the reporter explicitly corrected, so only use it when fields are missing.
        detail = " ".join(part for part in (item.get("device"), item.get("issue")) if part)
        if not item.get("device") or not item.get("issue"):
            detail = " ".join(filter(None, (detail, item.get("evidence"))))
        query = " ".join(filter(None, (fields.get("location"), detail))) or text
        per_incident = {**fields, "device": item.get("device"), "issue": item.get("issue")}
        for candidate in rank_reports(query, reports, limit, query_fields=per_incident):
            row_id = candidate["id"]
            if row_id not in matches_by_id or candidate["score"] > matches_by_id[row_id]["score"]:
                matches_by_id[row_id] = {**candidate, "matched_incident": index}
    return sorted(matches_by_id.values(), key=lambda row: (-row["score"], row["id"]))[:limit]
