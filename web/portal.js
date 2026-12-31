'use strict';
const sections=[
  ['实时阴影','SHADOWS','PCSS',['PCF','PCSS','VSM']],
  ['基于物理的渲染','PBR','GGX',['GGX','IBL']],
  ['抗锯齿','ANTI-ALIASING','TAA',['TAA']]
];
const iconPaths=[
 'M12 6Q7 3 2 5V20Q7 18 12 21Q17 18 22 20V5Q17 3 12 6V21',
 'M5 16L10 7M14 7L19 16M8 19H16M15 5a3 3 0 1 1-6 0a3 3 0 1 1 6 0M8 19a3 3 0 1 1-6 0a3 3 0 1 1 6 0M22 19a3 3 0 1 1-6 0a3 3 0 1 1 6 0',
 'M5 5H19V19H5ZM8 2V5M12 2V5M16 2V5M8 19V22M12 19V22M16 19V22M2 8H5M2 12H5M2 16H5M19 8H22M19 12H22M19 16H22',
 'M1 9L12 4L23 9L12 14ZM5 11V17Q12 22 19 17V11M23 9V17'
];
function tiles(){
  return sections.map(([title,name,key,keys],i)=>`<a href="#get/${key}">
    <div class="photo pic${i}"><span>0${i+1} / ${name}</span></div>
    <strong>${title} ↗</strong><small>${keys.join('　/　')}</small></a>`).join('');
}
function homePage(){
  const counts=Object.values(catalog.counts);
  const sum=k=>counts.reduce((n,c)=>n+c[k],0);
  const stats=[[sum('knowledge'),'知识条目','topics/'],[sum('edges'),'知识关系','trace/gif:A14-PCSS'],
    [sum('labs'),'CPU 实验','labs/'],[catalog.courses.length,'课程','topics/courses']];
  return `<div class="landing"><div class="feature">
    <div class="headline"><b>GRAPHICS MIND　 /　 01</b><h1>图形学知识库<span>.</span></h1>
    <p>查原理、比算法，用实验验证渲染效果。</p>
    <form id="hero-search"><button aria-label="搜索"><svg viewBox="0 0 24 24"><circle cx="10" cy="10" r="7"/><path d="M15 15L22 22"/></svg></button>
    <input required maxlength="180" aria-label="全站搜索" placeholder="搜索算法、课程或渲染问题"><kbd>/</kbd></form>
    <div class="popular">热门　│ ${['PCSS','GGX','TAA','IBL'].map(k=>`<a href="#get/${k}">${k}</a>`).join('')}</div></div>
    <div class="art" role="img" aria-label="玻璃折射、金属反射与石材渲染示意"></div>
    <div class="slides"><span>01 — 03</span><button data-slide="-1" aria-label="上一张">←</button><button data-slide="1" aria-label="下一张">→</button></div>
    </div><div class="stats">${stats.map(([n,t,href],i)=>`<a href="#${href}"><svg viewBox="0 0 24 24"><path d="${iconPaths[i]}"/></svg><b>${n.toLocaleString('en-US')}</b>${t}</a>`).join('')}</div>
    <div class="explore"><div class="row"><h2>探索专题</h2><a href="#topics/">全部专题 ↗</a></div>
    <div class="tiles">${tiles()}</div></div></div>`;
}
function topicPage(){
  return `<h1>知识库</h1><div class="tiles">${tiles()}</div>
  <h2 id="courses">课程与作业</h2><p>选择课程查看讲次、作业和知识关联。每讲可做资料自测，也可按专题练习。</p>
  <a class="practice" href="#learn/">进入学习中心 →</a>
  <div class="grid">${catalog.courses.map(c=>item('get','gkd:'+c.id,c.title,c.id)).join('')}</div>`;
}
function shadowDetail(d){
  const pcss=d.topic==='TOPIC-PCSS';
  return `<a href="#topics/">知识库</a>　/　实时阴影　/　${pcss?'PCSS':'PCF'}
    <h1 class="chapter">${pcss?'PCSS 渐近软阴影':'PCF 百分比渐近滤波'}<small class="tag">${esc(d.members.gif)} · ${esc(states[d.review])}</small></h1>
    <p>${esc(d.summary)}</p>
    <div class="wipe"><img src="/pcss.png" alt="PCSS 对照"><div><img src="/pcf.png" alt="PCF 对照"></div>
    <span>PCF</span><span>PCSS</span><i>‹ ›</i><input type="range" value="50" aria-label="拖动比较 PCF 和 PCSS"></div>
    <small>拖动分界线对照 · Three.js / WebGL 2 · 桌面实测，非手机性能依据</small>
    ${pcss?`<h2>半影半径估算</h2><p>相似三角形近似，使用正线性光空间深度，要求 zᵣ &gt; zᵦ &gt; 0。</p>
      <div class="equation"><span>r = R × <span class="fraction"><span>zᵣ − zᵦ</span><span>zᵦ</span></span></span>
      <button id="explain">✦ 解释公式</button></div>`:''}
    <a class="practice" href="#learn/${pcss?'PCSS':'PCF'}">练一下 · 实时阴影 →</a>
    <h2>关联实验</h2>${d.experiments.map(l=>item('lab',l.record_id,l.title,l.record_id)).join('')}
    <h2>工程约束</h2>${list(d.constraints)}${fold('实现与覆盖范围',list([d.cpu,...[...d.implementations,...d.partial_implementations].map(i=>i.alias+' · '+i.coverage)]))}
    ${fold('来源和验证等级',json(d.levels)+json(d.members))}`;
}
function beginPage(op,q){
  document.body.dataset.page=op;
  document.querySelectorAll('nav a').forEach(a=>a.classList.toggle('active',a.hash.startsWith('#'+op+'/')));
  if(op!=='chat')pageContext(op,q,{});
  else openAssistant(true);
  if(op==='topics'&&q==='courses')requestAnimationFrame(()=>$('#courses')?.scrollIntoView());
}
main.addEventListener('input',e=>{
  if(e.target.matches('.wipe input'))e.target.parentNode.style.setProperty('--split',e.target.value+'%');
});
main.addEventListener('click',e=>{
  if(!e.target.dataset.slide)return;
  const art=$('.art'), i=(Number(art.dataset.i||0)+Number(e.target.dataset.slide)+3)%3;
  art.dataset.i=i;
  art.className='art'+['',' photo pic0',' photo pic1'][i];
  art.ariaLabel=['折射与反射','实时阴影','材质粗糙度'][i];
  $('.slides span').textContent='0'+(i+1)+' — 03';
});
$('#theme').onclick=()=>document.body.classList.toggle('dark');
document.addEventListener('keydown',e=>{
  if(e.key==='/'&&!e.target.matches('input,textarea')&&document.body.dataset.page!=='chat'){
    e.preventDefault();($('#hero-search input')||$('#find input')).focus();
  }
});
