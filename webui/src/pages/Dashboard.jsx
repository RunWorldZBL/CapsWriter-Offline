import { useEffect, useState } from 'react'
import { Card, Descriptions, Table, Tag, message } from 'antd'
import { api } from '../api'

export default function Dashboard() {
  const [data, setData] = useState(null)
  useEffect(() => {
    // 首次失败提示用户，轮询失败静默（角色热重载后 5 秒内可见变化）
    api.status().then(setData).catch((e) => message.error(e.message))
    const t = setInterval(() => {
      api.status().then(setData).catch(() => {})
    }, 5000)
    return () => clearInterval(t)
  }, [])
  if (!data) return <Card loading title="运行状态" />
  return (
    <Card title="运行状态">
      <Descriptions column={1} bordered size="small">
        <Descriptions.Item label="版本">{data.version}</Descriptions.Item>
        <Descriptions.Item label="LLM 润色">
          {data.llm_enabled ? <Tag color="green">已启用</Tag> : <Tag>未启用</Tag>}
        </Descriptions.Item>
        <Descriptions.Item label="热词数量">{data.hotword_count}</Descriptions.Item>
        <Descriptions.Item label="面板地址">{`http://127.0.0.1:${data.port}`}</Descriptions.Item>
      </Descriptions>
      <Table
        style={{ marginTop: 16 }}
        size="small"
        rowKey="name"
        pagination={false}
        dataSource={data.roles}
        columns={[
          { title: '角色', dataIndex: 'name' },
          { title: 'Provider', dataIndex: 'provider' },
          { title: '模型', dataIndex: 'model' },
          {
            title: '启用', dataIndex: 'enabled',
            render: (v) => (v ? <Tag color="green">是</Tag> : <Tag>否</Tag>),
          },
        ]}
      />
    </Card>
  )
}
