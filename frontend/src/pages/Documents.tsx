import { useState, useEffect } from 'react'
import { api } from '../services/api'
import type { Document } from '../types'

export default function DocumentsPage() {
  const [docs, setDocs] = useState<Document[]>([])
  const [selectedDoc, setSelectedDoc] = useState<Document | null>(null)
  const [loading, setLoading] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [typeFilter, setTypeFilter] = useState<string>('all')
  const [message, setMessage] = useState('')

  const fetchDocs = async () => {
    try {
      const res = await api.listDocs()
      setDocs(res.data?.documents || [])
    } catch (e) {
      console.error(e)
    }
  }

  useEffect(() => {
    fetchDocs()
  }, [])

  const viewDoc = async (docId: string) => {
    setLoading(true)
    try {
      const res = await api.getDoc(docId)
      setSelectedDoc(res.data)
    } catch (e) {
      console.error(e)
    } finally {
      setLoading(false)
    }
  }

  const generateDoc = async (docType: 'dev_manual' | 'user_guide') => {
    setGenerating(true)
    setMessage('')
    try {
      await api.generateDoc(docType)
      await fetchDocs()
      setMessage(`文档生成成功`)
    } catch (e: any) {
      setMessage(`生成失败: ${e.message}`)
    } finally {
      setGenerating(false)
    }
  }

  // 删除文档
  const deleteDoc = async (docId: string, e: React.MouseEvent) => {
    e.stopPropagation()
    if (!window.confirm('确定要删除这篇文档吗？此操作不可恢复。')) return
    try {
      await api.deleteDoc(docId)
      setMessage('文档已删除')
      if (selectedDoc?.id === docId) setSelectedDoc(null)
      await fetchDocs()
    } catch (err: any) {
      setMessage(`删除失败: ${err.message}`)
    }
  }

  // 下载文档
  const downloadDoc = (doc: Document, e: React.MouseEvent) => {
    e.stopPropagation()
    const ext = '.md'
    const filename = `${doc.title.replace(/[\\/:*?"<>|]/g, '_')}${ext}`
    const blob = new Blob([doc.content], { type: 'text/markdown;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
    setMessage(`已下载: ${filename}`)
  }

  // 下载当前查看的文档
  const downloadCurrentDoc = () => {
    if (!selectedDoc) return
    const ext = '.md'
    const filename = `${selectedDoc.title.replace(/[\\/:*?"<>|]/g, '_')}${ext}`
    const blob = new Blob([selectedDoc.content], { type: 'text/markdown;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
    setMessage(`已下载: ${filename}`)
  }

  // 筛选和搜索
  const filteredDocs = docs.filter((d) => {
    const matchType = typeFilter === 'all' || d.doc_type === typeFilter
    const query = searchQuery.toLowerCase()
    const matchSearch =
      !query ||
      d.title.toLowerCase().includes(query) ||
      d.content.toLowerCase().includes(query) ||
      d.doc_type.toLowerCase().includes(query)
    return matchType && matchSearch
  })

  const devDocs = filteredDocs.filter((d) => d.doc_type === 'dev_manual')
  const userDocs = filteredDocs.filter((d) => d.doc_type === 'user_guide')
  const testDocs = filteredDocs.filter((d) => d.doc_type === 'test_report')

  const renderMarkdown = (content: string) => {
    return content
      .replace(/^### (.+)$/gm, '<h4>$1</h4>')
      .replace(/^## (.+)$/gm, '<h3>$1</h3>')
      .replace(/^# (.+)$/gm, '<h2>$1</h2>')
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/`{3}(\w*)\n([\s\S]*?)`{3}/g, '<pre><code>$2</code></pre>')
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/^- (.+)$/gm, '<li>$1</li>')
      .replace(/^\|(.+)\|$/gm, (match) => {
        const cells = match.split('|').filter((c) => c.trim())
        if (match.includes('---')) return '<tr class="sep"></tr>'
        const tag = match.includes('---') ? 'th' : 'td'
        return `<tr>${cells.map((c) => `<${tag}>${c.trim()}</${tag}>`).join('')}</tr>`
      })
      .replace(/\n\n/g, '<br/><br/>')
  }

  const getTypeLabel = (docType: string) => {
    switch (docType) {
      case 'dev_manual': return '开发手册'
      case 'user_guide': return '用户使用说明'
      case 'test_report': return '测试报告'
      default: return docType
    }
  }

  return (
    <div className="docs-page">
      <div className="section">
        <div className="doc-actions">
          <button
            className="btn btn-outline"
            onClick={() => generateDoc('dev_manual')}
            disabled={generating}
          >
            生成《开发手册》
          </button>
          <button
            className="btn btn-outline"
            onClick={() => generateDoc('user_guide')}
            disabled={generating}
          >
            生成《用户使用说明》
          </button>
        </div>
        {message && <div className="message-box" style={{ marginTop: '12px' }}>{message}</div>}
      </div>

      <div className="doc-layout">
        <div className="doc-sidebar">
          {/* 搜索和筛选栏 */}
          <div className="doc-search-bar">
            <input
              className="doc-search-input"
              type="text"
              placeholder="搜索文档标题/内容..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
            <select
              className="doc-type-filter"
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
            >
              <option value="all">全部</option>
              <option value="dev_manual">开发手册</option>
              <option value="user_guide">用户说明</option>
              <option value="test_report">测试报告</option>
            </select>
            <span className="doc-search-count">{filteredDocs.length}篇</span>
          </div>

          {devDocs.length > 0 && (
            <div className="doc-group">
              <h4>开发手册 ({devDocs.length})</h4>
              {devDocs.map((doc) => (
                <div key={doc.id} className={`doc-item ${selectedDoc?.id === doc.id ? 'selected' : ''}`}>
                  <div className="doc-item-wrapper">
                    <div className="doc-item-left" onClick={() => viewDoc(doc.id)}>
                      <div className="doc-item-title">{doc.title}</div>
                      <div className="doc-item-meta">
                        v{doc.version} · {new Date(doc.generated_at).toLocaleString('zh-CN')}
                      </div>
                    </div>
                    <div className="doc-item-actions">
                      <button
                        className="doc-action-btn download"
                        title="下载为 Markdown"
                        onClick={(e) => downloadDoc(doc, e)}
                      >
                        ⬇
                      </button>
                      <button
                        className="doc-action-btn delete"
                        title="删除此文档"
                        onClick={(e) => deleteDoc(doc.id, e)}
                      >
                        🗑
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}

          {userDocs.length > 0 && (
            <div className="doc-group">
              <h4>用户使用说明 ({userDocs.length})</h4>
              {userDocs.map((doc) => (
                <div key={doc.id} className={`doc-item ${selectedDoc?.id === doc.id ? 'selected' : ''}`}>
                  <div className="doc-item-wrapper">
                    <div className="doc-item-left" onClick={() => viewDoc(doc.id)}>
                      <div className="doc-item-title">{doc.title}</div>
                      <div className="doc-item-meta">
                        v{doc.version} · {new Date(doc.generated_at).toLocaleString('zh-CN')}
                      </div>
                    </div>
                    <div className="doc-item-actions">
                      <button
                        className="doc-action-btn download"
                        title="下载为 Markdown"
                        onClick={(e) => downloadDoc(doc, e)}
                      >
                        ⬇
                      </button>
                      <button
                        className="doc-action-btn delete"
                        title="删除此文档"
                        onClick={(e) => deleteDoc(doc.id, e)}
                      >
                        🗑
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}

          {testDocs.length > 0 && (
            <div className="doc-group">
              <h4>测试报告 ({testDocs.length})</h4>
              {testDocs.map((doc) => (
                <div key={doc.id} className={`doc-item ${selectedDoc?.id === doc.id ? 'selected' : ''}`}>
                  <div className="doc-item-wrapper">
                    <div className="doc-item-left" onClick={() => viewDoc(doc.id)}>
                      <div className="doc-item-title">{doc.title}</div>
                      <div className="doc-item-meta">
                        v{doc.version} · {new Date(doc.generated_at).toLocaleString('zh-CN')}
                      </div>
                    </div>
                    <div className="doc-item-actions">
                      <button
                        className="doc-action-btn download"
                        title="下载为 Markdown"
                        onClick={(e) => downloadDoc(doc, e)}
                      >
                        ⬇
                      </button>
                      <button
                        className="doc-action-btn delete"
                        title="删除此文档"
                        onClick={(e) => deleteDoc(doc.id, e)}
                      >
                        🗑
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}

          {filteredDocs.length === 0 && (
            <div className="empty-state">
              <p>{searchQuery || typeFilter !== 'all' ? '没有匹配的文档' : '暂无文档，请先执行测试并审批上线'}</p>
            </div>
          )}
        </div>

        <div className="doc-content">
          {selectedDoc ? (
            <div className="doc-viewer">
              <div className="doc-viewer-header">
                <span className="doc-type-badge">
                  {getTypeLabel(selectedDoc.doc_type)}
                </span>
                <span className="doc-version">v{selectedDoc.version}</span>
                <div className="doc-viewer-actions">
                  <button className="btn btn-outline btn-sm" onClick={downloadCurrentDoc}>
                    ⬇ 下载 Markdown
                  </button>
                  <button
                    className="btn btn-outline btn-sm"
                    style={{ color: 'var(--danger)', borderColor: '#fecaca' }}
                    onClick={() => {
                      if (window.confirm('确定要删除这篇文档吗？')) {
                        api.deleteDoc(selectedDoc.id).then(() => {
                          setSelectedDoc(null)
                          fetchDocs()
                          setMessage('文档已删除')
                        })
                      }
                    }}
                  >
                    🗑 删除
                  </button>
                </div>
              </div>
              <div
                className="doc-body markdown-body"
                dangerouslySetInnerHTML={{ __html: renderMarkdown(selectedDoc.content) }}
              />
              <div className="doc-footer">
                生成时间: {new Date(selectedDoc.generated_at).toLocaleString('zh-CN')}
              </div>
            </div>
          ) : (
            <div className="empty-detail">
              <div className="empty-icon">DOC</div>
              <p>选择一篇文档查看内容</p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
