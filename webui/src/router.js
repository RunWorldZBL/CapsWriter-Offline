// 极简 hash 路由：#/dashboard、#/history、#/history/<url编码的文件路径>、#/config、#/logs
export function parseHash() {
  const raw = location.hash.replace(/^#\/?/, '')
  const [page, ...rest] = raw.split('/')
  return {
    page: page || 'dashboard',
    param: rest.length ? decodeURIComponent(rest.join('/')) : null,
  }
}

export function nav(page, param) {
  const target = '#/' + page + (param ? '/' + encodeURIComponent(param) : '')
  if (location.hash !== target) location.hash = target
}
