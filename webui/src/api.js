async function req(url, opts) {
  const r = await fetch(url, opts)
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(data.error || `${r.status} ${r.statusText}`)
  return data
}

export const api = {
  status: () => req('/api/status'),
  files: () => req('/api/files'),
  readFile: (p) => req('/api/file?path=' + encodeURIComponent(p)),
  saveFile: (path, content) => req('/api/file', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path, content }),
  }),
  archives: () => req('/api/archives'),
  archive: (p) => req('/api/archive?path=' + encodeURIComponent(p)),
  logs: (n = 500) => req('/api/logs?tail=' + n),
  audioUrl: (p) => '/api/audio?path=' + encodeURIComponent(p),
}
