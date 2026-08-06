import { useEffect, useState } from 'react'
import { Tabs, Select, Button, message, Space, Tag } from 'antd'
import CodeMirror from '@uiw/react-codemirror'
import { python } from '@codemirror/lang-python'
import { api } from '../api'

const RELOAD_TIPS = {
  hot: '已保存并热生效',
  'restart-server': '已保存，需重启服务端生效',
  none: '已保存（该文件当前未被程序引用）',
}

const RELOAD_TAGS = {
  hot: <Tag color="green">热生效</Tag>,
  'restart-server': <Tag color="orange">需重启服务端</Tag>,
  none: <Tag>未被引用</Tag>,
}

export default function ConfigEditor() {
  const [kind, setKind] = useState('role')
  const [files, setFiles] = useState([])
  const [current, setCurrent] = useState(null)
  const [reload, setReload] = useState(null)
  const [content, setContent] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    api.files().then((d) => setFiles(d.files)).catch((e) => message.error(e.message))
  }, [])

  const options = files
    .filter((f) => f.kind === kind)
    .map((f) => ({ label: f.name, value: f.path, reload: f.reload }))

  const load = (path) => {
    setCurrent(path)
    setReload(options.find((o) => o.value === path)?.reload || null)
    api.readFile(path).then((d) => setContent(d.content)).catch((e) => message.error(e.message))
  }

  const save = () => {
    setSaving(true)
    api.saveFile(current, content)
      .then((d) => {
        message.success(RELOAD_TIPS[d.reload] || '已保存')
        if (kind === 'role') message.info('若修改未生效，请到日志页查看重载错误')
      })
      .catch((e) => message.error(e.message))
      .finally(() => setSaving(false))
  }

  return (
    <>
      <Tabs
        activeKey={kind}
        onChange={(k) => { setKind(k); setCurrent(null); setReload(null); setContent('') }}
        items={[
          { key: 'role', label: 'LLM 角色' },
          { key: 'hotword', label: '热词' },
        ]}
      />
      <Space style={{ marginBottom: 12 }}>
        <Select
          style={{ width: 240 }}
          placeholder="选择文件"
          value={current}
          onChange={load}
          options={options}
        />
        {reload && RELOAD_TAGS[reload]}
        <Button type="primary" disabled={!current} loading={saving} onClick={save}>
          保存
        </Button>
      </Space>
      <CodeMirror
        value={content}
        height="65vh"
        extensions={kind === 'role' ? [python()] : []}
        onChange={setContent}
      />
    </>
  )
}
