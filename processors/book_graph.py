"""Build the character network from page-located evidence, not model-supplied counts."""
from collections import Counter
from itertools import combinations


def network(result, pages, cast=None, scenes=None):
    compact = [''.join(page.split()) for page in pages]
    subjects = {}
    for item in cast or []:
        subjects.setdefault(item['name'], item['category'])
    for item in result.get('characters', []):
        subjects.setdefault(item['name'], '')
    for item in result.get('relations', []):
        for name in (item['from'], item['to']):
            subjects.setdefault(name, '')
    subjects.pop('', None)

    def first_position(name):
        token = ''.join(name.split())
        for page, text in enumerate(compact):
            if token and (offset := text.find(token)) >= 0:
                return page, offset
        return len(compact), 0

    nodes = []
    for name in sorted(subjects, key=first_position):
        page, _ = first_position(name)
        nodes.append(dict(name=name, category=subjects[name] or '类别未确认',
                          page=page+1 if page < len(compact) else None))

    weights = Counter()
    evidence = {}
    for scene in scenes or []:
        page = scene['page']
        anchor = ''.join(scene['quote'].split())
        if not 1 <= page <= len(compact) or not 10 <= len(anchor) <= 220:
            continue
        offset = compact[page-1].find(anchor)
        if offset < 0 or compact[page-1].find(anchor, offset+1) >= 0:
            continue
        names = {name for name in scene['people'] if name in subjects and ''.join(name.split()) in anchor}
        for pair in combinations(sorted(names), 2):
            intervals = evidence.setdefault((pair, page), [])
            intervals.append((offset, offset+len(anchor)))
    for (pair, _), intervals in evidence.items():
        end = -1
        for start, stop in sorted(intervals):
            if start >= end:
                weights[pair] += 1
            end = max(end, stop)

    known = {tuple(sorted((item['from'],item['to']))) for item in result.get('relations', [])
             if item.get('verified') and item['from'] != item['to'] and item['from'] in subjects and item['to'] in subjects}
    edges = [dict(source=a,target=b,count=weights.get((a,b))) for a,b in sorted(known | weights.keys())]
    return dict(nodes=nodes, edges=edges)
