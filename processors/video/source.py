"""Bilibili links, timestamped captions and local speech recognition."""
import html
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
SPEECH_APP = Path(os.environ.get("DECONSTRUCT_SPEECH_HOME", ROOT.parents[1] / "data" / "speech-cache"))
BV = r"BV[0-9A-Za-z]{10}"
STAMP = r"(?:(\d+):)?(\d{1,2}):(\d{2})(?:[.,](\d{1,3}))?"

def share_link(text):
    if not isinstance(text, str) or len(text) > 16000:
        raise ValueError("请粘贴一条 B 站分享。")
    # Work on one whitespace-delimited URL. Ignore the human-readable share title.
    urls = re.findall(r"https?://[^\s\u3000【】，。；！？「」<>\x22]+", text, re.I)
    links = set()
    for url in urls:
        try:
            links.add(normalize(url.rstrip(").,;!）】")))
        except ValueError:
            continue
    if len(links) != 1:
        raise ValueError("请每次粘贴一条包含 B 站视频详情页或 b23.tv 短链的分享。")
    return links.pop()

def normalize(url):
    parsed = urlsplit(url.strip())
    if parsed.scheme not in ("http", "https") or parsed.username or parsed.password or parsed.port:
        raise ValueError("请粘贴完整的 B 站视频链接。")
    if parsed.hostname == "b23.tv" and re.fullmatch(r"/[A-Za-z0-9]+/?", parsed.path):
        return "https://b23.tv" + parsed.path
    match = re.fullmatch(r"/video/(" + BV + r"|av[0-9]+)/?", parsed.path, re.I)
    if parsed.hostname not in ("www.bilibili.com", "m.bilibili.com", "bilibili.com") or not match:
        raise ValueError("支持 B 站视频详情页和 b23.tv 分享短链。")
    page = parse_qs(parsed.query).get("p", ["1"])[0]
    if not re.fullmatch(r"[1-9]\d{0,4}", page):
        raise ValueError("分 P 编号无效。")
    return f"https://www.bilibili.com/video/{match[1]}/?p={page}"

def resolve_short(url):
    class BiliRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return super().redirect_request(req, fp, code, msg, headers, normalize(newurl))
    opener = urllib.request.build_opener(BiliRedirect)
    try:
        with opener.open(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as res:
            return normalize(res.url)
    except OSError as exc:
        if isinstance(getattr(exc, "reason", exc), socket.gaierror):
            raise ValueError("无法解析 B 站短链域名。请用浏览器打开短链，复制跳转后的视频详情页地址再试。") from None
        raise ValueError("未能展开 B 站短链。请粘贴浏览器跳转后的视频详情页地址。") from None

def seconds(stamp):
    match = re.fullmatch(STAMP, stamp)
    if not match:
        raise ValueError("字幕时间格式无效。")
    h, m, s, frac = match.groups()
    return int(h or 0)*3600 + int(m)*60 + int(s) + int((frac or "").ljust(3, "0"))/1000

def captions(raw):
    rows = []
    for block in re.split(r"\n\s*\n", raw.replace("\r", "").strip()):
        lines = block.splitlines()
        for i, line in enumerate(lines):
            if "-->" not in line:
                continue
            left, right = line.split("-->", 1)
            start, end = seconds(left.strip()), seconds(right.strip().split()[0])
            msg = html.unescape(re.sub(r"<[^>]{1,100}>", "", " ".join(lines[i+1:]))).strip()
            if msg and end > start:
                rows.append([start, msg])
            break
    if not rows:
        raise ValueError("未读到带时间码的字幕，请使用 SRT 或 VTT。")
    return sorted(rows, key=lambda row: row[0])

def run(args, timeout):
    result = subprocess.run(args, capture_output=True, encoding="utf-8", errors="replace",
                            timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        details = result.stderr.lower()
        if "failed to resolve" in details or "getaddrinfo failed" in details:
            raise ValueError("无法解析 B 站素材服务域名。请检查当前网络后重试，或在视频详情页链接下导入本地 SRT/VTT 字幕。")
        raise ValueError("公开视频素材获取失败，请检查网络、分 P 或使用本地字幕。")
    return result.stdout

def transcribe(audio, cache, update):
    deps = SPEECH_APP / ".deps"
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        if deps.is_dir():
            sys.path.insert(0, str(deps))
        try:
            from faster_whisper import WhisperModel
        except (ImportError, OSError) as error:
            raise ValueError("本机缺少兼容的 faster-whisper。请按 README 安装，或导入字幕。") from error
    update("正在用多语言 Whisper 转写，首次使用会下载模型")
    model = WhisperModel(os.environ.get("VIDEO_REPORT_WHISPER_MODEL", "base"), device="cpu",
                         compute_type="int8", download_root=str(cache / "models"))
    import numpy as np
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(audio), "-f", "f32le", "-ac", "1",
                          "-ar", "16000", "-"], capture_output=True, timeout=1200, check=True)
    segments, _ = model.transcribe(np.frombuffer(pcm.stdout, dtype=np.float32), beam_size=3)
    return [[s.start, s.text.strip()] for s in segments if s.text.strip()]

def fetch(url, subtitle, cache, update):
    if url.startswith("https://b23.tv/"):
        url = resolve_short(url)
    ident = urlsplit(url).path.split("/")[2]
    page = int(parse_qs(urlsplit(url).query)["p"][0])
    if subtitle.strip():
        return dict(url=url, title=f"{ident} · P{page}", origin="手动提供的字幕", rows=captions(subtitle))
    local = SPEECH_APP / "data" / "materials" / f"{ident}_p{page:02d}.json"
    if local.is_file():
        item = json.loads(local.read_text(encoding="utf-8"))
        if item.get("bvid") == ident and item.get("page") == page and item.get("status") == "ready":
            rows = [[s["start"], s["text"]] for s in item["segments"] if s["text"].strip()]
            if rows:
                return dict(url=url, title=item["title"], origin="本机已有的同分 P 字幕或转写", rows=rows)
    ytdlp = shutil.which("yt-dlp")
    if not ytdlp:
        raise ValueError("未找到 yt-dlp，请按 README 安装或手动提供字幕。")
    args = [ytdlp, "--ignore-config", "--no-plugin-dirs", "--no-cache-dir", "--encoding", "utf-8", "--no-warnings", "--socket-timeout", "15",
            "--retries", "1", "--playlist-items", str(page), "--no-playlist"]
    with tempfile.TemporaryDirectory() as tmp:
        meta = json.loads(run(args + ["-J", url], 120))
        if meta.get("entries"):
            meta = meta["entries"][0]
        title = meta.get("title") or ident
        tracks = {**(meta.get("automatic_captions") or {}), **(meta.get("subtitles") or {})}
        for lang in sorted(tracks, key=lambda k: (0 if "zh" in k else 1 if "en" in k else 2, k.startswith("ai-"))):
            for track in tracks[lang]:
                try:
                    if track.get("data"):
                        raw = track["data"]
                    else:
                        request = urllib.request.Request(track["url"], headers={"Referer": url, "User-Agent":"Mozilla/5.0"})
                        with urllib.request.urlopen(request, timeout=20) as res:
                            raw = res.read().decode("utf-8-sig")
                    if raw.lstrip().startswith("{"):
                        body = json.loads(raw).get("body", [])
                        rows = [[float(s["from"]), s["content"]] for s in body if s["content"].strip()]
                    else:
                        rows = captions(raw)
                    if rows:
                        return dict(url=url, title=title, origin=f"B 站字幕 · {lang}", rows=rows, online=True)
                except (ValueError, OSError, KeyError):
                    continue
        update("未取得可用字幕，正在提取本分 P 音频")
        output = Path(tmp) / "audio.%(ext)s"
        run(args + ["-f", "bestaudio/best", "-o", str(output), url], 1800)
        audio = next(Path(tmp).glob("audio.*"), None)
        if not audio:
            raise ValueError("没有取得本分 P 的音频。")
        rows = transcribe(audio, cache, update)
        if not rows:
            raise ValueError("没有识别到旁白，可提供带时间码的字幕。")
        return dict(url=url, title=title, origin="本机 Whisper 自动转写", rows=rows, online=True)

class FrameReader:
    """Seek in a public video stream; a missing visual must not block a transcript."""
    def __init__(self, material):
        self.url = material["url"] if material.get("online") else ""
        self.stream = ""

    def read(self, group, folder):
        if not self.url or not shutil.which("ffmpeg"):
            return []
        images = []
        try:
            if not self.stream:
                output = run(["yt-dlp","--ignore-config","--no-plugin-dirs","--no-cache-dir","--no-playlist","--socket-timeout","10",
                              "--retries","0","-f","bestvideo[height<=480]/bestvideo/best","-g",self.url],45)
                self.stream = next(line for line in output.splitlines() if line.startswith("https://"))
            for i in sorted({len(group)//6,len(group)//2,5*len(group)//6}):
                key, start, _ = group[i]
                target = Path(folder)/f"cue-{key}.jpg"
                run(["ffmpeg","-y","-loglevel","error","-user_agent","Mozilla/5.0","-referer",self.url,
                     "-rw_timeout","12000000","-ss",str(start),"-i",self.stream,
                     "-frames:v","1","-vf","scale=768:-2","-q:v","4",str(target)],28)
                if target.is_file() and target.stat().st_size:
                    images.append(target)
        except (OSError,ValueError,StopIteration,subprocess.TimeoutExpired):
            self.url = ""
        return images
