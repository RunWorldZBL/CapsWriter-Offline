import { useEffect, useRef, useState } from 'react'
import { Card } from 'antd'
import { api } from '../api'

export default function Logs() {
  const [lines, setLines] = useState([])
  const ref = useRef(null)

  useEffect(() => {
    let alive = true
    const tick = () =>
      api.logs(500).then((d) => { if (alive) setLines(d.lines) }).catch(() => {})
    tick()
    const t = setInterval(tick, 5000)
    return () => { alive = false; clearInterval(t) }
  }, [])

  useEffect(() => {
    if (ref.current) ref.current.scrollTop = ref.current.scrollHeight
  }, [lines])

  return (
    <Card title="客户端日志（client_latest.log）">
      <pre
        ref={ref}
        style={{
          maxHeight: '70vh', overflow: 'auto', background: '#141414',
          color: '#7ee787', padding: 12, fontSize: 12, borderRadius: 6,
        }}
      >
        {lines.join('\n')}
      </pre>
    </Card>
  )
}
