"""Portable Markdown exports of the extracted video report structure."""
from urllib.parse import urlsplit, parse_qsl, urlencode, urlunsplit


def time_link(url, seconds):
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query))
    query['t'] = str(int(seconds))
    return urlunsplit((*parts[:3], urlencode(query), ''))


def table_markdown(table):
    def cell(value):
        return str(value).replace('|', '\\|').replace('\n', '<br>')
    return ['### '+table['title'], '', '| '+' | '.join(map(cell, table['columns']))+' |',
            '| '+' | '.join('---' for _ in table['columns'])+' |',
            *['| '+' | '.join(map(cell, row))+' |' for row in table['rows']], '']


def video_markdown(doc):
    lines = ['# '+doc['title'], '', '来源：'+doc['url'], '', doc.get('origin', ''), '']
    for section in doc['sections']:
        seconds = int(section['time'])
        stamp = f'{seconds//60}:{seconds%60:02d}'
        lines.extend(['## '+section['title'], '', f'[{stamp} 原视频]({time_link(doc["url"],seconds)})', '',
                      *[p+'\n' for p in section['paragraphs']]])
        for table in section.get('tables', []):
            lines.extend(table_markdown(table))
        for chart in section.get('charts', []):
            source = '视频字幕示例' if chart['origin']=='transcript' else '系统补充的教学示例'
            kind = {'tree':'树状图','line':'折线图','sankey':'桑基图','rose':'玫瑰图'}[chart['kind']]
            lines.extend(['### '+kind+' · '+chart['title'], '', '数据来源：'+source, '', chart['reading'], ''])
            if chart['kind']=='tree':
                columns, rows = ['节点','父节点'], [[v['label'],v['parent'] or '根节点'] for v in chart['values']]
            elif chart['kind']=='sankey':
                columns = ['来源','去向',chart['unit'] or '流量']
                rows = [[v['parent'],v['label'],v['value']] for v in chart['values']]
            else:
                columns, rows = ['类别',chart['unit'] or '数值'], [[v['label'],v['value']] for v in chart['values']]
            lines.extend(table_markdown(dict(title='绘图数据',columns=columns,rows=rows)))
        if section.get('supplements'):
            lines.extend(['### 系统补充', '', *[p+'\n' for p in section['supplements']]])
        for practice in section.get('practices', []):
            lines.extend(['### 实操 · '+practice['title'], '',
                          '数据：'+('字幕示例，未取得配套原始文件。' if practice['dataOrigin']=='transcript' else '系统补充的教学数据，非课程原始数据。'),
                          '', practice.get('dataDescription', ''), ''])
            dataset = practice.get('dataset', {})
            if dataset.get('columns'):
                lines.extend(table_markdown(dict(title='示例数据', **dataset)))
            lines.extend([f'{i+1}. {step}' for i, step in enumerate(practice.get('steps', []))])
            if practice.get('tool')=='sql' and dataset.get('columns'):
                quote=lambda value:"'"+str(value).replace("'","''")+"'"
                columns=['"'+name.replace('"','""')+'" '+('NUMERIC' if dataset.get('types',[])[i:i+1]==['number'] else 'TEXT') for i,name in enumerate(dataset['columns'])]
                setup=['CREATE TABLE data ('+', '.join(columns)+');',*['INSERT INTO data VALUES ('+', '.join(map(quote,row))+');' for row in dataset['rows']]]
                lines.extend(['','#### 准备示例数据','','```sql',*setup,'```',''])
            if practice.get('code'):
                lines.extend(['', '```'+practice['tool'], practice['code'], '```', ''])
            run = practice.get('execution', {})
            lines.extend(['#### '+('实际运行结果' if run.get('status')=='executed' else '尚未执行'), '',
                          run.get('message', '未在本机执行'), ''])
            if run.get('output'):
                lines.extend(['```text', run['output'], '```', ''])
            if practice.get('expected'):
                lines.extend(['#### 预期结果（非实测）', '', practice['expected'], ''])
        if section.get('frames'):
            lines.extend(['### '+section.get('demoTitle', '分步演示'), ''])
            lines.extend(f'{i+1}. {frame["caption"]}（'+ '、'.join(n['label'] for n in frame['nodes'])+'）'
                         for i, frame in enumerate(section['frames']))
    terms = {term['word']:term for s in doc['sections'] for term in s.get('terms', [])}
    terms.update({term['word']:term for term in doc.get('terms', [])})
    if terms:
        lines.extend(['', '## 术语与标记', ''])
        lines.extend('- **'+t['word']+'**：'+(t.get('meaning') or '待补释义') for t in terms.values() if t.get('level')!='familiar')
    return '\n'.join(lines)+'\n'
