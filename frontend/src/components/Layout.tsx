import React from 'react'
import { NavLink, useLocation } from 'react-router-dom'

interface LayoutProps {
  children: React.ReactNode
}

const navItems = [
  { to: '/', label: '仪表盘', icon: '⚡' },
  { to: '/requirements', label: '需求文档', icon: '📋' },
  { to: '/test-plan', label: '测试计划', icon: '📝' },
  { to: '/test-case-design', label: '用例设计', icon: '📊' },
  { to: '/test-execution', label: '测试执行', icon: '🚀' },
  { to: '/defects', label: '缺陷管理', icon: '🐛' },
  { to: '/comprehensive-report', label: '测试报告', icon: '📄' },
  { to: '/approval', label: '审批上线', icon: '✓' },
  { to: '/docs', label: '文档中心', icon: '📁' },
]

export default function Layout({ children }: LayoutProps) {
  const location = useLocation()

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="sidebar-header">
          <div className="logo">QA</div>
          <div>
            <h2>Agent Quality</h2>
            <span className="sidebar-subtitle">LangChain · LangGraph 驱动</span>
          </div>
        </div>
        <nav className="nav">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}
            >
              <span className="nav-icon">{item.icon}</span>
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-footer">
          <div className="pipeline-indicator">
            <span className="dot active"></span>
            <span>LangGraph Agent · 质量卡点 #2</span>
          </div>
        </div>
      </aside>
      <main className="main-content">
        <header className="topbar">
          <div className="topbar-left">
            <h1>
              {navItems.find((item) => item.to === location.pathname)?.label || '自动化测试系统'}
            </h1>
          </div>
          <div className="topbar-right">
            <span className="badge badge-success">在线</span>
            <span className="badge">v3.0.0 (LangChain)</span>
          </div>
        </header>
        <div className="page-content">{children}</div>
      </main>
    </div>
  )
}
