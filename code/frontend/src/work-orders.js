export const priorityLabels = {
  low: '低',
  normal: '普通',
  high: '高',
  urgent: '紧急',
}

export const workOrderStatusLabels = {
  draft: '草稿',
  pending: '待受理',
  in_progress: '处理中',
  completed: '已完成',
  cancelled: '已取消',
}

const workflowTransitions = {
  draft: ['pending'],
  pending: ['in_progress', 'cancelled'],
  in_progress: ['completed'],
  completed: [],
  cancelled: [],
}

export function allowedNextStatuses(status) {
  return workflowTransitions[status] || []
}

export const nextStatusLabels = {
  pending: '提交受理',
  in_progress: '开始处理',
  completed: '标记完成',
  cancelled: '取消工单',
}
