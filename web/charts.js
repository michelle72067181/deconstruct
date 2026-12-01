'use strict';

const chartNames={tree:'树状图',line:'折线图',sankey:'桑基图',rose:'玫瑰图'};
const chartColors=['#0077a8','#b45132','#456c53','#775798','#9a692d','#49698d','#995770','#50676c'];

function chartCanvas(label,width,height){
  const wrap=el('div',undefined,'chart-scroll');
  wrap.tabIndex=0;
  wrap.setAttribute('aria-label',label+'，图形区域可横向滚动');
  const canvas=el('canvas');
  const density=Math.min(2,8192/width,8192/height);
  canvas.width=Math.ceil(width*density);
  canvas.height=Math.ceil(height*density);
  canvas.style.minWidth=Math.min(width,580)+'px';
  canvas.style.maxWidth=width+'px';
  canvas.setAttribute('role','img');
  canvas.setAttribute('aria-label',label);
  wrap.append(canvas);
  const ctx=canvas.getContext('2d');
  ctx.scale(density,density);
  ctx.fillStyle='#f7fafc';
  ctx.fillRect(0,0,width,height);
  ctx.font='16px Microsoft YaHei, sans-serif';
  ctx.textBaseline='middle';
  return {wrap,canvas,ctx};
}

function chartText(ctx,text,x,y,align='center',maxWidth=180){
  ctx.fillStyle='#243848';
  ctx.textAlign=align;
  ctx.fillText(text,x,y,maxWidth);
}

function chartStroke(ctx,points,color='#acbcc9',width=1){
  ctx.strokeStyle=color;
  ctx.lineWidth=width;
  ctx.beginPath();
  points.forEach(([x,y],index)=>index?ctx.lineTo(x,y):ctx.moveTo(x,y));
  ctx.stroke();
}

function drawLine(ctx,values,width,height,unit){
  const low=Math.min(0,...values.map(row=>row.value));
  const high=Math.max(0,...values.map(row=>row.value));
  const span=high-low||1;
  const y=value=>height-62-(value-low)/span*(height-120);
  const left=82,right=width-48;
  chartText(ctx,unit||'数值',left,25,'left');
  for(let tick=0;tick<=4;tick++){
    const value=low+span*tick/4;
    chartStroke(ctx,[[left,y(value)],[right,y(value)]],'#d5dee5');
    chartText(ctx,Number(value.toPrecision(4)),left-10,y(value),'right',65);
  }
  const points=values.map((row,i)=>[left+(right-left)*i/Math.max(values.length-1,1),y(row.value)]);
  chartStroke(ctx,points,chartColors[0],3);
  points.forEach(([x,py],i)=>{
    ctx.fillStyle=chartColors[0];
    ctx.beginPath();ctx.arc(x,py,5,0,Math.PI*2);ctx.fill();
    chartText(ctx,values[i].value,x,py-16);
    chartText(ctx,values[i].label,x,height-35,'center',Math.max(45,(right-left)/values.length));
  });
}

function drawRose(ctx,values,width,height,unit){
  const cx=width/2,cy=height/2,radius=height/2-64;
  const max=Math.max(...values.map(row=>row.value));
  const angle=2*Math.PI/values.length;
  for(const fraction of [.25,.5,1]){
    ctx.strokeStyle='#c9d7e2';ctx.lineWidth=1;
    ctx.beginPath();ctx.arc(cx,cy,radius*Math.sqrt(fraction),0,Math.PI*2);ctx.stroke();
  }
  values.forEach((row,i)=>{
    const start=-Math.PI/2+i*angle,mid=start+angle/2;
    ctx.fillStyle=chartColors[i%chartColors.length];
    ctx.beginPath();ctx.moveTo(cx,cy);
    ctx.arc(cx,cy,radius*Math.sqrt(row.value/max),start+.01,start+angle-.01);
    ctx.closePath();ctx.fill();
    chartText(ctx,row.label+' '+row.value,cx+(radius+24)*Math.cos(mid),cy+(radius+24)*Math.sin(mid),'center',145);
  });
}

function drawSankey(ctx,values,width,height,unit){
  const sourceNames=[...new Set(values.map(row=>row.parent))],targetNames=[...new Set(values.map(row=>row.label))];
  const gap=14;
  const scale=(height-92-gap*(Math.max(sourceNames.length,targetNames.length)-1))/values.reduce((sum,row)=>sum+row.value,0);
  const left=155,right=width-155;
  function blocks(names,key,x,align){
    let y=55;
    const result=new Map();
    for(const [i,name] of names.entries()){
      const total=values.filter(row=>row[key]===name).reduce((sum,row)=>sum+row.value,0);
      const h=total*scale;
      result.set(name,{y,color:chartColors[i%chartColors.length]});
      ctx.fillStyle=chartColors[i%chartColors.length];
      ctx.fillRect(x-5,y,10,h);
      chartText(ctx,name,x+(align==='right'?-12:12),y+h/2,align,130);
      y+=h+gap;
    }
    return result;
  }
  const sources=blocks(sourceNames,'parent',left,'right'),targets=blocks(targetNames,'label',right,'left');
  const center=(left+right)/2;
  for(const row of values){
    const s=sources.get(row.parent),t=targets.get(row.label),h=row.value*scale;
    ctx.fillStyle=s.color+'82';
    ctx.beginPath();ctx.moveTo(left,s.y);ctx.bezierCurveTo(center,s.y,center,t.y,right,t.y);
    ctx.lineTo(right,t.y+h);ctx.bezierCurveTo(center,t.y+h,center,s.y+h,left,s.y+h);
    ctx.closePath();ctx.fill();
    if(h>=21)chartText(ctx,row.value,center,(s.y+t.y+h)/2);
    s.y+=h;t.y+=h;
  }
  chartText(ctx,'来源',left,27);chartText(ctx,'去向',right,27);
  if(unit)chartText(ctx,unit,center,27);
}

function treeRows(values){
  const names=new Set(values.map(row=>row.label));
  const rows=[],visited=new Set();
  function visit(row,depth){
    if(visited.has(row.label))return;
    visited.add(row.label);
    rows.push({...row,depth});
    values.filter(child=>child.parent===row.label).forEach(child=>visit(child,depth+1));
  }
  values.filter(row=>!names.has(row.parent)).forEach(row=>visit(row,0));
  values.forEach(row=>visit(row,0));
  return rows;
}

function drawTree(ctx,rows){
  const positions=new Map(rows.map((row,i)=>[row.label,[40+row.depth*30,34+38*i]]));
  for(const row of rows){
    const [x,y]=positions.get(row.label),parent=positions.get(row.parent);
    if(parent && parent[0]<x)chartStroke(ctx,[parent,[parent[0],y],[x,y]],'#8da9be',2);
  }
  for(const row of rows){
    const [x,y]=positions.get(row.label);
    ctx.fillStyle=chartColors[row.depth%chartColors.length];
    ctx.fillRect(x-5,y-5,10,10);
    chartText(ctx,row.label,x+13,y,'left',200);
  }
}

function plotFigure(chart){
  const figure=el('figure',undefined,'report-chart'),kind=chart.kind;
  const title=chartNames[kind]+' · '+chart.title;
  figure.append(el('figcaption',title));
  const values=chart.values.filter(row=>row.label && (kind==='tree'||Number.isFinite(row.value))
    && (!['rose','sankey'].includes(kind)||row.value>0) && (kind!=='sankey'||row.parent));
  if(!values.length){
    figure.append(el('p','没有足够的绘图数据。','hint'));
    return figure;
  }
  const tree=kind==='tree'?treeRows(values):[];
  const width=kind==='tree'?Math.max(640,260+30*Math.max(...tree.map(row=>row.depth))):Math.max(660,values.length*(kind==='line'?65:38));
  const height=kind==='tree'?tree.length*38+30:kind==='sankey'?Math.max(310,values.length*28):380;
  const {wrap,ctx}=chartCanvas(title,width,height);
  if(kind==='tree')drawTree(ctx,tree);
  if(kind==='line')drawLine(ctx,values,width,height,chart.unit);
  if(kind==='rose')drawRose(ctx,values,width,height,chart.unit);
  if(kind==='sankey')drawSankey(ctx,values,width,height,chart.unit);
  figure.append(wrap,el('p',chart.reading,'chart-reading'),
    el('p',chart.origin==='transcript'?'数据来源：视频字幕示例':'数据来源：系统补充的教学示例','hint'));
  const details=el('details');
  details.append(el('summary','查看绘图数据'),table({title:'绘图数据',columns:
    kind==='tree'?['节点','父节点']:kind==='sankey'?['来源','去向',chart.unit||'流量']:['类别',chart.unit||'数值'],
    rows:values.map(row=>kind==='tree'?[row.label,row.parent||'根节点']:kind==='sankey'?[row.parent,row.label,row.value]:[row.label,row.value])}));
  figure.append(details);
  return figure;
}

function characterFigure(graph,format='pdf'){
  const location=number=>format==='pdf'?'第 '+number+' 页':'片段 '+number;
  const {nodes,edges}=graph;
  const figure=el('figure',undefined,'report-chart');
  const indexed=new Map(nodes.map((node,index)=>[node.name,index]));
  const categories=[...new Set(nodes.map(node=>node.category))];
  const color=name=>name==='类别未确认'?'#687884':chartColors[categories.indexOf(name)%chartColors.length];
  const width=Math.max(630,70+nodes.length*116), height=340;
  const {wrap,canvas,ctx}=chartCanvas('人物关系网络，按首次出场排序',width,height);
  canvas.style.minWidth=width+'px';
  const maximum=Math.max(1,...edges.map(edge=>edge.count||0));
  const x=index=>66+index*(width-132)/Math.max(nodes.length-1,1);
  const base=height-78;
  function draw(focus){
    ctx.fillStyle='#f7fafc';ctx.fillRect(0,0,width,height);
    chartStroke(ctx,[[32,base],[width-32,base]],'#b7c7d2');
    for(const edge of edges){
      if(focus && edge.source!==focus && edge.target!==focus)continue;
      const a=x(indexed.get(edge.source)),b=x(indexed.get(edge.target));
      const depth=Math.min(300,48+Math.abs(a-b)*.48);
      ctx.strokeStyle=edge.count?'rgba(0,94,150,'+(.3+.65*edge.count/maximum)+')':'#8093a4';
      ctx.lineWidth=edge.count?2+3*edge.count/maximum:1.5;
      ctx.setLineDash(edge.count?[]:[5,5]);
      ctx.beginPath();ctx.moveTo(a,base);ctx.bezierCurveTo(a,base-depth,b,base-depth,b,base);ctx.stroke();
    }
    ctx.setLineDash([]);
    nodes.forEach((node,i)=>{
      ctx.fillStyle=color(node.category);
      ctx.beginPath();ctx.arc(x(i),base,focus===node.name?12:8,0,Math.PI*2);ctx.fill();
      chartText(ctx,node.name,x(i),base+23,'center',106);
      chartText(ctx,node.page?location(node.page):'出场未确认',x(i),base+48,'center',106);
    });
  }
  const focus=el('label','查看某个人物的联系'),select=el('select');
  select.setAttribute('aria-label','查看某个人物的联系');
  select.append(option('显示所有人物',''),...nodes.map(node=>option(node.name,node.name)));
  select.onchange=()=>draw(select.value);
  focus.append(select);
  draw('');
  const legend=el('ul',undefined,'chart-legend');
  for(const category of categories){
    const item=el('li'),swatch=el('span');
    swatch.style.background=color(category);
    item.append(swatch,document.createTextNode(category));legend.append(item);
  }
  figure.append(focus,wrap,legend,el('p','从左到右按姓名在提取文本中首次出现排序。节点颜色表示人物背景。线越深，核对到的同场片段越多。虚线表示已有关系证据，次数未确认。','chart-reading'),
    el('p','同一对人物在同一段可核对的场景中计一次，重叠引文合并。连接较多的人物和内部连线较密的一组人物，可优先回读。计数仅覆盖已识别且能核对的片段。','hint'));
  const details=el('details');
  const degrees=new Map(nodes.map(node=>[node.name,0]));
  for(const edge of edges)for(const name of [edge.source,edge.target])degrees.set(name,degrees.get(name)+1);
  details.append(el('summary','查看人物与连线数据'),
    table({title:'人物',columns:['姓名','首次出现','背景','连接人数'],rows:nodes.map(node=>[node.name,node.page?location(node.page):'未确认',node.category,degrees.get(node.name)])}),
    table({title:'连线',columns:['人物','人物','核对次数'],rows:edges.map(edge=>[edge.source,edge.target,edge.count??'未确认'])}));
  figure.append(details);
  return figure;
}
