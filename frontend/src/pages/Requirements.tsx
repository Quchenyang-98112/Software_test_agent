import React, { useState, useEffect, useRef } from 'react'
import { api } from '../services/api'
import type { RequirementDocument } from '../types'

export default function RequirementsPage() {
  const [docs, setDocs] = useState<RequirementDocument[]>([])
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState('')
  const [uploadTitle, setUploadTitle] = useState('')
  const [selectedDoc, setSelectedDoc] = useState<RequirementDocument | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)

  useEffect(() => { loadDocs() }, [])

  async function loadDocs() {
    try {
      const res = await api.listRequirements()
      setDocs(res.data.documents)
    } catch (e: any) { setMessage(`加载失败: ${e.message}`) }
  }

  async function handleUpload() {
    const file = fileRef.current?.files?.[0]
    if (!file) { setMessage('请选择文件'); return }
    setLoading(true); setMessage('')
    try {
      await api.uploadRequirement(file, uploadTitle || undefined)
      setUploadTitle('')
      if (fileRef.current) fileRef.current.value = ''
      setMessage('上传成功')
      await loadDocs()
    } catch (e: any) { setMessage(`上传失败: ${e.message}`) }
    finally { setLoading(false) }
  }

  async function handleDelete(docId: string) {
    if (!confirm('确定删除此需求文档？')) return
    try {
      await api.deleteRequirement(docId)
      setMessage('删除成功')
      if (selectedDoc?.id === docId) setSelectedDoc(null)
      loadDocs()
    } catch (e: any) { setMessage(`删除失败: ${e.message}`) }
  }

  return (
    <div className="page-container">
      <h2>📋 需求文档管理</h2>
      <p className="section-desc">
        上传和管理软件需求文档。文档将作为测试计划、用例设计的依据。
        <br/><small>（预留API接口，待同事的需求分析Agent就绪后可直接对接）</small>
      </p>
      {message && <div className={`api-message ${message.includes('成功') ? 'success' : 'error'}`}>{message}</div>}

      {/* 上传区 */}
      <div className="section">
        <h3>📤 上传需求文档</h3>
        <div className="card">
          <div className="form-row">
            <input
              type="file"
              ref={fileRef}
              accept=".md,.txt,.docx,.pdf,.json"
              style={{ flex: 1 }}
            />
            <input
              type="text"
              placeholder="文档标题（可选）"
              value={uploadTitle}
              onChange={(e) => setUploadTitle(e.target.value)}
              style={{ flex: 1, marginLeft: 12 }}
            />
            <button className="btn btn-primary" onClick={handleUpload} disabled={loading}>
              {loading ? '上传中...' : '上传'}
            </button>
          </div>
        </div>
      </div>

      {/* 文档列表 */}
      <div className="section">
        <h3>📚 需求文档列表 ({docs.length})</h3>
        <div style={{ display: 'grid', gridTemplateColumns: selectedDoc ? '1fr 1fr' : '1fr', gap: 16 }}>
          <div>
            {docs.length === 0 ? (
              <div className="card" style={{ textAlign: 'center', color: '#999', padding: 40 }}>暂无需求文档，请上传</div>
            ) : (
              <table className="data-table">
                <thead><tr><th>标题</th><th>文件名</th><th>来源</th><th>上传时间</th><th>操作</th></tr></thead>
                <tbody>
                  {docs.map(doc => (
                    <tr key={doc.id} style={{ background: selectedDoc?.id === doc.id ? '#eef2ff' : undefined }}>
                      <td><a href="#" onClick={(e) => { e.preventDefault(); setSelectedDoc(doc) }}>{doc.title}</a></td>
                      <td>{doc.filename}</td>
                      <td><span className={`badge ${doc.source === 'agent' ? 'badge-success' : ''}`}>{doc.source === 'agent' ? 'Agent' : '手动'}</span></td>
                      <td>{new Date(doc.uploaded_at).toLocaleString()}</td>
                      <td>
                        <a href={api.downloadRequirementUrl(doc.id)} download className="btn btn-sm" style={{ marginRight: 8 }}>下载</a>
                        <button className="btn btn-sm btn-danger" onClick={() => handleDelete(doc.id)}>删除</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>

          {/* 文档预览 */}
          {selectedDoc && (
            <div className="card">
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 12 }}>
                <h4 style={{ margin: 0 }}>{selectedDoc.title}</h4>
                <button className="btn btn-sm" onClick={() => setSelectedDoc(null)}>关闭</button>
              </div>
              <div className="file-info">
                <span>📄 {selectedDoc.filename}</span>
                <span>来源: {selectedDoc.source === 'agent' ? 'Agent自动生成' : '手动上传'}</span>
                <span>上传时间: {new Date(selectedDoc.uploaded_at).toLocaleString()}</span>
              </div>
              <div className="doc-preview" style={{ maxHeight: 400, overflowY: 'auto', whiteSpace: 'pre-wrap', fontFamily: 'monospace', fontSize: 13, background: '#f8f9fa', padding: 12, borderRadius: 6, marginTop: 12 }}>
                {selectedDoc.content.slice(0, 5000)}
                {selectedDoc.content.length > 5000 && <div style={{ color: '#999', marginTop: 8 }}>...（内容已截断，请下载查看完整文档）</div>}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
