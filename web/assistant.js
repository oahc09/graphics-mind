'use strict';
const panel=$('#assistant'), pick=$('#selection');
const modes={ask:'知识问答',learn:'陪我学',debug:'问题诊断',select:'技术选型'};
const providers={codex:'Codex CLI',claude:'Claude CLI'};
let page=null, selected='', preview=null, draft='', running=null, lastPage='#home/', withHistory=true;
let mode='ask', provider='', records=[];
const storage='gm-chat-v1';
try{records=JSON.parse(sessionStorage.getItem(storage)||'[]');}catch{}
function newThread(){return {id:crypto.randomUUID(),turns:[]};}
let thread=records[0]||newThread();
function save(){
  records=[thread,...records.filter(x=>x.id!==thread.id)].slice(0,20);
  try{sessionStorage.setItem(storage,JSON.stringify(records));}catch{}
}
function pageContext(op,q,d){
  if(op==='chat')return;
  pending++;
  const text=op==='get'?(d.summary||d.primary?.data?.principle||d.primary?.data?.title):
    op==='compare'?d.comparison?.map(x=>x.summary):op==='lab'?{metrics:d.results?.metrics,images:d.lab?.artifacts?.map(a=>a.path)}:
    op==='diagnose'?d.diagnoses?.map(x=>x.candidates?.slice(0,1)):op==='learn'?[d.title,d.prompt,d.goal,d.hints,d.remaining,d.notes]:
    op==='search'?d.hits?.slice(0,5):op==='trace'?d.edges?.slice(0,4):'';
  page=['home','topics','labs','guide'].includes(op)||d.withheld?null:{
    title:({learn:'陪练',diagnose:'诊断',compare:'比较',lab:'实验',get:'知识',trace:'关系',search:'搜索'})[op]+' · '+q,
    excerpt:(typeof text==='string'?text:JSON.stringify(text||'')).slice(0,2300)
  };
  lastPage=location.hash||'#home/';
  selected='';preview=null;pick.hidden=true;
  if(panel.classList.contains('full'))closeAssistant();
  if(!panel.hidden)drawChat();
}
function closeAssistant(){
  panel.hidden=true;panel.className='';document.body.classList.remove('docked');
  $('#ask').setAttribute('aria-expanded','false');
}
function openAssistant(full=false){
  if(!catalog)return;
  if(!provider)provider=Object.keys(providers).find(k=>catalog.ai.providers[k])||'codex';
  panel.hidden=false;panel.className=full?'full':'drawer';
  document.body.classList.toggle('docked',!full);
  $('#ask').setAttribute('aria-expanded','true');
  drawChat();
  $('#question')?.focus();
}
function toggle(){
  if(location.hash==='#chat/')location.hash=lastPage;
  else if(panel.hidden)openAssistant();else closeAssistant();
}
$('#ask').onclick=toggle;
document.addEventListener('keydown',e=>{
  if(e.altKey&&e.key.toLowerCase()==='k'){e.preventDefault();toggle();}
  if(e.key==='Escape'&&!panel.hidden)toggle();
});
document.addEventListener('selectionchange',()=>{
  const range=window.getSelection();
  if(!range.rangeCount||!main.contains(range.anchorNode)||!range.toString().trim())return;
  const rect=range.getRangeAt(0).getBoundingClientRect();
  pick.dataset.selection=range.toString().trim().slice(0,2800);
  pick.hidden=false;
  pick.style.left=Math.max(4,Math.min(innerWidth-110,rect.right))+'px';
  pick.style.top=Math.max(4,rect.top-48)+'px';
});
document.addEventListener('mousedown',e=>{if(e.target!==pick)pick.hidden=true;});
function explain(text){
  if(running)return;
  selected=text;draft='请解释选中内容，说明成立条件并举例。';preview=null;pick.hidden=true;openAssistant();
}
pick.onclick=()=>explain(pick.dataset.selection);
main.addEventListener('click',e=>{if(e.target.id==='explain')explain('r = R × (zᵣ − zᵦ) / zᵦ，为什么要除以平均遮挡深度？');});

function math(source){
  return '<span class="math">'+source.replace(/\\(?:cdot|times)\b/g,' × ')
    .replace(/\\frac\{([^{}]+)\}\{([^{}]+)\}/g,'<span class="fraction"><span>$1</span><span>$2</span></span>')
    .replace(/([_^])(?:\{([^{}]+)\}|([a-zA-Z0-9]))/g,(_,op,a,b)=>op==='_'?'<sub>'+(a||b)+'</sub>':'<sup>'+(a||b)+'</sup>')
    .replace(/\\(?:left|right)\b/g,'')+'</span>';
}
function rich(text,refs){
  return text.split(/```/).map((part,i)=>{
    if(i%2)return '<pre><code>'+esc(part).replace(/\b(float|vec[234]|uniform|return|void|if|for|const|int|let|def|import)\b/g,'<b>$1</b>')+'</code></pre>';
    return esc(part).replace(/\\\((.+?)\\\)|\\\[([\s\S]+?)\\\]|\$\$([\s\S]+?)\$\$|\$([^$\n]+)\$/g,
      (_,a,b,c,d)=>math(a||b||c||d)).replace(/\*\*([^*\n]+)\*\*/g,'<strong>$1</strong>').replace(/`([^`\n]+)`/g,'<code>$1</code>')
      .replace(/^#{1,4} (.+)$/gm,'<strong>$1</strong>').replace(/\[([A-Z0-9-]+)\]/g,(all,id)=>{
        const ref=refs.find(r=>r.id===id);
        return ref?'<a class="practice" href="#'+esc(ref.href)+'">'+all+'</a>':all;
      }).replace(/\n/g,'<br>');
  }).join('');
}
function citations(refs){
  return refs.map((r,i)=>`<a class="citation" href="#${esc(r.href)}"><small>0${i+1}　${esc(r.id)} ↗</small>
    ${esc(r.title)}<small>${esc(states[r.status]||({reference:'参考',historical:'历史记录'})[r.status]||r.status)}</small></a>`).join('');
}
function shadowSketch(){
  return '<div class="rays"><svg viewBox="0 0 360 160" role="img" aria-label="半影随遮挡距离增加的示意图">'+
    '<path fill="#eb772529" d="M133 22H227L244 134H116Z"/><path fill="#465d69" d="M125 76H235L244 134H116Z"/>'+
    '<path stroke="#ed7032" stroke-dasharray="4 3" fill="none" d="M133 22L116 134M227 22L244 134M133 22L345 134M227 22L15 134"/>'+
    '<path stroke="#ff7138" stroke-width="6" d="M133 22H227"/><path stroke="currentColor" stroke-width="5" d="M125 76H235"/>'+
    '<path stroke="currentColor" d="M12 134H348"/><g fill="currentColor" font-size="12"><text x="242" y="25">光源</text>'+
    '<text x="254" y="68">遮挡物</text><text x="166" y="150">本影</text><text x="57" y="150">半影</text></g></svg></div>';
}
function message(t){
  if(t.role==='user')return '<p class="mine">'+esc(t.text)+'</p>';
  return `<div class="reply"><b>✦　Graphics Mind</b>　<small>${esc(providers[t.provider])}</small>
    <div class="answer">${rich(t.text,t.refs)||'正在等待本机 CLI 回答…'}</div>
    ${t.text&&!t.error&&t.refs.some(r=>r.id==='A14-PCSS')?shadowSketch():''}
    ${t.error?'<p class="notice">'+esc(t.error)+'</p>':''}
    ${t.refs.length?'<details><summary>检索依据 · '+t.refs.length+'</summary>'+citations(t.refs)+'</details>':''}</div>`;
}
function drawChat(){
  const full=panel.classList.contains('full'), ai=catalog.ai, turns=thread.turns;
  const refs=preview?.references||turns.at(-1)?.refs||[];
  const opts=(obj,key)=>Object.entries(obj).map(([k,v])=>`<option value="${k}" ${key===k?'selected':''}>${v}${obj===providers&&!ai.providers[k]?' · 未找到':''}</option>`).join('');
  const right=`<h3>本轮检索依据 · ${refs.length}</h3>${citations(refs)||'<small>预览问题后显示匹配的知识与实验。</small>'}
    ${refs.some(r=>r.id.includes('PCSS'))?'<div class="photo pic0"></div>':''}
    <h3>学习进度</h3><a href="#learn/">学习中心 ↗</a>
    ${track?.last?`<p><a href="${learningUrl(track.last)}">返回 ${esc(track.last)} →</a></p>`:''}`;
  panel.innerHTML=`<div class="threads"><button data-do="new">＋ 新建对话</button><h3>最近对话</h3>
    ${records.map(r=>`<button class="${r.id===thread.id?'chosen':''}" data-thread="${esc(r.id)}">${esc(r.turns[0]?.text.slice(0,22))}</button>`).join('')}
    <button data-do="delete">删除本对话</button><small>仅保留在当前标签页</small></div>
    <div class="conversation">
    <div class="chatbar"><b>✦ AI 助手</b><select id="mode" aria-label="对话模式">${opts(modes,mode)}</select>
    <button data-do="new" aria-label="新建对话">＋</button>
    ${full?'':'<button data-do="expand" aria-label="展开对话">⤢</button>'}
    <button data-do="close" aria-label="关闭对话">×</button></div>
    <div class="chips">${page?`<button data-do="page">当前页 · ${esc(page.title)} ×</button>`:''}
    ${selected?'<button data-do="remove">已选 '+selected.length+' 字 ×</button>':''}
    ${turns.length?`<button data-do="history">${withHistory?'携带最近对话 ×':'＋ 上下文'}</button>`:''}</div>
    <div class="messages" role="log">${turns.map(message).join('')||(preview?'':`<div class="empty"><span>✦</span><h2>想了解什么？</h2>
    <p>根据 Graphics Mind 本地知识库回答，可随时打开原文核对。</p></div>`)}
    ${!running&&!preview?`<div class="quick">${(turns.length?['举个例子','换一种方式解释']:['为什么半影会变宽？','比较 GGX 和 IBL','TAA 拖影如何排查？']).map(q=>`<button data-q="${q}">${q}</button>`).join('')}<a href="#learn/">陪我练习 ↗</a></div>`:''}
    ${preview?`<div class="checksend"><b>发送给 ${providers[provider]}</b><p>技能说明、当前问题、${preview.references.length} 条检索资料${page?'、当前页摘要':''}${selected?'、选中文本':''}${withHistory&&turns.length?'、最近对话':''}。CLI 可能联网并消耗额度。</p>
    <details><summary>查看实际发送全文</summary><pre>${esc(preview.prompt)}</pre></details>
    <button data-do="back">返回修改</button> <button id="send" data-do="send">确认发送 ↑</button></div>`:''}
    </div><div id="chatError" role="alert"></div>
    <form id="composer"><textarea id="question" aria-label="提问" maxlength="3000" placeholder="输入问题，Enter 预览，Shift + Enter 换行" ${preview||running?'disabled':''}>${esc(draft)}</textarea>
    <div><select aria-label="本地 CLI" id="provider">${opts(providers,provider)}</select>
    ${running?'<button type="button" data-do="stop">停止生成</button>':preview?'':'<button id="send">预览 ↑</button>'}</div></form>
    <small class="mount">${ai.skill?'● graphics-mind 技能已加载':'缺少技能文件'} · ${ai.providers[provider]?'检测到 CLI':'未找到 CLI'}</small>
    </div><div class="sources">${right}</div>`;
  const log=$('.messages');log.scrollTop=log.scrollHeight;
  if(preview)requestAnimationFrame(()=>{log.scrollTop=log.scrollHeight;});
  $('#question').oninput=e=>draft=e.target.value;
  $('#question').onkeydown=e=>{if(!e.isComposing&&e.key==='Enter'&&!e.shiftKey){e.preventDefault();$('#composer').requestSubmit();}};
  $('#composer').onsubmit=e=>{e.preventDefault();showPreview();};
  $('#provider').onchange=e=>{provider=e.target.value;preview=null;drawChat();};
  $('#mode').onchange=e=>{mode=e.target.value;preview=null;drawChat();};
  if(running)panel.querySelector('[data-do="stop"]').disabled=!connected;
  if(running)panel.querySelectorAll('select,button:not([data-do="stop"],[data-do="close"],[data-do="expand"])').forEach(el=>el.disabled=true);
}
async function post(name,body){
  const r=await fetch('/api/'+name,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if(!r.ok)throw Error((await r.json()).error||'请求失败');
  return r;
}
let pending=0, connected=false;
async function showPreview(){
  if(!draft.trim()||running||preview)return;
  const id=++pending;
  const body={id:crypto.randomUUID(),version:catalog.version,provider,mode,question:draft.trim(),
    page:page?.title||'',excerpt:page?.excerpt||'',selection:selected,
    history:withHistory?thread.turns.filter(t=>!t.error).slice(-6).map(t=>({role:t.role,text:t.text.slice(0,1500)})):[]};
  try{
    const data=await (await post('preview',body)).json();
    if(id!==pending||draft.trim()!==body.question||body.provider!==provider||body.mode!==mode||body.page!==(page?.title||''))return;
    preview={...data,body};drawChat();
  }catch(e){$('#chatError').textContent=e.message;}
}
async function send(){
  if(!preview||running)return;
  const {body,fingerprint,references}=preview;
  const answer={role:'assistant',provider:body.provider,text:'',refs:references.map(({text,...r})=>r)};
  connected=false;
  running=body.id;
  thread.turns.push({role:'user',text:body.question},answer);
  preview=null;draft='';selected='';drawChat();
  try{
    const res=await post('chat',{...body,fingerprint});
    connected=true;
    const stop=panel.querySelector('[data-do="stop"]');
    if(stop)stop.disabled=false;
    const reader=res.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer='',complete=false;
    while(true){
      const {done,value}=await reader.read();
      if(done)break;
      const lines=(buffer+value).split('\n');buffer=lines.pop();
      for(const line of lines){
        const event=JSON.parse(line);
        if(event.error)throw Error(event.error);
        if(event.done)complete=true;
        if(event.text)answer.text+=event.text;
      }
      const log=$('.messages'), area=log.querySelector('.reply:last-child .answer');
      if(area)area.innerHTML=rich(answer.text,answer.refs);
      log.scrollTop=log.scrollHeight;
    }
    if(!complete)throw Error('连接已中断');
  }catch(e){answer.error=e.message;if(!answer.text)answer.text='未获取完整回答。';}
  finally{running=null;save();drawChat();}
}
panel.addEventListener('click',e=>{
  const el=e.target.closest('button,a');if(!el)return;
  const op=el.dataset.do;
  if(el.matches('a')){if(panel.classList.contains('full')||innerWidth<=940)closeAssistant();return;}
  if(op==='stop')post('stop',{id:running}).catch(()=>$('#chatError').textContent='停止失败，请重试');
  if(op==='close')return toggle();
  if(op==='expand'){location.hash='chat/';return;}
  if(op==='send')return send();
  if(running)return;
  if(el.dataset.q){draft=el.dataset.q;$('#question').value=draft;$('#question').focus();return;}
  if(op==='page')page=null;
  if(op==='remove')selected='';
  if(op==='history')withHistory=!withHistory;
  if(op==='new'||op==='delete'||el.dataset.thread){
    if(op==='delete'){records=records.filter(r=>r.id!==thread.id);sessionStorage.setItem(storage,JSON.stringify(records));}
    thread=records.find(r=>r.id===el.dataset.thread)||newThread();draft='';selected='';withHistory=true;
  }
  if(op||el.dataset.thread){pending++;preview=null;drawChat();}
});
