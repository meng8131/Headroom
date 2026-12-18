'use strict'

// Only successful panel samples. No history file, polling or extra engine calls.
const memoryTrend = (() => {
  let points = []
  const windowMs = 600000
  function record(report, now = Date.now()) {
    const mb = report.application_usage.measured_total_mb
    if (!Number.isFinite(mb) || mb < 0 || !report.libproc_sampled_count) return
    points = points.filter(p => p.time <= now && now - p.time < windowMs).slice(-599)
    points.push({time:now, gb:mb/1024})
  }
  function chart(now = Date.now()) {
    const recent = points.filter(p => p.time <= now && now - p.time < windowMs)
    const label = '<small>近 10 分钟'
    if (recent.length < 2) return '<div class="trend">'+label+'</small><small class="waiting">等待更多采样</small></div>'
    const values = recent.map(p=>p.gb)
    const peak = Math.max(...values)
    const low = Math.min(...values)
    const range = Math.max(1,peak-low)
    const coords = recent.map(p => {
      const x = 2+240*(1-(now-p.time)/windowMs)
      const y = 18-28*(p.gb-(peak+low)/2)/range
      return x.toFixed(2)+','+y.toFixed(2)
    })
    const [x,y] = coords.at(-1).split(',')
    return `<div class="trend">${label}<br>峰值 ${peak.toFixed(1)} GB</small>
      <svg viewBox="0 0 244 36" role="img" aria-label="近十分钟 ${recent.length} 次实占采样">
      <path d="M0 5H244M0 18H244M0 31H244" stroke="currentColor" opacity=".25" stroke-dasharray="2 3"/>
      <polyline points="${coords.join(' ')}" stroke="currentColor" fill="none" stroke-width="1.6"/>
      <circle cx="${x}" cy="${y}" r="2" fill="currentColor"/></svg></div>`
  }
  return {record,chart}
})()

function alternateGauges(ratio) {
  const marks = Array.from({length:21},(_,i) =>
    `<path transform="rotate(${(i-10)*5.5} 72 88)" d="M72 8v${i%2?4:8}" stroke="#453c2b"/>`).join('')
  return `<svg class="ring" width="46" height="46" viewBox="0 0 48 48" fill="none" stroke-width="4">
    <circle cx="24" cy="24" r="21" stroke="currentColor" opacity=".2"/>
    <circle cx="24" cy="24" r="21" stroke="currentColor" transform="rotate(-90 24 24)" pathLength="100" stroke-dasharray="${ratio*100} 100"/></svg>
    <div class="dial"><svg viewBox="0 0 144 64">${marks}
    <g fill="#443b2c" font-size="8"><text x="15" y="57">0</text><text x="68" y="25">50</text><text x="115" y="57">100</text></g>
    <path transform="rotate(${(ratio-.5)*110} 72 88)" d="M72 88V7" stroke="#ad351f" stroke-width="1.7"/></svg></div>`
}
