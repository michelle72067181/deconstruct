"""Extracted video processing and storage; no legacy HTTP application."""
import json
import os
import sqlite3
import tempfile
import time
import uuid
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from . import engine, source, sample
ROOT = Path(__file__).resolve().parent
DATA = ROOT.parents[1]/"data"/"video"
pool = ThreadPoolExecutor(max_workers=1)
CATEGORIES = ("study", "daily", "other", "uncategorized")
BUILTIN_SECTIONS = tuple(zip(CATEGORIES,("学习","日常","其他","未分类")))
INBOX = "uncategorized"
SAMPLE_ID = "cb0a1287e8874dabae4f32b0e4bca972"

def pack(value):
    return json.dumps(value, ensure_ascii=False)

@contextmanager
def db():
    conn = sqlite3.connect(DATA/"notebooks.sqlite3", timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()

def setup():
    DATA.mkdir(parents=True, exist_ok=True)
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS notes(id TEXT PRIMARY KEY, url TEXT, title TEXT, created INTEGER,
          state TEXT, message TEXT, raw TEXT, source TEXT, quiz TEXT, domain TEXT DEFAULT '',
          profile TEXT, chapters TEXT DEFAULT '[]', finished INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS domains(domain TEXT PRIMARY KEY, assessment TEXT);
        CREATE TABLE IF NOT EXISTS terms(domain TEXT, word TEXT, meaning TEXT, level TEXT,
          PRIMARY KEY(domain,word));
        CREATE TABLE IF NOT EXISTS folders(id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE);
        CREATE TABLE IF NOT EXISTS sections(id TEXT PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE);
        """)
        # Older releases kept one folder list shared by every category.
        c.execute("PRAGMA foreign_keys=OFF")
        c.execute("PRAGMA legacy_alter_table=ON")
        c.execute("BEGIN IMMEDIATE")
        c.executemany("INSERT OR IGNORE INTO sections VALUES(?,?)", BUILTIN_SECTIONS)
        columns = {r[1] for r in c.execute("PRAGMA table_info(notes)")}
        for field, definition in (("edition", "INTEGER NOT NULL DEFAULT 0"), ("parent_id", "TEXT")):
            if field not in columns:
                c.execute(f"ALTER TABLE notes ADD COLUMN {field} {definition}")
        if "allow_frames" not in columns:
            c.execute("ALTER TABLE notes ADD COLUMN allow_frames INTEGER NOT NULL DEFAULT 0")
        if "category" not in columns:
            c.execute("ALTER TABLE notes ADD COLUMN category TEXT NOT NULL DEFAULT 'uncategorized'")
        if "folder_id" not in columns:
            c.execute("ALTER TABLE notes ADD COLUMN folder_id INTEGER REFERENCES folders(id)")
        if "section_id" not in columns:
            c.execute("ALTER TABLE notes ADD COLUMN section_id TEXT REFERENCES sections(id)")
            c.execute("UPDATE notes SET section_id=category WHERE category IN (SELECT id FROM sections)")
            c.execute("UPDATE notes SET section_id=? WHERE section_id IS NULL", (INBOX,))
        if "section_id" not in {r[1] for r in c.execute("PRAGMA table_info(folders)")}:
            migrate_folders(c)
            if c.execute("PRAGMA foreign_key_check").fetchone():
                raise sqlite3.IntegrityError("分区迁移后的目录引用不完整。")
        c.execute("UPDATE notes SET state='error',message='上次处理已中断，点击重试可继续。' WHERE state='working'")
        c.execute("UPDATE notes SET state='ready',message='预置选读' WHERE state='quiz' AND id=?", (SAMPLE_ID,))
        c.execute("UPDATE notes SET state='error',message='此前的笔记等待生成，点击重试可直接生成。' WHERE state='quiz'")

def migrate_folders(c):
    c.execute("ALTER TABLE folders RENAME TO legacy_folders")
    c.execute("""CREATE TABLE folders(
        id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE,
        section_id TEXT NOT NULL REFERENCES sections(id), UNIQUE(section_id,name))""")
    shared = []
    for folder in c.execute("SELECT id,name FROM legacy_folders ORDER BY id").fetchall():
        destinations = [row[0] for row in c.execute(
            "SELECT DISTINCT section_id FROM notes WHERE folder_id=? ORDER BY section_id", (folder["id"],)
        )] or [INBOX]
        c.execute("INSERT INTO folders VALUES(?,?,?)", (folder["id"],folder["name"],destinations[0]))
        shared.extend((folder,section_id) for section_id in destinations[1:])
    for folder, section_id in shared:
        new_id = c.execute("INSERT INTO folders(name,section_id) VALUES(?,?)", (folder["name"],section_id)).lastrowid
        c.execute("UPDATE notes SET folder_id=? WHERE folder_id=? AND section_id=?", (new_id,folder["id"],section_id))
    c.execute("DROP TABLE legacy_folders")

def note(c, key):
    row = c.execute("SELECT * FROM notes WHERE id=?", (key,)).fetchone()
    if row is None:
        raise ValueError("找不到这份笔记。")
    return row

def update(key, **values):
    with db() as c:
        c.execute("UPDATE notes SET "+",".join(k+"=?" for k in values)+" WHERE id=?", [*values.values(),key])

def term_scope(item):
    return item["domain"] or "video:" + item["url"]

def profile(c, item):
    scope = term_scope(item)
    saved = json.loads(item["profile"] or "{}") or {}
    row = c.execute("SELECT assessment FROM domains WHERE domain=?", (scope,)).fetchone()
    words = c.execute("SELECT word,meaning,level FROM terms WHERE domain=? ORDER BY rowid", (scope,)).fetchall()
    return {"assessment":saved.get("assessment", json.loads(row[0]) if row else []),
            "terms":[dict(r) for r in words]}

def work(key):
    try:
        with db() as c:
            item = dict(note(c,key))
        if item["source"]:
            material = json.loads(item["source"])
        else:
            update(key,message="正在读取 B 站字幕")
            with db() as c:
                cached = c.execute("SELECT source FROM notes WHERE url=? AND id<>? AND source IS NOT NULL ORDER BY created DESC",
                                   (item["url"],key)).fetchone() if not item["raw"].strip() else None
            material = json.loads(cached[0]) if cached and json.loads(cached[0]).get('rows') else None
            if not material:
                material = source.fetch(item["url"],item["raw"],DATA,lambda msg:update(key,message=msg))
            update(key,source=pack(material),url=material["url"],title=material["title"],raw="")
            item["url"] = material["url"]
        with db() as c:
            learner = profile(c,item)
        if item["edition"] >= 2:
            if sum(len(row[1]) for row in material["rows"]) > 160_000:
                raise ValueError("本章字幕超过当前整章处理容量，未截断内容，原笔记仍保留。")
            groups = [[[idx, round(sec,1), text] for idx, (sec,text) in enumerate(material["rows"])]]
        else:
            groups = list(engine.chunks(material["rows"]))
        sections = json.loads(item["chapters"])
        video = source.FrameReader(material) if item["allow_frames"] else None
        for i in range(item["finished"],len(groups)):
            update(key,message="正在将完整视频整理为教材，保留知识点、补足解释与演示" if item["edition"] >= 2
                   else f"Codex 正在整理第 {i+1}/{len(groups)} 段讲解与演示")
            with tempfile.TemporaryDirectory() as tmp:
                images = video.read(groups[i],tmp) if video else []
                sections.extend(engine.write_section(material,groups[i],learner,images,category=item["category"],
                                                     textbook_mode=item["edition"] >= 2))
            update(key,chapters=pack(sections),finished=i+1)
        update(key,state="ready",message="教材已生成" if item["edition"] >= 2 else "已生成")
    except Exception as exc:
        message = (str(exc)[:550] if isinstance(exc,ValueError) else "处理未完成，请检查网络和本机依赖后重试。")
        update(key,state="error",message=message)

def create(data):
    url = source.share_link(data["url"])
    raw = data.get("subtitle","")
    if not isinstance(raw,str) or len(raw)>1_000_000:
        raise ValueError("字幕过大，请按分 P 导入。")
    if raw.strip():
        source.captions(raw)
    key = uuid.uuid4().hex
    category = data.get("category","study")
    if category not in CATEGORIES:
        raise ValueError("请选择有效的生成类型。")
    with db() as c:
        section_id, folder_id = placement(c, data, default=INBOX)
        c.execute("""INSERT INTO notes(id,url,title,created,state,message,raw,allow_frames,category,section_id,folder_id)
                     VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                  (key,url,"正在读取视频",int(time.time()),"working","已加入队列",raw,
                   data.get("allowFrames") is True,category,section_id,folder_id))
        c.execute("UPDATE notes SET edition=2 WHERE id=?", (key,))
    pool.submit(work,key)
    return key

def validate_section(c, section_id):
    if not isinstance(section_id,str) or not c.execute("SELECT 1 FROM sections WHERE id=?", (section_id,)).fetchone():
        raise ValueError("找不到该分区。")

def placement(c, data, default=None):
    section_id, folder_id = data.get("sectionId",default), data.get("folderId")
    validate_section(c, section_id)
    if folder_id is not None and (type(folder_id) is not int or not 0 < folder_id < 2**63 or
                                  not c.execute("SELECT 1 FROM folders WHERE id=? AND section_id=?",
                                                (folder_id,section_id)).fetchone()):
        raise ValueError("所选文件夹不在这个分区。")
    return section_id, folder_id

def collection_name(name, label):
    if not isinstance(name,str) or not 1 <= len(name.strip()) <= 60:
        raise ValueError(f"请输入 1–60 字的{label}名。")
    return name.strip()

def create_section(name):
    name = collection_name(name,"分区")
    key = uuid.uuid4().hex
    with db() as c:
        cursor = c.execute("INSERT INTO sections VALUES(?,?) ON CONFLICT(name) DO NOTHING", (key,name))
        if not cursor.rowcount:
            raise ValueError("已存在同名分区。")
    return {"id":key,"name":name}

def create_folder(name, section_id):
    name = collection_name(name,"文件夹")
    with db() as c:
        validate_section(c, section_id)
        cursor = c.execute("""INSERT INTO folders(name,section_id) VALUES(?,?)
                            ON CONFLICT(section_id,name) DO NOTHING""", (name,section_id))
        if not cursor.rowcount:
            raise ValueError("该分区已存在同名文件夹。")
        return {"id":cursor.lastrowid,"name":name,"section_id":section_id}

def organize(key, data):
    with db() as c:
        section_id, folder_id = placement(c, data)
        if c.execute("UPDATE notes SET section_id=?,folder_id=? WHERE id=?", (section_id,folder_id,key)).rowcount != 1:
            raise ValueError("找不到这份笔记。")

def open_sample():
    # Keep one reusable copy of the prepared excerpt, including its user's annotations.
    key = SAMPLE_ID
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM notes WHERE id=?",(key,)).fetchone():
            return key
        material = {"rows":[],"origin":"取自真实视频转写 · 预置三节选读","title":sample.TITLE,"url":sample.URL}
        c.execute("""INSERT INTO notes(id,url,title,created,state,message,raw,source,domain,chapters,category,section_id)
                     VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (key,sample.URL,sample.TITLE,int(time.time()),"ready","预置选读","",
                   pack(material),sample.DOMAIN,pack(sample.SECTIONS),"study","study"))
    return key

def revise(key):
    """Create a new edition; retain the source notebook and shared annotations."""
    revised = uuid.uuid4().hex
    with db() as c:
        original = note(c,key)
        if original["state"] != "ready":
            raise ValueError("请等待当前笔记完成后再整理教材。")
        material = json.loads(original["source"] or "{}")
        if not material.get("rows"):
            raise ValueError("这份选读没有完整字幕，请使用原视频链接生成教材。")
        title = original["title"].removesuffix(" · 教材版") + " · 教材版"
        c.execute("""INSERT INTO notes(id,url,title,created,state,message,raw,source,domain,profile,
                     allow_frames,category,section_id,folder_id,edition,parent_id)
                     VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (revised,original["url"],title,int(time.time()),"working","已加入教材整理队列","",
                   original["source"],original["domain"],original["profile"],original["allow_frames"],
                   original["category"],original["section_id"],original["folder_id"],2,key))
    pool.submit(work,revised)
    return revised


def retry(key):
    with db() as c:
        if c.execute("UPDATE notes SET state='working',message='已加入队列' WHERE id=? AND state='error'",(key,)).rowcount!=1:
            raise ValueError("当前任务无法重复启动。")
    pool.submit(work,key)

def term(key, data):
    word, meaning, level = [data[k] for k in ("word","meaning","level")]
    if not isinstance(word,str) or not word.strip() or len(word)>100 or not isinstance(meaning,str) or len(meaning)>2500 or level not in ("familiar","learning","marked"):
        raise ValueError("请选择 1–100 字的术语，释义最多 2500 字。")
    with db() as c:
        item = note(c,key)
        if item["state"]!="ready":
            raise ValueError("笔记完成后可保存标记。")
        c.execute("INSERT INTO terms VALUES(?,?,?,?) ON CONFLICT(domain,word) DO UPDATE SET meaning=excluded.meaning,level=excluded.level",
                  (term_scope(item),word.strip(),meaning.strip(),level))

def public(key):
    with db() as c:
        row = note(c,key)
        value = {k:row[k] for k in ("id","state","title","url","domain","message","category","section_id","folder_id","edition","parent_id")}
        if row["state"]=="ready":
            learner = profile(c,row)
            value.update(sections=json.loads(row["chapters"]),origin=json.loads(row["source"])["origin"],
                         assessment=learner.get("assessment",[]),
                         terms=learner["terms"])
    return value
