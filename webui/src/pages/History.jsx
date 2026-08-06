import { useEffect, useRef, useState } from 'react'
import { Tree, Card, Empty, Tag, message } from 'antd'
import ReactMarkdown from 'react-markdown'
import { api } from '../api'
import { parseHash, nav } from '../router'

// 解析归档 md 为条目：[{title, audio, body}]
// 日记格式: [HH:MM:SS](assets/xxx%20yyy.mp3) 文本...  或  [HH:MM:SS](2026/08/assets/xxx.mp3) 文本...
// LLM 格式:  #### [[HH:MM:SS]]((文件名.mp3)   或   #### [HH:MM:SS]
const safeDecode = (s) => { try { return decodeURIComponent(s) } catch { return s } }

function parseArchive(md, mdPath) {
  const dir = mdPath.split('/').slice(0, -1).join('/')
  const entries = []
  let cur = null
  const push = () => { if (cur) entries.push(cur) }
  for (const line of md.split('\n')) {
    // 两种音频路径格式共存：旧条目为 assets/xxx.mp3（%20 编码），新条目为 2026/08/assets/xxx.mp3（根相对）
    const diary = line.match(/^\[(\d{2}:\d{2}:\d{2})\]\(((?:\d{4}\/\d{2}\/)?assets\/.+\.(?:mp3|wav))\)/i)
    const llmAudio = line.match(/^#### \[\[([\d:]+)\]\]\(\((.+)\)$/)
    const llmPlain = line.match(/^#### \[([\d:]+)\]$/)
    const diaryBare = line.match(/^(\d{2}:\d{2}:\d{2})\s/) // 无音频日记行（save_audio 关闭时）
    if (diary) {
      push()
      const raw = /^\d{4}\/\d{2}\//.test(diary[2]) ? diary[2] : `${dir}/${diary[2]}`
      cur = {
        title: diary[1],
        audio: safeDecode(raw),
        body: line.slice(diary[0].length).trim() + '\n',
      }
    } else if (llmAudio) {
      push()
      // 文件名本身以 ( 开头，结尾多一个 )，去掉
      const filename = safeDecode(llmAudio[2].replace(/\)$/, ''))
      cur = { title: llmAudio[1], audio: `${dir}/assets/${filename}`, body: '' }
    } else if (llmPlain) {
      push()
      cur = { title: llmPlain[1], audio: null, body: '' }
    } else if (diaryBare && !line.startsWith('**')) {
      push()
      cur = { title: diaryBare[1], audio: null, body: line.slice(diaryBare[0].length).trim() + '\n' }
    } else if (cur) {
      cur.body += line + '\n'
    } else {
      cur = { title: null, audio: null, body: line + '\n' } // 文件头（正则提示块等）
    }
  }
  push()
  return entries
}

// 解析 LLM 记录文件，返回 { 'HH:MM:SS': '润色文本' }
function parsePolished(md) {
  const map = {}
  for (const sec of md.split(/^#### /m).slice(1)) {
    const t = sec.match(/^\[\[?([\d:]+)\]/)
    const out = sec.match(/\*\*输出\*\*：([\s\S]*?)(?:\n\n---|\n---|$)/)
    if (t && out) map[t[1]] = out[1].trim()
  }
  return map
}

// 若 path 是日记文件（文件名 stem 不含 `-`，如 05.md），从归档树找同月的 LLM 记录兄弟文件
// （如 05-默认.md），返回 [{path, role}]；否则返回 []
function findPolishedSiblings(archives, path) {
  const name = path.split('/').pop()
  const stem = name.replace(/\.md$/i, '')
  if (stem.includes('-')) return []
  const dir = path.split('/').slice(0, -1).join('/')
  const siblings = []
  for (const y of archives || []) {
    for (const m of y.months) {
      if (`${y.year}/${m.month}` !== dir) continue
      for (const f of m.files) {
        const fstem = f.name.replace(/\.md$/i, '')
        if (f.name.endsWith('.md') && fstem.startsWith(stem + '-')) {
          siblings.push({ path: f.path, role: fstem.slice(stem.length + 1) })
        }
      }
    }
  }
  return siblings
}

function toTree(archives) {
  return archives.map((y) => ({
    title: y.year,
    key: y.year,
    children: y.months.map((m) => ({
      title: m.month,
      key: `${y.year}/${m.month}`,
      children: m.files.map((f) => ({ title: f.name, key: f.path, isLeaf: true })),
    })),
  }))
}

// filePath（如 2026/08/xxx.md）的父节点 key：['2026', '2026/08']
function parentKeys(path) {
  const parts = path.split('/')
  const keys = []
  for (let i = 1; i < parts.length - 1; i++) keys.push(parts.slice(0, i).join('/'))
  return keys
}

export default function History() {
  const [tree, setTree] = useState([])
  const [expandedKeys, setExpandedKeys] = useState([])
  const [entries, setEntries] = useState(null)
  const [polishedMap, setPolishedMap] = useState(null) // { 'HH:MM:SS': [{ role, text }] }
  const [filePath, setFilePath] = useState(() => {
    const h = parseHash()
    return h.page === 'history' ? h.param : null
  })
  const listRef = useRef(null) // 右侧滚动容器
  const pathRef = useRef(filePath) // 当前文件路径，用于丢弃过期的响应
  const lastContent = useRef(null) // 上一次拉取到的文件内容，用于轮询 diff
  const stickTopRef = useRef(false) // 轮询更新前用户是否本来就在容器顶部附近
  const scrollTopRef = useRef(false) // loadFile 成功后滚回顶部的标记
  const archivesRef = useRef([]) // /api/archives 原始返回，用于查找日记的 LLM 记录兄弟文件
  const firstLoad = useRef(true)

  // 拉取文件内容并合并润色结果：日记文件额外拉取同月兄弟 LLM 记录，
  // 返回 { entries, polishedMap, fingerprint }（fingerprint 用于轮询 diff）
  const fetchMerged = (path) =>
    api.archive(path).then(async (d) => {
      const entries = parseArchive(d.content, path).reverse() // 最新条目在前
      const polishedMap = {}
      const parts = [d.content]
      for (const s of findPolishedSiblings(archivesRef.current, path)) {
        try {
          const sd = await api.archive(s.path)
          parts.push(sd.content)
          for (const [time, text] of Object.entries(parsePolished(sd.content))) {
            ;(polishedMap[time] = polishedMap[time] || []).push({ role: s.role, text })
          }
        } catch { /* 兄弟文件被删等，静默跳过 */ }
      }
      return { entries, polishedMap, fingerprint: parts.join('\n ') }
    })

  const loadFile = (path, silent) =>
    fetchMerged(path)
      .then((r) => {
        if (path !== pathRef.current) return // 过期响应（快速切换文件时后到的旧请求），丢弃
        lastContent.current = r.fingerprint
        scrollTopRef.current = true // 打开文件回顶部（最新条目在上）
        setEntries(r.entries)
        setPolishedMap(r.polishedMap)
      })
      .catch((e) => { if (!silent) message.error(e.message) })

  // 首次加载归档树 + 按 hash 恢复当前文件；之后每 5 秒轮询归档树（内容变化才更新）
  useEffect(() => {
    api.archives()
      .then((d) => {
        archivesRef.current = d.archives
        setTree(toTree(d.archives))
      })
      .catch((e) => message.error(e.message))
    const t = setInterval(() => {
      api.archives()
        .then((d) => {
          archivesRef.current = d.archives
          setTree((prev) => {
            const next = toTree(d.archives)
            return JSON.stringify(prev) === JSON.stringify(next) ? prev : next
          })
        })
        .catch(() => {})
    }, 5000)
    return () => clearInterval(t)
  }, [])

  // 挂载后若 hash 带文件路径则自动加载，并展开其父节点
  useEffect(() => {
    if (filePath && firstLoad.current) {
      firstLoad.current = false
      setExpandedKeys((keys) => [...new Set([...keys, ...parentKeys(filePath)])])
      loadFile(filePath)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // hash 变化驱动文件选择：param 变化时加载，param 为 null 时清空
  useEffect(() => {
    const onHash = () => {
      const h = parseHash()
      if (h.page !== 'history') return
      pathRef.current = h.param
      setFilePath(h.param)
      if (h.param) {
        setExpandedKeys((keys) => [...new Set([...keys, ...parentKeys(h.param)])])
        loadFile(h.param)
      } else {
        lastContent.current = null
        setEntries(null)
        setPolishedMap(null)
      }
    }
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // 当前文件内容每 5 秒轮询，有新内容（实时追加，含兄弟 LLM 记录变化）才刷新；失败静默
  useEffect(() => {
    const t = setInterval(() => {
      if (!filePath) return
      fetchMerged(filePath)
        .then((r) => {
          if (filePath !== pathRef.current) return // 过期响应，丢弃（双保险）
          if (r.fingerprint === lastContent.current) return
          const el = listRef.current
          stickTopRef.current = !!el && el.scrollTop <= 100
          lastContent.current = r.fingerprint
          setEntries(r.entries)
          setPolishedMap(r.polishedMap)
        })
        .catch(() => {})
    }, 5000)
    return () => clearInterval(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filePath])

  // 内容更新后的滚动：打开文件回顶部（优先），轮询追加时本来在顶部附近才贴顶
  useEffect(() => {
    const el = listRef.current
    if (!el) return
    if (scrollTopRef.current) {
      scrollTopRef.current = false
      stickTopRef.current = false
      el.scrollTop = 0
    } else if (stickTopRef.current) {
      stickTopRef.current = false
      el.scrollTop = 0
    }
  }, [entries])

  const onSelect = (keys) => {
    if (!keys.length || !String(keys[0]).endsWith('.md')) return
    nav('history', String(keys[0])) // 加载由 hashchange 驱动，避免重复请求
  }

  return (
    <div style={{ display: 'flex', gap: 16, height: 'calc(100vh - 48px)' }}>
      <Card title="归档" style={{ width: 280, flexShrink: 0, height: '100%', overflowY: 'auto' }}>
        {tree.length ? (
          <Tree
            treeData={tree}
            onSelect={onSelect}
            selectedKeys={filePath ? [filePath] : []}
            expandedKeys={expandedKeys}
            onExpand={setExpandedKeys}
          />
        ) : <Empty />}
      </Card>
      <div ref={listRef} style={{ flex: 1, height: '100%', overflowY: 'auto' }}>
        {!entries && <Empty description="选择左侧文件查看" style={{ marginTop: 80 }} />}
        {entries && entries.map((e, i) => (
          <Card key={i} size="small" style={{ marginBottom: 12 }}
                title={e.title || '文件头'}>
            {e.audio && (
              <audio controls src={api.audioUrl(e.audio)} style={{ width: '100%', marginBottom: 8 }} />
            )}
            <ReactMarkdown>{e.body}</ReactMarkdown>
            {polishedMap && polishedMap[e.title]?.map(({ role, text }) => (
              <div key={role} style={{
                background: '#f6ffed', border: '1px solid #b7eb8f', borderRadius: 6,
                padding: '8px 12px', marginTop: 8, whiteSpace: 'pre-wrap',
              }}>
                <Tag color="green">{role}</Tag>{text}
              </div>
            ))}
          </Card>
        ))}
      </div>
    </div>
  )
}
