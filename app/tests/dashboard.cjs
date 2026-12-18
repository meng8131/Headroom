// Run with Node and Playwright. This fixture never calls the native bridge.
const {chromium} = require('playwright')
const assert = require('node:assert/strict')
const path = require('node:path')
const {pathToFileURL} = require('node:url')

async function run() {
  const browser = await chromium.launch()
  try {
    const page = await browser.newPage({viewport:{width:416,height:596},deviceScaleFactor:2})
    page.setDefaultTimeout(3000)
    const errors = []
    page.on('pageerror',err=>errors.push(err.message))
    await page.addInitScript(()=>{
      const unit = (pid,port,footprint_mb) => ({pid,host_pid:42,members:[pid],blocked:false,
        host:'Codex',ports:port?['localhost:'+port]:[],elapsed:'24:00',directory:'Project Alpha',footprint_mb})
      const base = {decision:'a'.repeat(64),signature_id:'SIG-001',title:'同目录多端口服务',
        question_for_user:'哪些端口仍用于开发或调试？',advice:'停止服务会断开对应端口，依赖它的页面和调试任务可能中断。',
        units:[unit(6321,8088,620),unit(6322,8089,410)]}
      const top = ['Codex','Cursor','Safari','Terminal','Xcode','Mail','Notes','Calendar','Preview','Music']
        .map((name,i)=>({name,root_pids:[42+i],footprint_mb:[8600,5310,4600,3100,2220,1230,1100,980,760,320][i]}))
      window.fixture = {sampled_at:'10:24:08',libproc_sampled_count:500,system_memory:{total_ram_gb:64,pressure:'normal',breakdown:{used_gb:45,wired_compressed_gb:8,cache_gb:12.5}},
        application_usage:{measured_total_mb:33178,missing_count:13,top,ai:top.slice(0,2)},
        lifetime_stats:{recent_events:[]},findings:[base,
          {...base,title:'同名 MCP 多实例',signature_id:'SIG-003',decision:'b'.repeat(64),
           units:Array.from({length:7},(_,i)=>unit(7200+i,null,60))},
          {...base,decision:'c'.repeat(64),signature_id:'SIG-004',title:'疑似自动化测试残留',
           units:[{...unit(8301,null,320),blocked:true,directory:'<img src=x onerror=alert(1)>'}]}]}
      window.calls = []
      window.mygo = {call:async(name,...args)=>{
        if (name==='GuardianService.GetSettings') return JSON.parse(localStorage.getItem('mockPrefs')) || {appearance:'light'}
        if (name==='GuardianService.UpdateSettings') {
          const [appearance,accent_color,theme] = args
          const prefs={appearance,accent_color,theme,effective_dark:appearance==='dark'}
          localStorage.setItem('mockPrefs',JSON.stringify(prefs))
          return prefs
        }
        if (name==='GuardianService.StopReviewed') {
          calls.push(args)
          return {...fixture,valid_until:Date.now()+90000,reclaim_result:{status:window.outcome||'partial',
            terminated_pids:[6321],survived_pids:[6322],host_delta_mb:-20}}
        }
        if (name==='GuardianService.Scan' && !window.fail) return {...fixture,valid_until:Date.now()+90000}
        throw Error('Unexpected bridge request')
      }}
    })
    await page.goto(pathToFileURL(path.resolve(__dirname,'../web/index.html')).href)
    const q = selector => page.locator(selector)
    const click = name => q('[data-action="'+name+'"]').click()
    const row = i => q('.rec').nth(i).click()
    const calls = () => page.evaluate(()=>window.calls)
    const capture = async name => {
      if (process.env.HEADROOM_SCREENSHOTS) await page.screenshot({path:'work/app-'+name+'.png'})
    }
    await q('.rec').first().waitFor()
    assert.equal(await q('.rec img').count(),0)
    assert.match(await q('.trend').innerText(),/等待更多采样/)
    await page.evaluate(()=>{fixture.findings[2].units[0].directory='Project Beta';return triggerRefresh()})
    assert.equal(await q('html').getAttribute('data-theme'),'instrument')
    const content = await q('.items').innerText()
    const themes=['instrument','glass','flat','analog','soft','editorial']
    for(const appearance of ['light','dark']) {
      for(const theme of themes) {
        await click('settings')
        await q('#app-mode-'+appearance).click()
        await q('#themes [data-theme="'+theme+'"]').click()
        await page.evaluate(()=>saving)
        assert.equal(await q('#themes [aria-pressed=true]').getAttribute('data-theme'),theme)
        await q('#settings-view .back-btn').click()
        assert.equal(await q('html').getAttribute('data-theme'),theme)
        assert.equal(await q('html').getAttribute('data-effective-theme'),appearance)
        assert.equal(await q('.items').innerText(),content)
        assert(await q('.items').evaluate(el=>el.scrollHeight<=el.clientHeight),theme+' clips suggestions')
        assert(await q('.overview').evaluate(el=>el.scrollWidth<=el.clientWidth),theme+' overflows')
        await click('records')
        await click('home')
        await row(0)
        assert.equal(await q('.choice').count(),2)
        await click('back')
      }
    }
    await page.reload()
    await q('.rec').first().waitFor()
    assert.equal(await q('html').getAttribute('data-theme'),'editorial')
    await click('settings')
    await q('#reset-theme-btn').click()
    await page.evaluate(()=>saving)
    assert.equal(await q('html').getAttribute('data-theme'),'instrument')
    await q('#settings-view .back-btn').click()
    await page.evaluate(()=>{fixture.findings[2].units[0].directory='Project Beta';return triggerRefresh()})
    assert.match(await q('.trend').innerText(),/峰值 32.4 GB/)
    assert(!await page.evaluate(()=>memoryTrend.chart(Date.now()+601000).includes('polyline')))
    assert.deepEqual(await calls(),[])
    await capture('home')
    const gauge = q('.usage-gauge')
    assert.equal((await gauge.locator('.gauge-caption').textContent()).trim(),'50.6% · 正常')
    assert.equal(await gauge.locator('.bands > path').count(),4)
    assert.equal(await q('.reading small').innerText(),'/ 64 GB')
    assert.doesNotMatch(await q('.overview').innerText(),/已用/)
    assert.deepEqual(await q('.group button').evaluateAll(buttons=>buttons.map(b=>{
      const icon=b.querySelector('svg').getBoundingClientRect()
      return [b.offsetWidth,b.offsetHeight,icon.width,icon.height]
    })),[[28,28,16,16],[28,28,16,16]])
    assert.equal(await q('.rec .finding-icon').count(),3)
    assert.equal(await q('.rec .chevron').count(),3)
    assert.deepEqual(await q('.memory-legend b').allTextContents(),['32.4 GB','4.6 GB','8.0 GB','12.5 GB'])
    assert.equal(await q('.track i').count(),4)
    assert(await q('.items').evaluate(el=>el.scrollHeight<=el.clientHeight))
    await page.evaluate(()=>window.onNativeThemeUpdated({appearance:'dark'}))
    await capture('home-dark')
    await page.evaluate(()=>window.onNativeThemeUpdated({appearance:'light'}))
    assert.equal(await q('.rec').count(),3)
    assert.equal(await q('.rec img').count(),0)
    await click('settings')
    await capture('settings')
    assert(await q('#settings-view button').evaluateAll(buttons=>buttons.every(b=>
      getComputedStyle(b).fontFamily===getComputedStyle(document.body).fontFamily)))
    await q('.swatch-plus').click()
    assert(await q('.custom-color-tray').isVisible())
    await q('.swatch-plus').click()
    await q('#settings-view .back-btn').click()
    await click('top')
    assert.equal(await q('details').count(),10)
    await q('summary').first().click()
    await q('.breakdown button').first().click()
    await click('back')
    assert(await q('details').first().evaluate(el=>el.open))
    await click('home')
    await click('ai')
    await capture('ai')
    await q('.breakdown button').first().click()
    await click('back')
    await click('home')
    await row(2)
    assert(await q('#stop-all').isDisabled())
    await click('back')
    await row(1)
    for (const box of await q('.choice input').all()) await box.check()
    await click('selected')
    assert(await q('dialog').evaluate(d=>d.getBoundingClientRect().top>=document.querySelector('#impact').getBoundingClientRect().bottom))
    await click('cancel')
    assert.equal(await q(':checked').count(),7)
    await click('back')
    for (const theme of ['light','dark']) {
      await page.evaluate(appearance=>window.onNativeThemeUpdated({appearance}),theme)
      await row(0)
      assert(await q('#stop-selected').isDisabled())
      await q('.choice input').first().check()
      await click('selected')
      assert(await q('dialog button').first().evaluate(b=>b===document.activeElement))
      await capture(theme+'-selected')
      await page.keyboard.press('Escape')
      assert.equal(await q(':checked').count(),1)
      await click('all')
      await capture(theme+'-all')
      assert.match(await q('#targets').innerText(),/未勾选的 1 个/)
      await page.mouse.click(35,45)
      assert.equal(await q('dialog[open]').count(),0)
      assert.deepEqual(await calls(),[])
      await click('back')
    }
    await row(0)
    await q('.choice input').first().check()
    await click('selected')
    await click('confirm')
    assert.deepEqual(await calls(),[['a'.repeat(64),'6321']])
    assert.match(await q('.notice').innerText(),/上升 20 MB/)
    await row(0)
    await click('all')
    await page.evaluate(()=>window.outcome='verification_unknown')
    await click('confirm')
    assert.equal((await calls())[1][1],'6321,6322')
    assert(await q('.rec').first().isDisabled())
    await click('records')
    assert.match(await q('summary').innerText(),/结果未知/)
    await click('home')
    await page.evaluate(()=>{window.fail=true;return triggerRefresh()})
    assert(await q('.rec').first().isDisabled())
    assert.equal((await gauge.locator('.gauge-caption').textContent()).trim(),'上次采样')
    assert.equal(await gauge.locator('.needle').count(),0)
    await page.evaluate(()=>{window.fail=false;fixture.findings=[];fixture.application_usage.measured_total_mb=0;return triggerRefresh()})
    assert.match(await q('.items').innerText(),/暂无建议/)
    assert.doesNotMatch(await q('.shortcuts').innerText(),/NaN|Infinity|%/)
    const memory = async data=>page.evaluate(data=>{
      fixture.system_memory.breakdown=data
      return triggerRefresh()
    },data)
    await memory({used_gb:0,wired_compressed_gb:0,cache_gb:0})
    assert.deepEqual(await q('.memory-legend b').allTextContents(),Array(4).fill('0.0 GB'))
    await memory({wired_compressed_gb:8})
    assert.equal(await q('.track').count(),0)
    assert.deepEqual(await q('.memory-legend b').allTextContents(),['0.0 GB','未知','8.0 GB','未知'])
    for(const used_gb of [4,60]){
      await memory({used_gb,wired_compressed_gb:8,cache_gb:12})
      assert.equal(await q('.track').count(),0)
      assert.match(await q('.unavailable').innerText(),/不一致/)
    }
    await page.emulateMedia({reducedMotion:'no-preference'})
    for(const [gb,expected,index] of [
      [0,'0.0% · 轻松',0],[29.99,'30.0% · 轻松',0],[30,'30.0% · 轻松',0],
      [30.01,'>30% · 正常',1],[59.99,'<60% · 正常',1],[60,'60.0% · 偏高',2],
      [60.01,'60.0% · 偏高',2],[89.99,'<90% · 偏高',2],[90,'90.0% · 极限',3],
      [90.01,'90.0% · 极限',3],[100,'100.0% · 极限',3],
      [101,'占用未知',-1],[null,'占用未知',-1],[-1,'占用未知',-1]
    ]) {
      await page.evaluate(gb=>{
        fixture.system_memory={total_ram_gb:100,pressure:gb<60?'critical':'normal'}
        fixture.application_usage.measured_total_mb=gb===null?null:gb*1024
        return triggerRefresh()
      },gb)
      assert.equal((await gauge.locator('.gauge-caption').textContent()).trim(),expected)
      assert.equal(await gauge.locator('.needle').count(),index<0?0:1)
      if(gb===30.01){
        assert.equal(await gauge.locator('.needle').evaluate(el=>el.getAnimations().length),1)
        await page.emulateMedia({reducedMotion:'reduce'})
      }
      if(gb===60) assert.equal(await gauge.locator('.needle').evaluate(el=>el.getAnimations().length),0)
      if(index>=0) assert.equal(await gauge.locator('.needle').getAttribute('transform'),'rotate('+((index-1.5)*45)+' 38 32)')
    }
    for(const ram of [0,null]){
      await page.evaluate(ram=>{
        fixture.system_memory.total_ram_gb=ram
        fixture.application_usage.measured_total_mb=1024
        return triggerRefresh()
      },ram)
      assert.equal((await gauge.locator('.gauge-caption').textContent()).trim(),'占用未知')
      assert.equal(await gauge.locator('.needle').count(),0)
    }
    assert.deepEqual(errors,[])
    console.log('Dashboard flow passed')
  } finally {await browser.close()}
}
run().catch(err=>{console.error(err);process.exitCode=1})
