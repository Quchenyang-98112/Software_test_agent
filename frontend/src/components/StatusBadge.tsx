export default function StatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    passed: 'badge-success',
    completed: 'badge-success',
    approved: 'badge-success',
    failed: 'badge-danger',
    pending: 'badge-pending',
    running: 'badge-running',
    error: 'badge-warning',
  }

  const label: Record<string, string> = {
    passed: '通过',
    completed: '完成',
    approved: '已审批',
    failed: '失败',
    pending: '待处理',
    running: '运行中',
    error: '异常',
  }

  return <span className={`badge ${map[status] || ''}`}>{label[status] || status}</span>
}
