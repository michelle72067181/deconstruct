'use strict';
const $=id=>document.getElementById(id);
function el(tag,text,cls){const value=document.createElement(tag);if(text!==undefined)value.textContent=text;if(cls)value.className=cls;return value;}
function btn(text,action,cls){const value=el('button',text,cls);value.type='button';value.addEventListener('click',action);return value;}
function link(text,href,cls){const value=el('a',text,cls);value.href=href;return value;}
const names={video:'视频',book:'网文',agent:'Agent'};
const statuses={completed:'可阅读',generating:'生成中',fetching:'读取材料',queued:'已加入队列',failed:'未完成',interrupted:'已中断',paused:'已暂停'};
let reports=[],active=null,currentKind='video',filter='all',routeVersion=0,poll=0,terms=new Map(),selectedWord='';
function notice(text=''){$('notice').textContent=text;$('notice').hidden=!text;}
async function api(path,data){const response=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});const value=await response.json();if(!response.ok)throw Error(value.error||'处理未完成');return value;}
function routeKey(kind,id){return kind+'/'+id;}
function reportPath(doc){return '/api/reports/'+routeKey(doc.kind,doc.id);}
function compactTitle(title){return title.replace(/\s* · 教材版$/,'').match(/\s(p\d+\s+.+)$/i)?.[1]||title;}
function isWorking(item){return ['generating','fetching','queued'].includes(item.status);}
function renderList(root,items,canMove=false){
  root.replaceChildren();
  if(!items.length){root.append(el('p','还没有报告。选择材料后，生成的报告会保存在这里。','empty'));return;}
  for(const item of items){
    const row=link('','#report/'+routeKey(item.kind,item.id),'report-row');
    const badge=el('span',names[item.kind],'kind-badge '+item.kind),text=el('div',undefined,'report-text');
    text.append(el('h3',compactTitle(item.title)),el('p',new Date(item.created_at).toLocaleDateString('zh-CN')+' · '+(item.message||'')));
    row.append(badge,text,el('span',statuses[item.status]||item.status,'status '+(isWorking(item)?'working':'')));
    if(canMove && item.status==='completed' && collections.some(node=>node.kind===item.kind)){
      const group=el('div',undefined,'organized-report');
      group.append(row,btn('移动',()=>openPlacement(item)));
      root.append(group);
    }else root.append(row);
  }
}
async function loadReports(){reports=await api('/api/reports');$('report-count').textContent=reports.length;}
async function pollLibrary(version){try{await loadReports();if(version!==routeVersion)return;renderLists();if(reports.some(isWorking))poll=setTimeout(()=>pollLibrary(version),3500);}catch(error){if(version===routeVersion)notice(error.message);}}
function renderLists(){
  renderList($('recent-reports'),reports.slice(0,6));
  if(!$('new-page').hidden)renderCollections();
  renderList($('library-reports'),reports.filter(r=>filter==='all'||r.kind===filter));
}
let collections=[], selectedSection='', selectedFolder='', collectionTarget=null, placementTarget=null;
function option(name,value){
  const item=el('option',name);
  item.value=value;
  return item;
}
function collectionPath(kind,section='',folder=''){
  return '#new/'+kind+(section?'/sections/'+section:'')+(folder?'/'+folder:'');
}
function collectionCard(name,count,href,folders=0){
  const card=link('',href,'collection-card');
  card.append(el('strong',name),el('span',count+' 份报告'+(folders?' · '+folders+' 个文件夹':'')));
  return card;
}
function renderCollections(){
  const sections=collections.filter(node=>node.kind===currentKind && !node.parent);
  const items=reports.filter(report=>report.kind===currentKind);
  const outside=items.filter(report=>!report.collection);
  const section=sections.find(node=>node.id===selectedSection);
  const folders=section?collections.filter(node=>node.parent===section.id && node.kind===currentKind):[];
  const folder=folders.find(node=>node.id===selectedFolder);
  const inbox=selectedSection==='inbox';
  const inDetail=Boolean(section||inbox);
  $('compose').hidden=inDetail;
  $('collection-overview').hidden=inDetail;
  $('collection-detail').hidden=!inDetail;
  if(!inDetail){
    const cards=sections.map(node=>{
      const children=collections.filter(item=>item.parent===node.id && item.kind===currentKind);
      const targets=new Set([node.id,...children.map(item=>item.id)]);
      return collectionCard(node.name,items.filter(item=>targets.has(item.collection)).length,
                            collectionPath(currentKind,node.id),children.length);
    });
    cards.push(collectionCard('未分区',outside.length,collectionPath(currentKind,'inbox')));
    $('section-cards').replaceChildren(...cards);
    return;
  }
  const title=folder?.name || section?.name || '未分区';
  const trail=[link('全部分区',collectionPath(currentKind))];
  if(folder)trail.push(el('span','/'),link(section.name,collectionPath(currentKind,section.id)));
  $('collection-path').replaceChildren(...trail,el('span','/'),el('span',title));
  $('collection-heading').textContent=title;
  $('new-folder').hidden=!section || Boolean(folder);
  $('folder-cards').replaceChildren(...(folder?[]:folders.map(node=>collectionCard(
    node.name,items.filter(item=>item.collection===node.id).length,
    collectionPath(currentKind,section.id,node.id)))));
  const destination=folder?.id || section?.id;
  renderList($('type-reports'),destination?items.filter(item=>item.collection===destination):outside,true);
}
function dialogError(id,message=''){
  $(id).textContent=message;
  $(id).hidden=!message;
}
function openCollection(parent){
  collectionTarget={kind:currentKind,parent};
  $('collection-title').textContent=parent?'新建文件夹':'新建分区';
  $('collection-name').value='';
  dialogError('collection-error');
  $('collection-dialog').showModal();
}
$('new-section').onclick=()=>openCollection('');
$('new-folder').onclick=()=>openCollection(selectedSection);
$('collection-cancel').onclick=()=>$('collection-dialog').close();
$('collection-form').onsubmit=async event=>{
  event.preventDefault();
  const {kind,parent}=collectionTarget;
  const button=event.submitter;
  button.disabled=true;
  dialogError('collection-error');
  try{
    const item=await api('/api/collections/'+kind,{name:$('collection-name').value,parent});
    if(!collections.some(node=>node.id===item.id))collections.push(item);
    $('collection-dialog').close();
    if(currentKind===kind)location.hash=collectionPath(kind,parent||item.id,parent?item.id:'');
  }catch(error){dialogError('collection-error',error.message);}
  finally{button.disabled=false;}
};
function openPlacement(report){
  placementTarget=report;
  const choices=[option('未分区','')];
  for(const section of collections.filter(node=>node.kind===report.kind && !node.parent)){
    choices.push(option(section.name,section.id));
    for(const folder of collections.filter(node=>node.parent===section.id)){
      choices.push(option(section.name+' / '+folder.name,folder.id));
    }
  }
  $('report-location').replaceChildren(...choices);
  $('report-location').value=report.collection;
  dialogError('placement-error');
  $('placement-dialog').showModal();
}
$('placement-cancel').onclick=()=>$('placement-dialog').close();
$('placement-form').onsubmit=async event=>{
  event.preventDefault();
  const report=placementTarget, collection=$('report-location').value, button=event.submitter;
  button.disabled=true;
  dialogError('placement-error');
  try{
    await api(reportPath(report)+'/placement',{collection});
    const current=reports.find(row=>row.kind===report.kind && row.id===report.id);
    if(current)current.collection=collection;
    $('placement-dialog').close();
    renderLists();
  }catch(error){dialogError('placement-error',error.message);}
  finally{button.disabled=false;}
};
function configure(kind){
  currentKind=kind;const options={video:['VIDEO DECONSTRUCTION','视频拆解','把一个完整视频，整理成连贯的教材与演示。','B站分享链接或整段分享文字'],book:['FICTION DECONSTRUCTION','网文拆解','沿着情节、人物和世界规则，读清故事如何运转。',''],agent:['AGENT DECONSTRUCTION','Agent 源码拆解','从公开源码看清入口、模块、工具调用与停止条件。','GitHub / DeepWiki 项目主页']};
  const config=options[kind];$('type-eyebrow').textContent=config[0];$('compose-title').textContent=config[1];$('compose-description').textContent=config[2];$('url-label').textContent=config[3];
  $('url-field').hidden=kind==='book';$('source-url').required=kind!=='book';
  $('pdf-file').required=kind==='book';
  for(const type of ['video','book','agent'])$(type+'-options').hidden=kind!==type;
  $('source-url').placeholder=kind==='video'?'https://www.bilibili.com/video/…':'https://github.com/作者/项目';
}
async function showRoute(){
  const version=++routeVersion;clearTimeout(poll);active=null;notice();$('mark').hidden=true;
  if($('annotation').open)$('annotation').close();if($('evidence-dialog').open)$('evidence-dialog').close();
  const path=location.hash.slice(1)||'home',match=/^report\/(video|book|agent)\/([a-f0-9]{32})$/.exec(path);
  const create=/^new\/(video|book|agent)(?:\/sections\/(inbox|[a-f0-9]{32})(?:\/([a-f0-9]{32}))?)?$/.exec(path);
  const page=match?'reader':create?'new':path==='library'?'library':'home';
  for(const name of ['home','new','library','reader'])$(name+'-page').hidden=name!==page;
  for(const anchor of document.querySelectorAll('[data-nav]'))anchor.setAttribute('aria-current',anchor.dataset.nav===(create?.[1]||(page==='reader'?'library':page))?'page':'false');
  $('page-context').textContent=match?'阅读报告':create?names[create[1]]+'拆解':page==='library'?'报告库':'拆解工作台';window.scrollTo(0,0);
  if(create){
    configure(create[1]);
    selectedSection=create[2]||'';
    selectedFolder=create[3]||'';
    $('compose').hidden=Boolean(selectedSection);
    $('collection-overview').hidden=true;
    $('collection-detail').hidden=true;
  }
  try{
    if(match){$('reader-page').replaceChildren(el('p','正在打开报告…','empty'));return refreshReport(match[1],match[2],version);}
    await loadReports();if(version!==routeVersion)return;
    if(create){
      const savedCollections=await api('/api/collections');
      if(version!==routeVersion)return;
      collections=savedCollections;
    }
    renderLists();
    if(reports.some(isWorking))poll=setTimeout(()=>pollLibrary(version),3500);
  }catch(error){if(version===routeVersion)notice(error.message);}
}
async function refreshReport(kind,id,version){
  try{
    const doc=await api('/api/reports/'+kind+'/'+id);if(version!==routeVersion)return;
    active=doc;renderReport(doc);
    if(isWorking(doc))poll=setTimeout(()=>refreshReport(kind,id,version),2500);
  }catch(error){if(version===routeVersion)notice(error.message);}
}
function table(value){
  const wrap=el('div',undefined,'table-wrap'),node=el('table');node.append(el('caption',value.title));const head=el('thead'),tr=el('tr');
  for(const text of value.columns){const th=el('th',text);th.scope='col';tr.append(th);}head.append(tr);node.append(head);
  const body=el('tbody');for(const row of value.rows){const line=el('tr');for(const text of row){const cell=el('td');rich(cell,String(text??''));line.append(cell);}body.append(line);}node.append(body);wrap.append(node);return wrap;
}
function textBlock(root,text,tag='p'){const node=el(tag);rich(node,text);root.append(node);return node;}
function clock(seconds){const value=Math.floor(seconds);return Math.floor(value/60)+':'+String(value%60).padStart(2,'0');}
function timestamp(doc,seconds){const url=new URL(doc.url);url.searchParams.set('t',Math.floor(seconds));return url.href;}
function rich(root,text){
  const pattern=/(\*\*([^*]+)\*\*)|(`([^`]+)`)|\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g;let start=0,match;
  function plain(value){
    const words=[...terms.keys()].filter(word=>word&&terms.get(word).level!=='familiar'&&value.includes(word)).sort((a,b)=>b.length-a.length);let pos=0;
    while(pos<value.length){let at=value.length,word='';for(const key of words){const next=value.indexOf(key,pos);if(next>=0&&next<at){at=next;word=key;}}root.append(document.createTextNode(value.slice(pos,at)));if(!word)break;root.append(btn(word,()=>annotate(word),'term'));pos=at+word.length;}
  }
  while((match=pattern.exec(text))){plain(text.slice(start,match.index));if(match[2])root.append(el('strong',match[2]));else if(match[4])root.append(el('code',match[4]));else{const anchor=link(match[5],match[6]);anchor.target='_blank';anchor.rel='noopener noreferrer';root.append(anchor);}start=pattern.lastIndex;}
  plain(text.slice(start));
}
function annotate(word){selectedWord=word;$('mark').hidden=true;$('termname').textContent=word;$('meaning').value=terms.get(word)?.meaning||'';$('annotation').showModal();$('meaning').focus();}
function videoTerms(doc){const result=new Map();for(const section of doc.sections||[])for(const word of section.terms||[])result.set(word.word,{...word,level:'learning'});for(const item of doc.assessment||[])if(item.level==='familiar'&&result.has(item.term))result.get(item.term).level='familiar';for(const word of doc.terms||[])result.set(word.word,word);return result;}
function diagram(frames){
  const box=el('div',undefined,'diagram'),board=el('div',undefined,'board'),caption=el('p',undefined,'caption'),controls=el('div',undefined,'controls'),count=el('span');let index=0,interval=0;
  function stop(){clearInterval(interval);interval=0;play.textContent='播放';}
  function draw(){board.replaceChildren();const frame=frames[index];
    const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 100 100');svg.setAttribute('preserveAspectRatio','none');svg.setAttribute('aria-hidden','true');
    for(const edge of frame.edges||[]){const a=frame.nodes.find(n=>n.id===edge.source),b=frame.nodes.find(n=>n.id===edge.target);if(!a||!b)continue;const line=document.createElementNS(ns,'line');for(const [key,value]of Object.entries({x1:a.x,y1:a.y,x2:b.x,y2:b.y,stroke:'#5b8ead','stroke-width':1}))line.setAttribute(key,value);svg.append(line);}board.append(svg);
    for(const item of frame.nodes){const node=el('div',item.label,'node '+item.tone);node.style.left=item.x+'%';node.style.top=item.y+'%';node.style.width=item.width+'%';board.append(node);}caption.textContent=frame.caption;count.textContent=(index+1)+' / '+frames.length;prev.disabled=index===0;next.disabled=index===frames.length-1;
  }
  const prev=btn('上一步',()=>{stop();index--;draw();}),next=btn('下一步',()=>{stop();index++;draw();}),play=btn('播放',()=>{if(interval){stop();return;}if(index===frames.length-1)index=0;draw();play.textContent='暂停';interval=setInterval(()=>{if(!box.isConnected){stop();return;}index++;draw();if(index===frames.length-1)stop();},2200);});controls.append(play,prev,next,count);box.append(board,caption,controls);draw();return box;
}
function practiceBlock(practice){
  const root=el('section',undefined,'practice');root.append(el('h3','实操 · '+practice.title));
  root.append(el('p',practice.dataOrigin==='transcript'?'数据：字幕中的示例，未取得课程配套原始文件。':'数据：系统补充的教学数据，非课程原始数据。','hint'));
  if(practice.dataDescription)textBlock(root,practice.dataDescription);
  if(practice.dataset?.columns?.length)root.append(table({title:'示例数据',...practice.dataset}));
  const list=el('ol');for(const step of practice.steps||[]){const li=el('li');rich(li,step);list.append(li);}root.append(list);
  const setup=sqlSetup(practice);if(setup){root.append(el('h4','准备示例数据'),el('p','在自己的SQLite新建练习库中执行，再运行下方查询。','hint'),el('pre',setup));}
  if(practice.code){const pre=el('pre');pre.append(el('code',practice.code));root.append(pre);}
  const run=practice.execution||{};root.append(el('h4',run.status==='executed'?'实际运行结果':'尚未执行'),el('p',run.message||'未在本机执行。','hint'));
  if(run.output){let value;try{value=JSON.parse(run.output);}catch{}root.append(value?.columns&&value?.rows?table({title:'查询结果',...value}):el('pre',run.output));}
  if(practice.expected){root.append(el('h4','预期结果（非实测）'));textBlock(root,practice.expected);}return root;
}
function sqlSetup(practice){const data=practice.dataset;if(practice.tool!=='sql'||!data?.columns?.length)return '';const quote=value=>"'"+String(value??'').replace(/'/g,"''")+"'";return ['CREATE TABLE data ('+data.columns.map((name,i)=>'"'+name.replace(/"/g,'""')+'" '+(data.types?.[i]==='number'?'NUMERIC':'TEXT')).join(', ')+');',...data.rows.map(row=>'INSERT INTO data VALUES ('+row.map(quote).join(', ')+');')].join('\n');}
function videoBlocks(doc){return doc.sections.map(section=>({title:section.title,render(root){
  const stamp=link('↗ '+clock(section.time)+' 原视频',timestamp(doc,section.time),'stamp');stamp.target='_blank';stamp.rel='noopener noreferrer';root.append(stamp);
  for(const paragraph of section.paragraphs)textBlock(root,paragraph);
  for(const value of section.tables||[])root.append(table(value));
  for(const chart of section.charts||[])root.append(plotFigure(chart));
  if(section.supplements?.length){const aside=el('aside',undefined,'supplement');aside.append(el('h3','系统补充'));for(const paragraph of section.supplements)textBlock(aside,paragraph);root.append(aside);}
  for(const practice of section.practices||[])root.append(practiceBlock(practice));
  if(section.frames?.length)root.append(el('h3',section.demoTitle),diagram(section.frames));
}}));}
function evidenceButton(item,pages,format){
  if(!item.verified)return el('span','原文短引未核对','unverified');
  const location=(format||'pdf')==='pdf'?'第'+item.page+'页':'片段 '+item.page;
  return btn('查看原文 · '+location,()=>{$('evidence-title').textContent=((format||'pdf')==='pdf'?'PDF ':'原文 ')+location;$('evidence-quote').textContent=item.quote;$('evidence-text').textContent=pages[item.page-1];$('evidence-dialog').showModal();},'evidence-link');
}
function pausedBookBlocks(doc){
  const chapters=doc.chapters||[], blocks=[];
  for(let start=0;start<chapters.length;start+=10){
    const group=chapters.slice(start,start+10);
    blocks.push({title:'第 '+group[0].number+'–'+group.at(-1).number+' 回',render(root){
      const list=el('ul');
      for(const chapter of group){
        const item=el('li');
        item.append(btn(chapter.title,()=>{
          $('evidence-title').textContent=chapter.title;
          $('evidence-quote').textContent='原文片段 '+chapter.first+'–'+chapter.last;
          $('evidence-text').textContent=doc.pages.slice(chapter.first-1,chapter.last).join('\n\n');
          $('evidence-dialog').showModal();
        },'evidence-link'));
        list.append(item);
      }
      root.append(list);
    }});
  }
  return blocks;
}
function chapterNoteBlocks(doc){
  return doc.chapter_notes.map(({title,note})=>({title,render(root){
    root.append(el('p',note.summary));
    for(const event of note.events){
      root.append(el('h3',event.name),el('p',event.detail),evidenceButton(event,doc.pages,doc.format));
    }
    if(note.changes.length){
      const list=el('ul');
      for(const change of note.changes)list.append(el('li',change));
      root.append(el('h3','人物变化'),list);
    }
  }}));
}
function bookUsage(usage){
  const counts=usage.reported?`已记录 ${usage.input_tokens.toLocaleString()} 输入、${usage.output_tokens.toLocaleString()} 输出 token。`:'暂无已记录的 token 用量。';
  return `${counts} ${usage.reported}/${usage.attempts} 次尝试返回用量。`;
}
function bookBlocks(doc){
  const result=doc.result,pages=doc.pages||[];return [
    {title:'故事概览',render(root){textBlock(root,result.summary||'');textBlock(root,result.genre||'');}},
    {title:'故事逻辑图',render(root){const list=el('ol',undefined,'plot-flow');for(const item of result.plot||[]){const li=el('li');li.append(el('h3',item.name));textBlock(li,item.detail);li.append(evidenceButton(item,pages,doc.format));list.append(li);}root.append(list);}},
    {title:'人物关系图',render(root){
      if(result.graph?.nodes.length)root.append(characterFigure(result.graph,doc.format));
      else textBlock(root,'材料中没有足够的人物信息可绘图。');
      for(const item of result.relations||[]){
        root.append(el('h3',item.from+' — '+item.to));
        textBlock(root,item.detail);
        root.append(evidenceButton(item,pages,doc.format));
      }
    }},
    ...[['人物设定','characters'],['世界观与规则','world']].map(([title,key])=>({title,render(root){for(const item of result[key]||[]){root.append(el('h3',item.name));textBlock(root,item.detail);root.append(evidenceButton(item,pages,doc.format));}}})),
    {title:'证据缺口与待复核',render(root){for(const value of result.gaps||[])textBlock(root,value);if(!result.gaps?.length)textBlock(root,'未列出额外缺口，故事解读仍需结合原文复核。');}}
  ];
}
function markdownBlocks(markdown){
  const sections=[];let current={title:'报告概览',lines:[]};
  for(const line of markdown.split('\n')){if(/^## /.test(line)){if(current.lines.some(s=>s.trim()))sections.push(current);current={title:line.slice(3),lines:[]};}else current.lines.push(line);}if(current.lines.length)sections.push(current);
  return sections.map(section=>({title:section.title,render(root){renderMarkdown(root,section.lines.join('\n'));}}));
}
function renderMarkdown(root,markdown){
  const lines=markdown.split('\n');let i=0;
  while(i<lines.length){const line=lines[i];
    if(!line.trim()||/^# /.test(line)){i++;continue;}
    if(/^```/.test(line)){const body=[];i++;while(i<lines.length&&!/^```/.test(lines[i]))body.push(lines[i++]);root.append(el('pre',body.join('\n')));i++;continue;}
    if(/^\|/.test(line)&&i+1<lines.length&&/^\|?\s*:?-/.test(lines[i+1])){const cells=text=>text.trim().replace(/^\||\|$/g,'').split('|').map(s=>s.trim());const columns=cells(line);const rows=[];i+=2;while(i<lines.length&&/^\|/.test(lines[i]))rows.push(cells(lines[i++]));root.append(table({title:'模块与要点',columns,rows}));continue;}
    if(/^#{3,6} /.test(line)){textBlock(root,line.replace(/^#+\s*/,''),'h3');i++;continue;}
    if(/^\s*[-*]\s|^\d+\.\s/.test(line)){const list=el(/^\d/.test(line)?'ol':'ul');while(i<lines.length&&/^\s*[-*]\s|^\d+\.\s/.test(lines[i])){const li=el('li');rich(li,lines[i++].replace(/^\s*(?:[-*]|\d+\.)\s/,''));list.append(li);}root.append(list);continue;}
    const paragraph=[];while(i<lines.length&&lines[i].trim()&&!/^(?:#|```|\||[-*] |\d+\. )/.test(lines[i]))paragraph.push(lines[i++]);
    if(paragraph.length)textBlock(root,paragraph.join(' '));else{ textBlock(root,line);i++; }
  }
}
function renderReport(doc){
  const root=$('reader-page');root.replaceChildren();terms=doc.kind==='video'&&doc.status==='completed'?videoTerms(doc):new Map();
  const pausedBook=doc.kind==='book'&&doc.status==='paused'&&doc.chapters?.length;
  const chapterNotes=doc.chapter_notes?.length;
  const heading=el('header',undefined,'reader-heading'),tools=el('div',undefined,'reader-actions');tools.append(link('← 报告库','#library'));
  let next;
  if(pausedBook&&doc.markdown)tools.append(link('导出目录 Markdown',reportPath(doc)+'/download','button'));
  if(chapterNotes&&doc.status!=='completed')tools.append(link('导出已保存笔记',reportPath(doc)+'/download','button'));
  if(doc.can_continue){
    next=btn('继续拆解（最多 3 回）',async()=>{
      next.disabled=true;
      try{await api(reportPath(doc)+'/continue',{});showRoute();}catch(error){notice(error.message);next.disabled=false;}
    },'primary');
    if(chapterNotes||pausedBook)tools.append(next);
  }
  if(doc.status==='completed'){tools.append(link('导出 Markdown',reportPath(doc)+'/download','button'));if(doc.kind==='video')tools.append(btn('重新拆解',async()=>{try{const next=await api(reportPath(doc)+'/revise',{});location.hash='report/'+routeKey(next.kind,next.id);}catch(e){notice(e.message);}}));}
  heading.append(tools,el('span',names[doc.kind]+'报告','eyebrow'),el('h1',compactTitle(doc.title)),el('p',doc.message||'','meta'));
  if(doc.usage)heading.append(el('p',bookUsage(doc.usage),'meta'));
  if(compactTitle(doc.title)!==doc.title){const source=el('details');source.append(el('summary','查看完整标题'),el('p',doc.title));heading.append(source);}root.append(heading);
  if(doc.status!=='completed'&&!pausedBook&&!chapterNotes){const state=el('div',undefined,'task-state');if(isWorking(doc))state.append(el('div',undefined,'busy'));state.append(el('h2',statuses[doc.status]||'处理中'),el('p',doc.message));
    if(next)state.append(next);
    else if(doc.kind==='book'&&doc.status==='paused'&&doc.pages?.length&&doc.can_continue===undefined){
      state.append(el('p','当前服务没有加载续跑功能。请关闭旧的「解构 deconstruct」命令窗口，再从桌面打开。'));
    }
    if(doc.kind==='video'&&['failed','interrupted'].includes(doc.status))state.append(btn('重试',async()=>{try{await api(reportPath(doc)+'/retry',{});showRoute();}catch(e){notice(e.message);}},'primary'));root.append(state);return;}
  const blocks=chapterNotes?chapterNoteBlocks(doc):pausedBook?pausedBookBlocks(doc):doc.kind==='video'?videoBlocks(doc):doc.kind==='book'?bookBlocks(doc):markdownBlocks(doc.markdown);
  const layout=el('div',undefined,'reading-layout'),toc=el('nav',undefined,'reader-toc'),body=el('div',undefined,'reading-body');toc.setAttribute('aria-label','报告目录');toc.append(el('h2','报告目录'));const list=el('ol');
  blocks.forEach((block,index)=>{const item=el('li');item.append(btn(block.title,()=>{$('chapter-'+index).scrollIntoView({block:'start'});remember(doc,index,-readingInset());}));list.append(item);
    const article=el('article');article.id='chapter-'+index;article.append(el('h2',block.title));block.render(article);body.append(article);
  });toc.append(list);layout.append(toc,body);root.append(layout);
  try{const saved=JSON.parse(localStorage.getItem('deconstruct.position.'+routeKey(doc.kind,doc.id)));if(saved&&Number.isInteger(saved.chapter)&&saved.chapter>=0&&saved.chapter<blocks.length)setTimeout(()=>{if(active===doc)window.scrollTo(0,$('chapter-'+saved.chapter).offsetTop+Math.max(-readingInset(),Number(saved.offset)||0));},0);}catch{}
}
function readingInset(){return document.querySelector('.topbar').getBoundingClientRect().height+24;}
function remember(doc,chapter,offset){try{localStorage.setItem('deconstruct.position.'+routeKey(doc.kind,doc.id),JSON.stringify({chapter,offset}));}catch{}}
let positionTimer=0;window.addEventListener('scroll',()=>{clearTimeout(positionTimer);const doc=active;if(!doc||doc.status!=='completed')return;positionTimer=setTimeout(()=>{if(active!==doc)return;const articles=[...document.querySelectorAll('.reading-body>article')];let index=0;for(let i=0;i<articles.length;i++)if(articles[i].getBoundingClientRect().top<=readingInset()+25)index=i;if(articles[index])remember(doc,index,Math.max(-readingInset(),window.scrollY-articles[index].offsetTop));},150);},{passive:true});
$('compose').onsubmit=async event=>{
  event.preventDefault();notice();const button=$('submit'),kind=currentKind;button.disabled=true;button.textContent='正在提交…';
  try{let doc;
    if(kind==='book'){const file=$('pdf-file').files[0];if(!file)throw Error('请选择小说文件。');const settings={provider:$('provider').value,endpoint:$('endpoint').value.trim(),model:$('model').value.trim(),key:$('api-key').value};const response=await fetch('/api/reports/book?title='+encodeURIComponent(file.name),{method:'POST',headers:{'Content-Type':'application/octet-stream','X-AI-Settings':encodeURIComponent(JSON.stringify(settings))},body:file});doc=await response.json();if(!response.ok)throw Error(doc.error||'文件提交失败');$('api-key').value='';}
    else doc=await api('/api/reports/'+kind,{url:$('source-url').value,subtitle:$('subtitle').value,allowFrames:$('allowframes').checked,category:$('video-category').value});
    location.hash='report/'+routeKey(kind,doc.id);
  }catch(error){notice(error.message);}finally{button.disabled=false;button.textContent='开始拆解';}
};
$('subtitle-file').onchange=async event=>{const file=event.target.files[0];if(file)$('subtitle').value=await file.text();};
$('provider').onchange=()=>{$('custom-provider').hidden=$('provider').value!=='custom';};
for(const button of document.querySelectorAll('[data-filter]'))button.onclick=()=>{filter=button.dataset.filter;for(const item of document.querySelectorAll('[data-filter]'))item.classList.toggle('selected',item===button);renderLists();};
async function saveTerm(level){const doc=active;if(!doc||doc.kind!=='video')return;try{await api(reportPath(doc)+'/term',{word:selectedWord,meaning:$('meaning').value.trim(),level});$('annotation').close();getSelection().removeAllRanges();await refreshReport(doc.kind,doc.id,routeVersion);}catch(error){notice(error.message);}}
$('termform').onsubmit=event=>{event.preventDefault();saveTerm($('meaning').value.trim()?'learning':'marked');};$('known').onclick=()=>saveTerm('familiar');$('close').onclick=()=>$('annotation').close();$('evidence-close').onclick=()=>$('evidence-dialog').close();
document.addEventListener('selectionchange',()=>{if($('annotation').open)return;const selection=getSelection(),word=selection.toString().trim();const valid=active?.kind==='video'&&active.status==='completed'&&word&&word.length<=100&&selection.rangeCount&&$('reader-page').contains(selection.getRangeAt(0).commonAncestorContainer);$('mark').hidden=!valid;if(valid)selectedWord=word;});$('mark').onpointerdown=event=>event.preventDefault();$('mark').onclick=()=>annotate(selectedWord);
window.addEventListener('hashchange',showRoute);showRoute();
