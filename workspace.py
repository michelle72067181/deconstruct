"""One local workspace over independently extracted processing modules."""
from datetime import datetime, timezone
from pathlib import Path
from contextlib import closing, contextmanager
import sqlite3
from uuid import uuid4

from processors.video import store as video
from processors.books import BookReports
from processors.project_reports import Reports
from report_formats import video_markdown


class Workspace:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.video = video
        video.DATA = self.root/'video'
        video.setup()
        self.books = BookReports(self.root)
        self.agents = Reports(self.root)
        with self.catalog() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS collections(
                    id TEXT PRIMARY KEY, kind TEXT NOT NULL, parent TEXT NOT NULL,
                    name TEXT NOT NULL, UNIQUE(kind, parent, name COLLATE NOCASE));
                CREATE TABLE IF NOT EXISTS placements(
                    kind TEXT NOT NULL, report TEXT NOT NULL, collection TEXT NOT NULL,
                    PRIMARY KEY(kind, report));
            """)

    @contextmanager
    def catalog(self):
        with closing(sqlite3.connect(self.root/'collections.sqlite3')) as conn, conn:
            conn.row_factory = sqlite3.Row
            yield conn

    def collections(self):
        with self.catalog() as conn:
            return [dict(row) for row in conn.execute('SELECT * FROM collections ORDER BY rowid')]

    def create_collection(self, kind, data):
        name, parent = data.get('name'), data.get('parent', '')
        if kind not in ('video', 'book', 'agent') or not isinstance(parent, str):
            raise ValueError('请选择有效的板块和分区。')
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 60:
            raise ValueError('请输入 1–60 个字符的名称。')
        item = dict(id=uuid4().hex, kind=kind, parent=parent, name=name.strip())
        with self.catalog() as conn:
            if parent and not conn.execute(
                "SELECT 1 FROM collections WHERE id=? AND kind=? AND parent=''", (parent, kind)
            ).fetchone():
                raise ValueError('请先选择本板块的分区。')
            try:
                conn.execute('INSERT INTO collections VALUES(:id,:kind,:parent,:name)', item)
            except sqlite3.IntegrityError as error:
                raise ValueError('当前位置已存在同名分区或文件夹。') from error
        return item

    def place_report(self, kind, key, destination):
        if not isinstance(destination, str):
            raise ValueError('请选择有效的存放位置。')
        self.get(kind, key)
        with self.catalog() as conn:
            if destination and not conn.execute(
                'SELECT 1 FROM collections WHERE id=? AND kind=?', (destination, kind)
            ).fetchone():
                raise ValueError('请选择本板块内的存放位置。')
            if destination:
                conn.execute('INSERT OR REPLACE INTO placements VALUES(?,?,?)', (kind, key, destination))
            else:
                conn.execute('DELETE FROM placements WHERE kind=? AND report=?', (kind, key))

    def list(self):
        with video.db() as conn:
            rows = conn.execute('SELECT id,title,url,state,message,created FROM notes ORDER BY created DESC').fetchall()
        items = [dict(id=row['id'],kind='video',title=row['title'],source=row['url'],
                      status={'ready':'completed','working':'generating','error':'failed'}.get(row['state'],row['state']),
                      message=row['message'],created_at=datetime.fromtimestamp(row['created'],timezone.utc).isoformat()) for row in rows]
        items += [dict(row,kind='book') for row in self.books.list()]
        items += [dict(row,kind='agent',title=row.get('title') or row.get('repo','源码报告')) for row in self.agents.list()]
        with self.catalog() as conn:
            locations = {(row['kind'], row['report']): row['collection']
                         for row in conn.execute('SELECT * FROM placements')}
        for item in items:
            item['collection'] = locations.get((item['kind'], item['id']), '')
        return sorted(items,key=lambda row:row.get('created_at',''),reverse=True)

    def get(self, kind, key):
        if kind == 'video':
            item = video.public(key)
            item['kind'] = kind
            item['status'] = {'ready':'completed','working':'generating','error':'failed'}.get(item['state'],item['state'])
            item['markdown'] = video_markdown(item) if item['state']=='ready' else ''
            return item
        if kind == 'book':
            return dict(self.books.get(key),kind=kind)
        if kind == 'agent':
            item = self.agents.get(key)
            return dict(item,kind=kind,title=item.get('title') or item.get('repo','源码报告'))
        raise ValueError('请选择视频、网文或Agent报告。')

    def start(self, kind, data):
        if kind == 'video':
            return {'kind':kind,'id':video.create(data)}
        if kind == 'agent':
            return dict(self.agents.start(data.get('url')),kind=kind)
        raise ValueError('请选择有效的拆解类型。')
