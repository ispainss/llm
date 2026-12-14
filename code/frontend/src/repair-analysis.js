const locationKeys = ['building', 'floor', 'area', 'room']
const text = (value) => typeof value === 'string' ? value.trim() : ''

export function emptyIncident() {
  return { device: '', issue: '', evidence: '' }
}

export function normalizeAnalysis(fields = {}) {
  const incident = (item) => ({ device: text(item?.device), issue: text(item?.issue), evidence: text(item?.evidence) })
  const rows = Array.isArray(fields.incidents)
    ? fields.incidents.map(incident)
    : fields.device || fields.issue ? [incident(fields)] : []
  return {
    ...Object.fromEntries(locationKeys.map((key) => [key, text(fields[key])])),
    incidents: rows,
  }
}

export function buildAnalysis(review) {
  if (!review) return undefined
  const items = Array.isArray(review.incidents) ? review.incidents : []
  return {
    ...Object.fromEntries(locationKeys.map((key) => [key, text(review[key]) || null])),
    incidents: items.map((item) => ({
      device: text(item.device) || null,
      issue: text(item.issue) || null,
      evidence: text(item.evidence),
    })).filter((item) => item.device || item.issue || item.evidence),
  }
}
