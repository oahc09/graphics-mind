'use strict';
let deck, studyKey, track, activeCard, filtered=[], studyFilter='', studyQuery='';
const learningUrl=key=>'#learn/'+encodeURIComponent(key);
const readLink=key=>`<p><a class="practice" href="${learningUrl(key)}">随读自测 →</a></p>`;
const kinds={course:'课程',lecture:'讲次',homework:'作业',gku:'知识单元',algorithm:'算法',lab:'实验',
  theory:'理论',case:'案例',shader:'着色器',paper:'论文',source:'来源',diagnosis:'诊断',decision:'决策',
  'algorithm-category':'算法分类','engineering-pattern':'工程模式','visual-effect':'视觉效果',engineering:'工程',
  'adapter-task':'适配任务','research-task':'研究任务',lineage:'演进',optimization:'优化',engine:'引擎',
  'failure-pattern':'故障模式',innovation:'创新',experience:'经验',principles:'原理','evolution-node':'演进节点',
  hardware:'硬件','performance-model':'性能模型',composition:'组合',visual:'可视化','adapter-contract':'适配约定'};
function resetTrack(){return {rounds:{},marks:{},last:'',persist:false};}
function remember(){
  try{
    if(track.persist)localStorage.setItem(studyKey,JSON.stringify(track));
    else localStorage.removeItem(studyKey);
  }catch{track.persist=false;alert('浏览器未允许本地保存，本页仍可练习。');}
}
function renderDeck(){
  const query=studyQuery.trim().toLowerCase();
  filtered=deck.filter(([key,title,kind,course])=>
    (!studyFilter||studyFilter===kind||studyFilter===course||studyFilter===track.marks[key])&&
    (key+' '+title+' '+course).toLowerCase().includes(query));
  const root=$('#deckResults');
  root.innerHTML=`<p>匹配 ${filtered.length} 条 · 共 ${deck.length} 条</p>`;
  let offset=0;
  function more(){
    root.querySelector('button')?.remove();
    root.insertAdjacentHTML('beforeend',filtered.slice(offset,offset+20).map(([key,title,kind])=>
      item('learn',key,title,(track.marks[key]==='again'?'待复习 · ':track.marks[key]?'已自测 · ':'')+(kinds[kind]||kind)+' / '+key)).join(''));
    offset+=20;
    if(offset<filtered.length){
      const btn=document.createElement('button');btn.textContent='再看 20 条';btn.onclick=more;root.append(btn);
    }
  }
  more();
}
function hub(){
  const count=Object.values(track.marks).filter(v=>v==='again').length;
  const options={'':'全部资料',again:'待复习 · '+count,known:'已自测',...kinds};
  main.innerHTML=`<section class="studyHub"><span class="cap">STUDY / 01</span><h1>学习中心</h1>
    <p>想练计算和判断，选一个专题。想跟着课程学，在下方按课程查找讲次和作业。</p>
    <div class="studyTools">${track.last?`<a class="practice" href="${learningUrl(track.last)}">继续 · ${esc(track.last)} →</a>`:''}
    <label><input type="checkbox" id="persist" ${track.persist?'checked':''}> 在此浏览器保存进度</label>
    <button id="forget">清空进度</button></div>
    <small>默认刷新后清空。保存仅限当前地址和版本，不保存作答原文，不同步命令行。</small>
    <h2>专题练习</h2><div class="drills">${Object.entries(names).map(([key,label])=>{
      const r=track.rounds[key];
      return `<a href="${learningUrl(key)}"><b>${key}</b> ${label}<small>${!r?'开始 →':!r.done?'还剩 '+r.remaining+' 题':r.summary.every(x=>x[1]==='independent')?'独立完成':'建议复习'}</small></a>`;
    }).join('')}</div>
    <h2>随读自测</h2><p>先回忆，再展开原文核对。自评只做复习标记。</p>
    <form id="deckSearch"><select aria-label="按类型或课程筛选"><optgroup label="类型与进度">
    ${Object.entries(options).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</optgroup>
    <optgroup label="按课程选讲次和作业">${catalog.courses.map(c=>`<option value="${esc(c.id)}">${esc(c.id+' '+c.title)}</option>`).join('')}</optgroup></select>
    <input aria-label="搜索学习资料" placeholder="标题、课程或编号" value="${esc(studyQuery)}"></form><div id="deckResults"></div></section>`;
  $('#persist').onchange=e=>{track.persist=e.target.checked;remember();e.target.checked=track.persist;};
  $('#forget').onclick=()=>{
    if(confirm('清除此版本的网页练习和复习标记？')){track=resetTrack();remember();studyFilter=studyQuery='';hub();}
  };
  const select=$('#deckSearch select');select.value=studyFilter;
  select.onchange=()=>{studyFilter=select.value;renderDeck();};
  $('#deckSearch input').oninput=e=>{studyQuery=e.target.value;renderDeck();};
  renderDeck();
  pageContext('learn','学习中心',{});
}
const backStudy='<a class="practice" href="#learn/">← 学习中心</a>';
const tutorButton='<button data-tutor>✦ 陪我学</button>';
function reading(d){
  const key=d.record;
  const sameCourse=d.kind==='course'?deck.filter(r=>r[3]===key.slice(4)):[];
  const group=filtered.some(r=>r[0]===key)?filtered:deck.filter(r=>r[2]===d.kind);
  const next=sameCourse[0]||group[group.findIndex(r=>r[0]===key)+1];
  const origin=key.startsWith('LAB-')?'lab':'get';
  main.innerHTML=`<section class="tutor">${backStudy}<p class="cap">${esc(kinds[d.kind]||d.kind)} / ${esc(key)}</p>
    <h1>${esc(d.title)}</h1><p>${esc(d.prompt)}</p>
    <div class="studyTools">${tutorButton}<a href="#${origin}/${encodeURIComponent(key)}">查看原文 ↗</a></div>
    ${fold('给我一点提示',esc(d.hint))}
    <details><summary>展开资料，核对我的思路</summary>
      ${Object.entries(d.notes).map(([field,v])=>`<h3>${esc(field)}</h3><p>${esc(v)}</p>`).join('')}
      ${d.linked.map(l=>item('learn',l.id,l.title,l.id)+`<p>${esc(l.principle)}</p>`).join('')}
      <div class="studyTools"><button data-mark="again">需要复习</button><button data-mark="known">已能复述</button></div>
    </details>
    <p id="rating" role="status"></p>
    ${next?item('learn',next[0],next[1],sameCourse.length?'进入课程':'下一条'):backStudy}
    ${sameCourse.slice(1).map(r=>item('learn',r[0],r[1],kinds[r[2]])).join('')}</section>`;
  function rate(){ $('#rating').textContent=({again:'已加入待复习',known:'已标记为能复述'})[track.marks[key]]||''; }
  main.querySelectorAll('[data-mark]').forEach(b=>b.onclick=()=>{track.marks[key]=b.dataset.mark;remember();rate();});
  rate();
  pageContext('learn',key,d);
}
async function studyPage(key,id){
  window.scrollTo(0,0);
  if(!track){
    studyKey='gm-study-v1-'+catalog.version+'-'+Object.values(catalog.reviews).map(r=>r.status).join('-');
    track=resetTrack();
    try{track=JSON.parse(localStorage.getItem(studyKey))||track;}catch{}
  }
  main.textContent='正在准备练习…';
  if(!key||!Object.hasOwn(names,key))deck??=await api('deck');
  if(id!==request)return;
  if(!key)return hub();
  activeCard=key;
  if(Object.hasOwn(names,key)){
    if(!track.rounds[key])return practice('start');
    drawLesson();
  }else{
    const data=await api('study',key);
    if(id!==request)return;
    if(data.version!==catalog.version)throw Error('索引已变化，请刷新');
    reading(data);
  }
  track.last=key;remember();
}
const requests=new Map();
async function practice(action,value=''){
  const topic=activeCard, lesson=track.rounds[topic];
  if(requests.has(topic))return;
  const alternate=action==='start'?(lesson&&!lesson.alternate?'1':''):lesson.alternate;
  const pendingTurn=fetch('/api/learn',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({version:catalog.version,topic,action,value,alternate,cursor:lesson?.cursor||''})});
  requests.set(topic,pendingTurn);
  const here=()=>document.body.dataset.page==='learn'&&location.hash===learningUrl(topic);
  try{
    const res=await pendingTurn,body=await res.json();
    if(!res.ok)throw Error(body.error||'无法读取题目');
    track.rounds[topic]={...body,alternate};
    if(here()){track.last=topic;drawLesson();}
    remember();
  }catch(e){
    if(here()){
      const error=$('#studyError');
      if(error)error.innerHTML=esc(e.message)+' <button data-step="start">重新开始</button>';
      else main.innerHTML=backStudy+'<p>'+esc(e.message)+'</p>';
    }
  }finally{requests.delete(topic);}
}
function drawLesson(){
  const key=activeCard,d=track.rounds[key],f=d.feedback;
  const feedback=f?'<div class="note">'+esc(f.message)+'<br><small>'+esc(f.sources.join(' · '))+'</small></div>':'';
  const actions=d.done?`<p>独立答对 ${d.summary.filter(e=>e[1]==='independent').length} 题 · 有辅助完成 ${d.summary.filter(e=>e[1]==='assisted').length} 题 · 查看或跳过 ${d.summary.filter(e=>['show','skip'].includes(e[1])).length} 题</p>
    <button data-step="start">换一组题</button>`:`
    <form id="study"><input name="answer" aria-label="你的答案" required maxlength="32" placeholder="${d.choice?'选择 A、B 或 C':'数字、分数或百分数'}"><button>提交答案</button></form>
    <div class="aids"><button data-step="hint">${d.hints.length>=2?'查看解法':'提示 '+(d.hints.length+1)+'/2'}</button>
    ${d.hints.length<2?'<button data-step="show">直接看答案</button>':''}<button data-step="skip">跳过</button></div>
    <small>依据 · ${esc(d.sources.join(' · '))}</small>`;
  main.innerHTML=`<section class="tutor">${backStudy}<p class="cap">${key} / ${names[key]} · ${d.done?'本轮完成':'还剩 '+d.remaining+' 题'}</p>
    <h1>${esc(d.title||'本轮回顾')}</h1>${feedback}
    <div class="hero"><div><p>${esc(d.prompt||d.next)}</p>${actions}
    <p id="studyError" role="alert"></p></div>${figure(key)}</div>
    <div class="studyTools">${tutorButton}<a href="#get/${key}">专题原文 ↗</a>
    ${catalog.topics[key].labs.map(l=>`<a href="#lab/${l}">${l} 对照 ↗</a>`).join('')}</div></section>`;
  pageContext('learn',key,d);
}
main.addEventListener('click',e=>{
  if(e.target.dataset.step)practice(e.target.dataset.step);
  if(e.target.hasAttribute('data-tutor')){
    if(!running){
      mode='learn';preview=null;
      if(!draft)draft='请根据当前学习内容，一次只问我一个问题，先给提示，等我尝试后再讲解。';
    }
    openAssistant();
  }
});


function guidePage(){
  const commands=lines=>`<div class="cmds">${lines.map(s=>`<div><code>${esc(s)}</code><button>复制</button></div>`).join('')}</div>`;
  const status=Object.entries(catalog.ai.providers).map(([k,v])=>providers[k]+(v?' 已检测到':' 未检测到')).join(' · ');
  return `<article class="guide"><span class="cap">GRAPHICS MIND / QUICK START</span><h1>使用指南</h1>
    <p>在终端查资料用 CLI，接入已有工具宿主看 MCP，让助手遵循知识库的教学规则用 Skills。</p>
    <div class="studyTools"><button data-go="cli">01　CLI</button><button data-go="mcp">02　MCP</button><button data-go="skills">03　Skills</button></div>
    <h2 id="cli">01　CLI · 命令行查询</h2>
    <p>在完整工作区根目录打开终端，使用 Python 3.11+。首次克隆或解压独立包且没有索引时，先执行 <code>python -B -m mind workspace init</code>。Windows 也可双击 start-web.bat。</p>
    ${commands(['python -B -m mind doctor','python -B -m mind knowledge get PCSS --json','python -B -m mind algorithm compare PCF PCSS VSM','python -B -m mind learn read --record gkd:GAMES202-RTR-02','python -B -m mind learn start --topic TAA --save','python -B -m mind learn resume'])}
    <p>练习时输入“提示”“答案”“跳过”或“暂停”。有多个未完成会话时用 <code>learn status</code> 查编号，再给 resume 加 <code>--session 编号</code>。不想记录时省略 --save。</p>
    <h2 id="mcp">02　MCP · 通过已有工具接入</h2>
    <p>此工作区未提供原生 MCP 服务。网页地址仅供浏览。以下流程需要你的客户端已连接能执行受限命令的 MCP 工具。</p>
    <ol><li>在客户端的工具列表确认可用的命令工具。若工具只支持读文件，请改用下方离线 Skill 或直接运行 CLI。</li>
    <li>在宿主中把工作目录指定为本机 graphics-mind 根目录，将下列只读命令固定为允许执行的操作。保留调用确认，先检查参数。</li></ol>
    ${commands(['python -B -m mind knowledge get GGX --json'])}
    <p>向助手提问“用已连接的工具查询 GGX，说明粗糙度对高光的影响，标出引用和适用范围”。检查工具返回的 primary.data.id 是否为 A11-GGX，并核对 review 和 version。没有工具调用记录时，先在终端运行同一条命令排查。</p>
    <h2 id="skills">03　Skills · 使用图形学助手</h2>
    <p>${esc(status)} · 技能说明${catalog.ai.skill?'可用':'缺失'}</p>
    <p>网页版按 Alt+K，选择已安装并登录的 Codex CLI 或 Claude CLI，切换到“陪我学”。服务自动读取技能说明和本地资料。先预览再确认，模型服务可能收到这些内容并计费。检测到程序不意味着已登录。</p>
    <a class="practice" href="#chat/">打开 AI 对话 →</a>
    <h3>在其他支持 SKILL.md 的宿主使用</h3>
    <p>在完整工作区构建只读包。将 dist/graphics-mind.zip 解压至新位置，进入其中的 graphics-mind 文件夹，再执行下面的校验和试查。将含 SKILL.md 的整个文件夹交给宿主加载，保留 scripts 和 core。</p>
    ${commands(['python -B -m mind skill build --require-promoted'])}
    <p>切换到解压后的目录执行</p>
    ${commands(['python -B scripts/run.py doctor','python -B scripts/run.py knowledge get PCSS --json','python -B scripts/run.py learn start --topic GGX --json'])}
    <p>离线包只读，练习依靠返回的 cursor 续接。只在本地使用，更新知识后重新构建。<a class="practice" href="#learn/">去学习中心 →</a></p></article>`;
}
main.addEventListener('click',async e=>{
  if(e.target.dataset.go)document.getElementById(e.target.dataset.go).scrollIntoView();
  if(e.target.matches('.cmds button')){
    const code=e.target.previousElementSibling;
    try{await navigator.clipboard.writeText(code.textContent);e.target.textContent='已复制';}
    catch{window.getSelection().selectAllChildren(code);e.target.textContent='请手动复制';}
  }
});
