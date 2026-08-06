import { useEffect, useState } from 'react'
import { Layout, Menu } from 'antd'
import { parseHash, nav } from './router'
import Dashboard from './pages/Dashboard'
import History from './pages/History'
import ConfigEditor from './pages/ConfigEditor'
import Logs from './pages/Logs'

const { Sider, Content } = Layout

const PAGES = {
  dashboard: <Dashboard />,
  history: <History />,
  config: <ConfigEditor />,
  logs: <Logs />,
}

const validPage = (p) => (PAGES[p] ? p : 'dashboard')

export default function App() {
  const [page, setPage] = useState(() => validPage(parseHash().page))
  useEffect(() => {
    const onHash = () => setPage(validPage(parseHash().page))
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])
  return (
    <Layout style={{ height: '100vh' }}>
      <Sider theme="light">
        <div style={{ padding: 16, fontWeight: 'bold' }}>CapsWriter 面板</div>
        <Menu
          selectedKeys={[page]}
          onClick={(e) => nav(e.key)}
          items={[
            { key: 'dashboard', label: '仪表盘' },
            { key: 'history', label: '历史记录' },
            { key: 'config', label: '配置编辑' },
            { key: 'logs', label: '日志' },
          ]}
        />
      </Sider>
      <Content style={{ padding: 24, overflow: 'hidden' }}>{PAGES[page]}</Content>
    </Layout>
  )
}
