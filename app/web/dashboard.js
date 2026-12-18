'use strict'

// The engine owns process identity and grouping. Only indices into the active
// snapshot are used in DOM attributes. All process-supplied text is escaped.
const panel = document.getElementById('dashboard-view')
const $ = selector => panel.querySelector(selector)
const escapeText = value => String(value ?? '').replace(/[&<>"']/g, ch =>
  ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[ch]))
const total = rows => rows.every(r => Number.isFinite(r.footprint_mb))
  ? rows.reduce((v, r) => v + r.footprint_mb, 0) : null
const mb = n => Number.isFinite(n) ? n.toLocaleString('en-US',{maximumFractionDigits:1}) + ' MB' : '未知'
function duration(raw) {
  const match = /^(?:(\d+)-)?(?:(\d+):)?(\d+):(\d+)$/.exec(raw || '')
  if (!match) return '未知'
  const [,days,hours,minutes,seconds] = match.map(Number)
  return days ? days+' 天 '+(hours||0)+' 小时' : hours ? hours+' 小时 '+minutes+' 分钟' :
    minutes ? minutes+' 分钟' : seconds+' 秒'
}
const size = n => n >= 1024 ? (n/1024).toFixed(1) + ' GB' : mb(n)
const change = n => !Number.isFinite(n) ? '净变化未知' : n === 0 ? '无变化' :
  (n > 0 ? '下降 ' : '上升 ') + size(Math.abs(n))
const categoryName = {top:'Top 10 应用', ai:'AI 专项'}
const outcomes = {completed:'已完成', partial:'部分完成', identity_changed:'实例已变化，请重新选择',
  verification_unknown:'复测失败，结果未知', not_terminated:'未确认退出', noop:'未执行'}
// Local line icons share one optical grid. Only these fixed paths enter the SVG.
const icons = new Map(Object.entries({
  settings: 'M10 2h4l.6 2.4 2.2 1.2 2.4-.7 2 3.5-1.8 1.8v3.6l1.8 1.8-2 3.5-2.4-.7-2.2 1.2L14 22h-4l-.6-2.4-2.2-1.2-2.4.7-2-3.5 1.8-1.8v-3.6L2.8 8.4l2-3.5 2.4.7 2.2-1.2Z M15.6 12a3.6 3.6 0 1 1-7.2 0 3.6 3.6 0 1 1 7.2 0',
  refresh: 'M20.5 12a8.5 8.5 0 1 1-8.5-8.5h3 M12 1l3.5 3L12 7.5',
  arrow: 'M8 4l8 8-8 8',
  plus: 'M5 12h14 M12 5v14',
  'SIG-001':'M3 4h18v6H3z M3 14h18v6H3z M6 7h2 M6 17h2',
  'SIG-002':'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 7v5l4 2',
  'SIG-003':'M8 3v6 M16 3v6 M5 9h14v2a7 7 0 0 1-14 0z M12 18v4',
  'SIG-004':'M3 5h18v14H3z M3 10h18 M6 7.5h1',
  'SIG-005':'M3 4h18v16H3z M7 9l3 3-3 3 M13 15h4',
  'SIG-006':'M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
  'SIG-007':'M3 3h14v13H3z M7 19v2h14V7h-1',
  'SIG-008':'M7 7l-5 5 5 5m10-10 5 5-5 5M14 4l-4 16',
  'SIG-009':'M10 20H3V5h7l2 3h9v5M15 15l6 6m0-6-6 6',
  'SIG-010':'M3 12h4l3-8 4 16 3-8h4',
  fallback:'M12 3l10 18H2zM12 10v4m0 3v.2'
}))
function glyph(name,role='') {
  return `<svg class="glyph ${role}" viewBox="0 0 24 24" aria-hidden="true" fill="none"
    stroke="currentColor" stroke-width="${name==='arrow'?2.6:2}" stroke-linecap="round" stroke-linejoin="round">
    <path d="${icons.get(name)||icons.get('fallback')}"/></svg>`
}
const arrow = glyph('arrow','chevron')
const backIcon = glyph('arrow','back-icon')
document.querySelector('#settings-view .back-btn').insertAdjacentHTML('afterbegin',backIcon)
let report, findings = [], page = 'home', busy = false, notice = '', expired = false
let origin, current, expiryTimer, pending, sessionUnknown = []
const isStale = () => expired || !report || !(report.valid_until > Date.now())
const canOpenSettings = () => !$('dialog[open]')
const header = title => `<div class="line head"><button data-action="home">${backIcon}首页</button>${title}<span></span></div>`
const refresh = '<button class="primary" data-action="refresh">重新采样</button>'
const head = () => `<div class="line head"><span><i class="dot"></i> Headroom</span><div class="group">
 <small>${escapeText(lastSampleTime)}</small><button aria-label="重新采样" data-action="refresh" ${busy?'disabled':''}>${glyph('refresh')}</button>
 <button aria-label="偏好设置" data-action="settings" ${busy?'disabled':''}>${glyph('settings')}</button></div></div>`

function category(key) {
  const rows = report.application_usage[key] || []
  const amount = total(rows)
  const denominator = report.application_usage.measured_total_mb
  const share = denominator > 0 && amount != null ? (amount/denominator*100).toFixed(1)+'%' : '—'
  return {rows,amount,share}
}

// Compare unrounded process usage, independently of system memory pressure.
function usageGauge(measured, ram) {
  const stale = isStale()
  const known = !stale && measured !== null && Number.isFinite(ram) && ram > 0 && measured <= ram
  let level = -1
  let caption = stale ? '上次采样' : '占用未知'
  if (known) {
    const scaled = measured * 10
    level = scaled <= ram * 3 ? 0 : scaled < ram * 6 ? 1 : scaled < ram * 9 ? 2 : 3
    const rounded = (measured / ram * 100).toFixed(1)
    // Avoid pairing a rounded boundary with the adjacent band.
    const percent = level === 1 && rounded === '30.0' ? '&gt;30' :
      level === 1 && rounded === '60.0' ? '&lt;60' :
      level === 2 && rounded === '90.0' ? '&lt;90' : rounded
    caption = percent + '% · ' + ['轻松','正常','偏高','极限'][level]
  }
  const angle = i => (i - 1.5) * 45
  const hint = stale ? '请重新采样' : known ? '已测进程实占 ÷ 物理内存，独立于系统内存压力' : '无法计算进程实占比例'
  return `<div class="usage-gauge" data-level="${level}" role="img" aria-label="进程实占比例，${caption}" title="${hint}">
    ${known?alternateGauges(measured/ram):''}
    <svg class="bands" viewBox="0 0 76 36" width="76" height="36" aria-hidden="true">
      ${[0,1,2,3].map(i=>`<path transform="rotate(${angle(i)} 38 32)" fill="none"
        stroke="${i===level?'var(--arc)':'var(--gauge-track)'}" stroke-width="5" stroke-linecap="round"
        d="M30.49 3.99 A29 29 0 0 1 45.51 3.99"/>`).join('')}
      ${known?`<g class="needle" transform="rotate(${angle(level)} 38 32)" fill="var(--text-primary)">
        <path d="M35.5 32L37.2 11Q38 9 38.8 11L40.5 32Z"/><circle cx="38" cy="32" r="3.5"/></g>`:''}
    </svg><span class="gauge-caption">${caption}</span></div>`
}

function overview() {
  const usage = report.application_usage
  const {total_ram_gb:ram, breakdown} = report.system_memory
  const {used_gb:used, wired_compressed_gb:wired, cache_gb:cache} = breakdown || {}
  const valid = n => Number.isFinite(n) && n >= 0
  const gb = n => valid(n) ? n.toFixed(1)+' GB' : '未知'
  const measured = report.libproc_sampled_count > 0 && valid(usage.measured_total_mb)
    ? usage.measured_total_mb / 1024 : null
  const residual = [used,measured,wired].every(valid) ? used - (measured + wired) : null
  const rows = [
    ['进程实占', measured, 'app', '已测进程的实占总和'],
    ['未归因差额', residual, 'bar-pool', '估算已用扣除进程实占、锁定和压缩后的差额，不能据此判断可释放量'],
    ['锁定与压缩', wired, 'bar-wired', '锁定内存与压缩器占用的物理内存'],
    ['文件缓存', cache, 'bar-cache', '文件缓存估算值，单独列出']
  ]
  const complete = valid(ram) && ram > 0 && [used,measured,wired,cache].every(valid)
  const fits = complete && valid(residual) && used + cache <= ram
  return `<section class="well overview">
    <div class="line"><div class="usage-summary"><h2>进程实占</h2>
    <div class="reading"><b class="big">${valid(measured)?measured.toFixed(1):'—'}</b> GB <small title="物理内存总量">/ ${valid(ram)&&ram>0?ram:'—'} GB</small></div></div>
    ${usageGauge(measured,ram)}</div>
    ${memoryTrend.chart()}
    ${fits ? `<div class="track" title="其余空间 ${gb(ram-used-cache)}" aria-hidden="true">
      ${rows.map(([,n,color])=>`<i style="width:${100*n/ram}%;background:var(--c-${color})"></i>`).join('')}</div>`
      : `<small class="unavailable">${complete?'采样口径不一致':'分类数据不完整'}，暂不显示分段条</small>`}
    <div class="memory-legend">${rows.map(([label,n,color,hint])=>
      `<span title="${hint}" style="--ink:var(--c-${color})">${label}<b>${gb(n)}</b></span>`).join('')}</div>
    <small class="caption-line">占已测进程实占，范围有重叠${usage.missing_count?' · '+usage.missing_count+' 个进程未测得':''}</small>
    <div class="actions shortcuts">${Object.keys(categoryName).map(k=>{
      const {rows,share,amount} = category(k)
      return `<button data-action="${k}"><span>${categoryName[k]}<small>${rows.length?share+' · '+size(amount):'暂无已识别应用'}</small></span>${arrow}</button>`
    }).join('')}</div></section>`
}

function owner(f) {
  const units = f.units || []
  const names = [...new Set(units.map(u=>u.directory || u.host).filter(Boolean))]
  return names.length===1 ? names[0] : names.length ? '多个来源' : '来源未知'
}

function suggestion(f,i) {
  const n = f.units?.length || 0
  return `<button class="rec" data-item="${i}" ${isStale()?'disabled':''}>
   <span class="icon-box">${glyph(f.signature_id,'finding-icon')}</span>
   <span class="grow"><b class="truncate">${escapeText(f.title)}</b>
   <small class="truncate">${escapeText(owner(f))} · ${n} 个实例</small></span>
   <span class="amount">${mb(f.amount)}</span>${arrow}</button>`
}

function historyRows() {
  return [...sessionUnknown, ...(report.lifetime_stats.recent_events || [])].sort((a,b)=>Date.parse(b.timestamp)-Date.parse(a.timestamp)).slice(0,50)
}
function historySummary() {
  if (isStale()) return '<small>数据已过期</small>'+refresh
  const last = historyRows()[0]
  if (report.lifetime_stats.history_unavailable) return '<small>清理记录暂不可用</small>'
  if (!last) return '<small>暂无清理记录</small>'
  if (last.measurement!=='host_delta_v2') return '<small>最近操作 · 旧口径记录</small>'
  return `<small>最近操作 · ${last.processes_cleaned==null?'结果未知':last.processes_cleaned+' 个进程退出'}</small><small>${change(last.host_delta_mb)}</small>`
}

function home() {
  if (!report) return head()+`<div class="quiet" role="status">${escapeText(notice)}${busy?'':refresh}</div>`
  return head()+overview()+(notice?`<div role="status" class="notice">${escapeText(notice)}</div>`:'')+
    `<section class="well suggest"><div class="line"><h2>建议 <span class="count">${findings.length}</span></h2>
    <button class="link bare" data-action="records">清理记录 ${arrow}</button></div>
    <small>按当前占用排序 · 实际可释放量待复测</small>
    <div class="items">${findings.map(suggestion).join('') || '<div class="quiet">本次采样暂无建议</div>'}</div>
    <div class="line foot">${historySummary()}</div></section>`
}

function records() {
  const stats = report.lifetime_stats
  const rows = historyRows()
  return header('清理记录')+`<div class="well"><h2>最近操作 · ${rows.length} 条</h2>
    <small>${stats.history_unavailable?'历史文件不可用，已保留原文件':'宿主占用按操作前后复测 · 旧记录单独标记'}</small></div>
    <div class="ranked history">${rows.map(r=>{
      const legacy = r.measurement!=='host_delta_v2'
      const status = outcomes[r.status] || '已记录'
      return `<details><summary><span class="grow"><b class="truncate">${escapeText(r.target_host || '后台进程')}</b>
        <small>${escapeText(r.timestamp?.replace('T',' ').slice(0,19))} · ${status}</small></span>
        ${legacy?'旧口径':change(r.host_delta_mb)}${arrow}</summary><div class="sub">
        ${r.processes_cleaned==null?'退出数量未知':r.processes_cleaned+' 个进程退出'} · ${legacy?'未计入新口径':'宿主净变化 '+change(r.host_delta_mb)}</div></details>`
    }).join('') || '<div class="quiet">暂无清理记录</div>'}</div>`
}

function apps(key) {
  const {rows,amount,share} = category(key)
  const ai = key==='ai'
  const match = (row,u) => row.root_pids.includes(u.host_pid)
  const workload = (label,ids) => {
    const seen = new Set()
    const units = findings.filter(f=>ids.includes(f.signature_id)).flatMap(f=>f.units || [])
      .filter(u=>rows.some(row=>match(row,u)) && !seen.has(u.pid) && seen.add(u.pid))
    return `<div class="well grow">${label} · ${units.length}<h2>${mb(total(units))}</h2></div>`
  }
  return header(categoryName[key])+`<div class="well"><small>${isStale()?'上次采样 · ':''}${ai?'已识别 AI 宿主':'应用排行'}合计</small>
   <div><b class="big">${rows.length?size(amount):'—'}</b></div><small>占已测进程实占 ${share} · ${ai?'仅含已识别的桌面宿主':'按应用合并进程树'}</small></div>
   ${ai?`<div class="line">建议中的派生负载<small>已含在宿主实占中</small></div>
   <div class="actions">${workload('MCP',['SIG-003'])}${workload('服务与测试',['SIG-001','SIG-002','SIG-004'])}</div>`:''}
   <div class="ranked">${rows.map((r,i)=>{
     const pct = report.application_usage.measured_total_mb>0 ? r.footprint_mb/report.application_usage.measured_total_mb*100 : 0
     const linked = findings.map((f,j)=>{
       const units = (f.units||[]).filter(u=>match(r,u))
       if (!units.length) return ''
       return `<button class="line" data-item="${j}" ${isStale()?'disabled':''}><span class="truncate">${escapeText(f.title)} × ${units.length}</span>
       <span class="amount">${mb(total(units))} ${arrow}</span></button>`
     }).join('')
     return `<details ${ai&&i===0?'open':''}><summary><span class="mark">${i+1}</span><div class="grow">
      <div class="line"><b class="truncate">${escapeText(r.name)}</b><span class="amount">${size(r.footprint_mb)}</span></div>
      <div class="bar"><i style="width:${pct}%"></i></div></div>${arrow}</summary>
      <div class="breakdown"><small>主进程 PID ${escapeText(r.root_pids.join('、'))}</small>
      ${(r.processes||[]).map(c=>`<div class="line sub"><span class="truncate">${escapeText(c.name)} · PID ${c.pid}</span>${size(c.footprint_mb)}</div>`).join('')}
      ${linked}</div></details>`
   }).join('') || '<div class="quiet">暂无已识别应用</div>'}</div>
   <small>${ai?'展开查看宿主与派生负载。工作目录不代表会话归属。':'展开查看占用靠前的进程和相关建议。'}</small>`
}

function unitLabel(u) {
  return u.ports?.length ? u.ports.join('、') : u.directory || u.host || '目录未知'
}
function blocked(u) {
  return !current.decision || u.blocked!==false || !u.members?.includes(u.pid)
}
function detail() {
  if (isStale()) return header('数据已过期')+'<div class="quiet">请重新采样后再选择实例。'+refresh+'</div>'
  const f = current, units = f.units || []
  const locked = !units.length || units.some(blocked)
  return `<div class="line head"><button data-action="back">${backIcon}返回</button>单项详情<small>${units.some(u=>!blocked(u))?'待确认':'仅供查看'}</small></div>
   <div><h1>${escapeText(f.title)}</h1><small class="truncate">${escapeText(owner(f))} · ${units.length} 个实例　合计 ${mb(f.amount)}</small></div>
   <div class="sub">${escapeText(f.question_for_user)}</div>
   <h2>实例列表（${units.length}）</h2>
   <div class="ranked instances">${units.map((u,i)=>`<label class="choice">
   <input type="checkbox" value="${i}" ${blocked(u)?'disabled':''}>
   <div class="grow"><b>${escapeText(unitLabel(u))}</b>
   <small>PID ${u.pid} · ${blocked(u)?'受保护或无法核验':'已运行 '+duration(u.elapsed)}${u.members?.length>1?' · 含 '+u.members.length+' 个进程':''}</small></div>
   <b class="amount">${size(u.footprint_mb)}</b></label>`).join('')}</div>
   <div class="note" id="impact">${escapeText(f.advice || '停止可能中断关联任务。')}${locked?' 部分实例不可操作，已禁用全部停止。':''}</div>
   <div class="end"><div class="line" aria-live="polite"><b id="selected-count">已选 0 / ${units.length}</b><small id="selected-size">所选占用 0 MB</small></div>
   <div class="actions" style="margin-top:10px"><button id="stop-selected" data-action="selected" disabled>停止所选</button>
   <button id="stop-all" class="stop" data-action="all" ${locked?'disabled':''}>全部停止（${units.length}）</button></div></div>
   <dialog aria-labelledby="stop-title" aria-describedby="targets impact">
   <div class="grow"><h2 id="stop-title"></h2><div id="targets"></div></div>
   <button autofocus data-action="cancel">取消</button><button class="danger" data-action="confirm">确认停止</button></dialog>`
}

function selected() {
  return [...panel.querySelectorAll('.choice input:checked')].map(e=>current.units[e.value])
}
function syncSelection() {
  const units = selected()
  $('#selected-count').textContent = `已选 ${units.length} / ${current.units.length}`
  $('#selected-size').textContent = '所选占用 '+mb(total(units))
  $('#stop-selected').disabled = !units.length || isStale()
  $('#stop-selected').textContent = units.length ? `停止所选（${units.length}）` : '停止所选'
}

function review(all) {
  if (busy || isStale() || pending) return
  const picked = selected()
  const units = all ? current.units : picked
  if (!units.length || units.some(blocked)) return
  const anchor = $(all?'#stop-all':'#stop-selected')
  const dialog = $('dialog')
  const extra = units.length-picked.length
  pending = {token:current.decision, ids:units.map(u=>u.pid).join(','), host:owner(current)}
  $('#stop-title').textContent = `停止${all?'全部':'所选'} ${units.length} 个实例？`
  $('#targets').textContent = all
    ? (extra && picked.length ? `含未勾选的 ${extra} 个` : '仅限本条建议')+' · '+mb(total(units))
    : units.length===1 ? unitLabel(units[0])+' · PID '+units[0].pid : 'PID '+units.map(u=>u.pid).join('、')
  const row = anchor.parentElement
  function place() {
    dialog.style.width = row.getBoundingClientRect().width+'px'
    const footer = row.parentElement
    footer.style.setProperty('--review-space',(dialog.offsetHeight+8-footer.firstElementChild.offsetHeight)+'px')
    const rect = row.getBoundingClientRect(), btn = anchor.getBoundingClientRect()
    dialog.style.left = rect.left+'px'
    dialog.style.top = (rect.top-dialog.offsetHeight-11)+'px'
    dialog.style.setProperty('--tip',(btn.left+btn.width/2-rect.left)+'px')
  }
  dialog.onclick = event => {
    const r = dialog.getBoundingClientRect()
    if (event.target===dialog && (event.clientX<r.left || event.clientX>r.right || event.clientY<r.top || event.clientY>r.bottom)) dialog.close()
  }
  dialog.onclose = () => {
    pending = null
    anchor.removeAttribute('aria-expanded')
    window.removeEventListener('resize',place)
  }
  anchor.setAttribute('aria-expanded','true')
  dialog.showModal()
  place()
  window.addEventListener('resize',place)
}

function render() {
  panel.innerHTML = page==='home' ? home() : page==='records' ? records() : page==='detail' ? detail() : apps(page)
}
function inspect(index) {
  if (isStale() || !findings[index]) return
  origin = {page, scroll:$('.items,.ranked').scrollTop, open:[...panel.querySelectorAll('details')].map(d=>d.open)}
  current = findings[index]
  page = 'detail'
  render()
}
function back() {
  if (busy || $('dialog[open]')) return
  if (currentMainView==='settings') return closeSettingsView()
  const previous = page==='detail' ? origin : null
  page = previous?.page || 'home'
  render()
  if (previous) {
    panel.querySelectorAll('details').forEach((d,i)=>d.open=previous.open[i])
    $('.items,.ranked').scrollTop = previous.scroll
  }
}
function rememberUnknown(host) {
  sessionUnknown.unshift({target_host:host, timestamp:new Date().toISOString(), status:'verification_unknown',
    measurement:'host_delta_v2', processes_cleaned:null, host_delta_mb:null})
}
function expire() {
  if (busy) return
  expired = true
  $('dialog[open]')?.close()
  render()
}

async function sample(request) {
  if (busy || (!request && $('dialog[open]'))) return
  if (request && isStale()) return expire()
  const previousLevel = Number($('.usage-gauge')?.dataset.level)
  busy = true
  clearTimeout(expiryTimer)
  page = 'home'
  notice = request ? '正在核验实例、停止并复测…' : '正在采样…'
  panel.innerHTML = head()+`<div class="quiet" role="status">${notice}</div>`
  try {
    const next = request ? await window.mygo.call('GuardianService.StopReviewed',request.token,request.ids)
      : await window.mygo.call('GuardianService.Scan')
    if (!next?.application_usage || !next.system_memory || !next.lifetime_stats ||
        !Array.isArray(next.findings) || !next.libproc_sampled_count || !next.valid_until) throw Error('incomplete')
    const result = next.reclaim_result
    if (request && !result?.status) throw Error('missing result')
    memoryTrend.record(next)
    report = next
    lastSampleTime = report.sampled_at
    findings = report.findings.map(f=>({...f,amount:f.units?.length?total(f.units):null}))
      .sort((a,b)=>(b.amount??-1)-(a.amount??-1))
    expired = result?.status==='verification_unknown'
    notice = ''
    if (request) {
      if (expired && result.ledger_status!=='recorded') rememberUnknown(request.host)
      const exited = result.terminated_pids?.length || 0
      const remaining = (result.survived_pids?.length||0)+(result.skipped_pids?.length||0)
      notice = [outcomes[result.status] || '执行结果未知',
        exited ? `${exited} 个进程退出，原占用 ${size(result.terminated_original_mb)}` : '',
        remaining ? `${remaining} 个未退出或跳过` : '',
        exited ? '宿主'+change(result.host_delta_mb) : '',
        result.ledger_status==='write_failed' ? '记录保存失败' : ''].filter(Boolean).join(' · ')
    }
    expiryTimer = setTimeout(expire,Math.max(0,next.valid_until-Date.now()))
  } catch {
    expired = true
    if (request) rememberUnknown(request.host)
    notice = request ? '执行结果未知，请重新采样后核对。' : '采样失败，请重试。'
  } finally {
    busy = false
    render()
    const needle = $('.usage-gauge .needle')
    const nextLevel = Number($('.usage-gauge')?.dataset.level)
    if (needle && previousLevel >= 0 && previousLevel !== nextLevel &&
        !matchMedia('(prefers-reduced-motion: reduce)').matches) {
      needle.animate?.([previousLevel,nextLevel].map(i=>({
        transformOrigin:'38px 32px', transform:'rotate('+((i-1.5)*45)+'deg)'
      })),{duration:280,easing:'ease-out'})
    }
  }
}

window.triggerRefresh = () => sample()
window.onPanelShown = () => {
  $('dialog[open]')?.close()
  if (isStale() && !busy && currentMainView==='dashboard') sample()
}
window.openSuggestions = () => {
  if (busy || $('dialog[open]')) return
  closeSettingsView()
  page = 'home'
  if (isStale()) sample()
  else render()
}
panel.addEventListener('change',event=>{
  if (event.target.matches('.choice input')) syncSelection()
})
panel.addEventListener('click',event=>{
  const button = event.target.closest('button')
  if (!button || button.disabled || busy) return
  if (button.hasAttribute('data-item')) return inspect(Number(button.dataset.item))
  const action = button.dataset.action
  switch(action) {
    case 'refresh': return sample()
    case 'settings': return openSettingsView()
    case 'back': return back()
    case 'home': case 'top': case 'ai': case 'records': page=action; render(); break
    case 'selected': case 'all': return review(action==='all')
    case 'cancel': return $('dialog').close()
    case 'confirm': {
      if (!pending || !$('dialog[open]')) return
      const request = pending
      pending = null
      $('dialog').close()
      return sample(request)
    }
  }
})
document.addEventListener('keydown',event=>{
  if (event.key==='Escape' && !$('dialog[open]') && !event.repeat) back()
})
