'use strict';

const $ = (selector) => document.querySelector(selector);
const reader = $('#reader');

function el(tag, value, css) {
  const node = document.createElement(tag);
  if (value !== undefined) node.textContent = value;
  if (css) node.className = css;
  return node;
}

function option(label, value) {
  const node = el('option', label);
  node.value = value;
  return node;
}

function table({title, columns, rows}) {
  const wrap = el('div', undefined, 'table-wrap');
  const grid = el('table');
  const head = el('tr');
  grid.append(el('caption', title), head);
  for (const name of columns) {
    const cell = el('th', name);
    cell.scope = 'col';
    head.append(cell);
  }
  for (const row of rows) {
    const line = el('tr');
    for (const value of row) line.append(el('td', value));
    grid.append(line);
  }
  wrap.append(grid);
  return wrap;
}

function openReader(title, label) {
  reader.hidden = false;
  reader.replaceChildren(el('p', label, 'report-type'), el('h2', title));
}

function focusReader() {
  reader.focus();
  reader.scrollIntoView({block: 'start'});
}

function book(report) {
  openReader(report.title, '网文拆解 · 样例报告');
  const {result, pages, format} = report;
  reader.append(el('p', result.summary, 'summary'), el('p', result.genre));
  if (result.graph?.nodes.length) {
    reader.append(el('h3', '人物关系图'), characterFigure(result.graph, format));
  }
  const source = el('section', undefined, 'source');
  source.hidden = true;
  source.tabIndex = -1;
  for (const [key, label] of [['plot','故事逻辑'], ['relations','人物关系'], ['characters','人物'], ['world','设定与世界观']]) {
    if (!result[key]?.length) continue;
    reader.append(el('h3', label));
    for (const item of result[key]) {
      const card = el('div', undefined, 'finding');
      card.append(el('h4', item.name || item.from + ' → ' + item.to), el('p', item.detail));
      if (item.verified && pages[item.page - 1]) {
        const location = format === 'pdf' ? '第 ' + item.page + ' 页' : '片段 ' + item.page;
        const button = el('button', '查看原文 · ' + location, 'evidence');
        button.type = 'button';
        button.onclick = () => {
          source.replaceChildren(el('h3', location + ' · 原文'), el('blockquote', item.quote), el('p', pages[item.page - 1]));
          source.hidden = false;
          source.focus();
          source.scrollIntoView({block: 'nearest'});
        };
        card.append(el('blockquote', item.quote), button);
        const anchor = el('div');
        button.addEventListener('click', () => anchor.append(source), {capture: true});
        card.append(anchor);
      } else {
        card.append(el('p', '原文引文未核对通过。', 'notice'));
      }
      reader.append(card);
    }
  }
  if (result.gaps.length) {
    const list = el('ul');
    for (const gap of result.gaps) list.append(el('li', gap));
    reader.append(el('h3', '材料缺口'), list);
  }
  const download = el('button', '下载 Markdown 报告');
  download.type = 'button';
  download.onclick = () => {
    const url = URL.createObjectURL(new Blob([report.markdown], {type: 'text/markdown;charset=utf-8'}));
    const link = el('a');
    link.href = url;
    link.download = report.title.replace(/\.[^.]+$/, '') + '.md';
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  reader.append(download);
}

function video() {
  openReader('用折线图看每周订单变化', '视频拆解 · 自编演示');
  reader.append(el('p', '按周排列订单量，用折线看方向和幅度。第二周从 10 单升到 18 单，第三周回落到 13 单，仍高于第一周。只有三周数据，后续趋势需要更多周记录。'),
    plotFigure({kind:'line', title:'三周订单量', unit:'单', values:[
      {label:'第一周', value:10}, {label:'第二周', value:18}, {label:'第三周', value:13}
    ], reading:'先读横轴的周次，再比较相邻点的高度。', origin:'example'}));
}

function agent() {
  openReader('阅读一个文档整理 Agent', 'Agent 拆解 · 自编伪代码样例');
  reader.append(el('p', '这个例子接收一段原文和一项整理要求，输出带引文的结论。下表对应伪代码里的三个步骤。'),
    table({title:'执行路径', columns:['步骤','行为','限制'], rows:[
      ['读取', '读取用户选定的文档', '范围限于已选文档'],
      ['提炼', '整理要点并附上原文短引', '引文需要能在输入中找到'],
      ['结束', '输出核对后的报告', '输出一次后停止']
    ]}),
    el('pre', 'text = read_selected_document()\nnotes = summarize_with_quotes(text)\nreturn verify_quotes(notes, text)'),
    el('p', '复核方法：任选一条引文，确认它出现在原文中，并检查引文能否支持结论。样例展示阅读方法，伪代码未执行。'));
}

const examples = {archive: async () => {
  const response = await fetch('./archive.json');
  if (!response.ok) throw new Error();
  book(await response.json());
}, video, agent};

for (const button of document.querySelectorAll('[data-sample]')) {
  button.onclick = async () => {
    try {
      await examples[button.dataset.sample]();
    } catch {
      openReader('样例暂时无法打开', '演示报告');
      reader.append(el('p', '请刷新页面后重试。'));
    }
    focusReader();
  };
}
