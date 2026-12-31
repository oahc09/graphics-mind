'use strict';
const $ = s => document.querySelector(s), main = $('main');
const names = {PCF:'深度过滤', PCSS:'渐近软阴影', VSM:'方差阴影', GGX:'微表面分布', IBL:'环境光照', TAA:'时域抗锯齿'};
const domains = {shadows:'软阴影', pbr:'物理渲染', antialiasing:'抗锯齿'};
const states = {submitted:'待审核', candidate:'候选', approved:'已批准', promoted:'已晋升', rejected:'已拒绝', revoked:'已撤回'};
const esc = v => String(v ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const json = v => '<pre>'+esc(JSON.stringify(v,null,2))+'</pre>';
const list = arr => '<ul>'+arr.map(v=>'<li>'+esc(v)+'</li>').join('')+'</ul>';
const item = (op,id,title,sub='') => '<a class="item" href="#'+op+'/'+encodeURIComponent(id)+'"><b>↗</b><small>'+esc(sub)+'</small>'+esc(title)+'</a>';
const fold = (label,body) => '<details><summary>'+esc(label)+'</summary>'+body+'</details>';
let catalog, request=0;
async function api(op,q=''){
  const res=await fetch('/api/'+op+'?q='+encodeURIComponent(q));
  const d=await res.json();
  if(!res.ok) throw Error(d.error || '无法读取数据');
  return d;
}
function figure(key){
  const shadow=key==='PCSS';
  const art=shadow ? `
    <path fill="#ffaf79" opacity=".16" d="M110 47H250L322 194H38Z"/>
    <path stroke="#fb956f" stroke-dasharray="4 4" fill="none" d="M110 47L322 194M250 47L38 194M110 47L154 194M250 47L206 194"/>
    <path stroke="#ff8855" stroke-width="6" d="M110 47H250"/>
    <path fill="#142d34" d="M130 115H230L322 194H38Z"/>
    <path stroke="#e7eee3" stroke-width="7" d="M130 115H230"/>
    <path stroke="#90a9a8" stroke-width="2" d="M23 194H337"/>
    <rect fill="url(#shade)" x="38" y="184" width="284" height="10"/>
    <text x="262" y="51">光源</text><text x="242" y="119">遮挡物</text><text x="71" y="215">半影</text><text x="166" y="215">本影</text>` :
    Array.from({length:9},(_,i)=>`<ellipse cx="180" cy="120" rx="${110-i*8}" ry="55" fill="none" stroke="${i===4?'#ff9267':'#b9d1cd'}" transform="rotate(${i*20} 180 120)"/>`).join('');
  return `<div class="figure"><svg role="img" aria-label="${shadow?'光源、遮挡物与半影示意图':'主题装饰图'}" viewBox="0 0 360 244" fill="#deeae5" font-size="12">
    <defs><pattern id="grid" width="18" height="18" patternUnits="userSpaceOnUse"><path d="M18 0H0V18" stroke="#345057" fill="none"/></pattern>
    <linearGradient id="shade"><stop stop-color="#efeee0"/><stop offset=".41" stop-color="#071820"/><stop offset=".59" stop-color="#071820"/><stop offset="1" stop-color="#efeee0"/></linearGradient></defs>
    <rect width="360" height="244" fill="url(#grid)"/><text x="15" y="23" font-family="Consolas">${shadow?'FIG. 01   /   PENUMBRA':'GRAPHICS MIND   /   '+esc(key)}</text>${art}</svg></div>`;
}
function topic(d){
  const key=d.topic.slice(6), m=d.members;
  const alternatives=Object.keys(catalog.topics).filter(k=>catalog.topics[k].domain===m.domain);
  const title=d.primary.data.title?.replace(key,'').replace(/[（(]\s*[)）]/g,'').trim();
  return `<div class="hero"><div><span class="cap">知识库 / ${esc(domains[m.domain])}</span><span class="tag">${esc(states[d.review])}</span>
  <h1>${esc(key)}<span>${esc(title || names[key])}</span></h1><p>${esc(d.summary)}</p>${['PCF','PCSS'].includes(key)?'<a class="practice" href="#learn/">练一下 · 实时阴影 →</a>':''}</div>${figure(key)}</div>
  <div class="row"><h2>实验依据</h2>${alternatives.length>1?`<a href="#compare/${alternatives.join(' ')}">比较算法 →</a>`:''}</div>
  <div class="cards">${d.experiments.map(l=>`<a class="card" href="#lab/${encodeURIComponent(l.record_id)}"><b>↗</b><span class="cap">${esc(l.source)} · ${esc(l.record_id)}</span><strong>${esc(l.title)}</strong><small>历史实验 · ${esc(l.status)} · ${l.artifacts.length} 份产物</small></a>`).join('')}</div>
  <h2>工程约束</h2><p>${esc(d.complexity.time)} · 空间 ${esc(d.complexity.space)}</p>${list(d.constraints)}
  <small>${esc(d.performance)}</small>
  ${fold('实现与覆盖范围',list([d.cpu,...[...d.implementations,...d.partial_implementations].map(i=>i.alias+' · '+i.coverage)]))}
  ${fold('来源与验证等级',json(d.levels)+json(m))}`;
}
function detail(d){
  const o=d.primary.origin, id=o.source+':'+o.record_id, data=d.primary.data;
  return (d.topic?topic(d):'<span class="cap">'+esc(id)+'</span><h1>'+esc(data.title||data.name||data.label||o.record_id)+'</h1>')+
    '<h2>原始记录</h2>'+item('trace',id,'查看关联关系',id)+fold(o.relative_path,json(data)+json(o))+
    (d.members?item('get','gkd:'+d.members.gkd,'知识单元',d.members.gkd)+item('get','gif:'+d.members.gif,'算法原文',d.members.gif):'');
}
function compare(q,d){
  return '<h1>算法比较</h1><form id="compare">'+Object.keys(catalog.topics).map(k=>'<label><input type="checkbox" value="'+esc(k)+'" '+(q.split(' ').includes(k)?'checked':'')+'>'+esc(k)+'</label>').join('')+
    '<button>比较</button><small id="hint"></small></form><h2>约束与代价</h2><div class="grid">'+d.comparison.map(x=>'<section class="card">'+item('get',x.topic,x.topic.slice(6))+'<p>'+esc(x.summary)+'</p><h3>时间与空间</h3>'+esc(x.complexity.time)+' / '+esc(x.complexity.space)+list(x.constraints)+x.members.labs.map(k=>item('lab',k,k)).join('')+'</section>').join('')+'</div><p>'+esc(d.comparison[0].performance)+'</p>';
}
function render(op,q,d){
  if(op==='get') return detail(d);
  if(op==='compare') return compare(q,d);
  if(op==='search') return '<h1>搜索结果 · '+esc(q)+'</h1>'+ (d.hits.map(h=>item('get',h.source+':'+h.id,h.title,h.source+' · '+h.id)).join('')||'没有匹配项，请缩短关键词。');
  if(op==='trace') return '<h1>'+esc(q)+' · 关联关系</h1>'+(d.edges.map(e=>item('get',e.origin.source+':'+(q.endsWith(':'+e.start)?e.end:e.start),e.start+' → '+e.end,e.relation)).join('')||'未记录关联关系');
  if(op==='labs') return '<h1>实验档案 · '+Object.keys(catalog.labs).length+'</h1>'+Object.entries(catalog.labs).map(([id,title])=>item('lab',id,title,id)).join('');
  if(op==='lab') return '<span class="cap">历史实验 / '+esc(q)+'</span><h1>'+esc(d.lab.title)+'</h1>'+esc(d.results.question)+
    '<h2>结果与产物</h2>'+d.lab.artifacts.filter(a=>a.path.toLowerCase().endsWith('.png')).map(a=>`<img loading="lazy" alt="${esc(a.path)}" src="/api/image?q=${encodeURIComponent(q)}&amp;hash=${esc(a.sha256)}"><small>${esc(a.path)}</small>`).join('')+
    json(d.results.metrics)+fold('检查项',json(d.results.checks))+fold('来源与产物清单',json(d.lab));
  if(op==='diagnose') return '<h1>问题诊断</h1><form id="symptom"><input aria-label="现象" required maxlength="180" value="'+esc(q)+'"><button>诊断</button></form><p>'+esc(d.note)+'</p>'+
    d.diagnoses.map(a=>'<h2>'+esc(a.origin.record_id)+'</h2>'+a.candidates.map(c=>'<section class="card"><h3>可能原因</h3>'+list(c.causes || [c.cause])+'<h3>排查步骤</h3>'+list(c.checks)+'<h3>处理建议</h3>'+list(c.fixes)+fold('取舍与证据',json(c))+'</section>').join('')+fold('来源和缺失引用',json(a.origin)+json(a.unresolved))).join('');
  throw Error('未找到页面');
}
let lesson, busy=false;
async function practice(action,value=''){
  if(busy)return;
  busy=true;
  const id=request;
  try{
    const res=await fetch('/api/learn',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({version:catalog.version,action,value,cursor:lesson?.cursor||''})});
    const body=await res.json();
    if(!res.ok)throw Error(body.error||'无法读取题目');
    lesson=body;
    if(request===id)drawLesson();
  }catch(e){
    if(request===id)($('#studyError')||main).textContent=e.message;
  }finally{busy=false;}
}
function drawLesson(){
  const d=lesson, f=d.feedback;
  const feedback=f?'<div class="note"><b>'+esc(f.message)+'</b><br><small>'+esc(f.sources.join(' · '))+'</small></div>':'';
  const summary=d.done?'<p class="foot">独立答对 '+d.summary.filter(e=>e[1]==='independent').length+
    ' 题 · 有辅助完成 '+d.summary.filter(e=>e[1]==='assisted').length+
    ' 题 · 查看解法或跳过 '+d.summary.filter(e=>['show','skip'].includes(e[1])).length+' 题</p>':'';
  const actions=d.done?'<button data-step="start">再练一次</button> <a href="#lab/LAB-004">查看实验对照 →</a>':`
    <form id="study"><input name="answer" aria-label="你的答案" required maxlength="32"
      placeholder="${d.goal==='control'?'选择 A、B 或 C':'输入数字、分数或百分数'}"><button>提交答案</button></form>
    <div class="aids"><button data-step="hint">${d.hints.length>=2?'查看解法':'提示 '+(d.hints.length+1)+'/2'}</button>
    ${d.hints.length<2?'<button data-step="show">直接看答案</button>':''}
    <button data-step="skip">跳过</button></div>
    <small>依据 · ${esc(d.sources.join(' · '))}</small>`;
  main.innerHTML=`<section class="tutor"><div class="cap">GAMES202 / 实时阴影 · ${d.done?'本轮完成':'还剩 '+d.remaining+' 题'}</div>
    <h1>${esc(d.title||'试着把预测带回场景')}</h1>${feedback}
    <div class="hero"><div><p>${esc(d.prompt||d.next)}</p>${summary}${actions}
    <p id="studyError" role="alert"></p></div>${figure('PCSS')}</div>
    <p class="foot">本页临时练习 · 切换到实验档案后可返回，刷新页面会清空进度。</p></section>`;
  main.focus({preventScroll:true});
}
main.addEventListener('click',e=>{
  const action=e.target.dataset.step;
  if(action)practice(action);
});
async function route(){
  const id=++request;
  try{
    const [op,...parts]=(location.hash.slice(1)||'get/PCSS').split('/');
    const q=decodeURIComponent(parts.join('/'));
    if(op==='learn'){
      document.querySelectorAll('nav a,#topics a').forEach(a=>a.classList.toggle('active',a.hash==='#learn/'));
      if(lesson) drawLesson(); else await practice('start');
      return;
    }
    if(!['get','search','lab','labs','diagnose','compare','trace'].includes(op)) throw Error('未知页面');
    const section=({lab:'labs',search:'get',trace:'get'})[op]||op;
    document.querySelectorAll('nav a').forEach(a=>a.classList.toggle('active',a.hash.startsWith('#'+section+'/')));
    const d=op==='labs'?{}:await api(op,q);
    if(id!==request)return;
    document.querySelectorAll('#topics a').forEach(a=>a.classList.toggle('active',a.hash==='#get/'+d.topic?.slice(6)));
    main.innerHTML=(d.missing_sources?.length?'<div class="notice">来源缺失，当前显示索引快照</div>':'')+render(op,q,d);
    main.focus({preventScroll:true});window.scrollTo(0,0);
  }catch(e){if(id===request)main.textContent=e.message;}
}
document.addEventListener('submit',e=>{
  e.preventDefault();
  const f=e.target;
  if(f.id==='study'){practice('answer',f.elements.answer.value);return;}
  if(f.id==='compare'){
    const keys=[...f.querySelectorAll(':checked')].map(x=>x.value);
    if(keys.length<2){$('#hint').textContent='请选择至少两项';return;}
    location.hash='compare/'+keys.join(' ');
  }else{
    const q=f.querySelector('input').value.trim();
    if(q) location.hash=(f.id==='find'?'search/':'diagnose/')+encodeURIComponent(q);
  }
});
api('catalog').then(d=>{
  catalog=d;
  $('#version').textContent='本地索引 · '+d.version.slice(0,8);
  $('#topics').innerHTML=Object.entries(domains).map(([key,label])=>'<h3>'+label+'</h3>'+Object.entries(d.topics).filter(([,t])=>key===t.domain).map(([k])=>'<a href="#get/'+encodeURIComponent(k)+'"><b>'+esc(k)+'</b><small>'+esc(names[k])+'</small></a>').join('')).join('');
  $('#health').innerHTML=Object.values(d.counts).reduce((n,c)=>n+c.knowledge,0)+' 条知识 · '+Object.keys(d.labs).length+' 项实验'+fold('缺失引用 · '+d.unresolved.length,list(d.unresolved.map(r=>r.rule+' → '+r.missing)));
  window.addEventListener('hashchange',route);route();
}).catch(e=>main.textContent=e.message);
