"""Read PDF, ebooks, Word and plain-text documents into comparable locations."""
import codecs
from io import BytesIO
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

import pymupdf

FORMATS = ('pdf', 'docx', 'epub', 'mobi', 'txt', 'md')


def _word_text(payload):
    try:
        with ZipFile(BytesIO(payload)) as document:
            member = document.getinfo('word/document.xml')
            if member.file_size > 32 * 1024 * 1024:
                raise ValueError('无法读取 Word：正文超过 32MB。')
            root = ElementTree.fromstring(document.read(member))
    except (BadZipFile, KeyError, RuntimeError, ElementTree.ParseError) as error:
        raise ValueError('无法读取 Word，请检查 DOCX 文件是否损坏或加密。') from error
    namespace = root.tag.split('}')[0]+'}'
    body = root.find(namespace+'body')
    if body is None:
        raise ValueError('无法读取 Word：没有找到正文。')
    return '\n'.join(''.join(t.text or '' for t in para.iter(namespace+'t'))
                     for para in body.iter(namespace+'p'))


def _plain_text(payload):
    encodings = ('utf-16',) if payload.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)) else ('utf-8-sig','gb18030')
    for encoding in encodings:
        try:
            text = payload.decode(encoding)
            if '\x00' not in text:
                return text
        except UnicodeError:
            pass
    raise ValueError('无法读取文本，请另存为 UTF-8 编码后重试。')


def _text_blocks(text):
    start = 0
    while start < len(text):
        end = min(start+5000, len(text))
        if end < len(text):
            boundary = text.rfind('\n', start+3500, end)
            if boundary >= 0:
                end = boundary+1
        block = text[start:end].strip()
        if block:
            yield block
        start = end


def read_document(payload, extension):
    if extension == 'docx':
        parts = list(_text_blocks(_word_text(payload)))
    elif extension in ('txt', 'md'):
        parts = list(_text_blocks(_plain_text(payload)))
    else:
        try:
            with pymupdf.open(stream=payload, filetype=extension) as doc:
                if doc.needs_pass:
                    raise ValueError('无法读取加密文件，请提供可直接打开的版本。')
                parts = [page.get_text().strip() for page in doc]
        except (RuntimeError, pymupdf.FileDataError) as error:
            raise ValueError(f'无法读取 {extension.upper()}，请检查文件是否损坏或受保护。') from error
    if not any(parts):
        if extension == 'pdf':
            raise ValueError('没有提取到文字。扫描版 PDF 请先做 OCR。')
        raise ValueError('没有提取到文字，请确认文件含可读正文，或另存为 TXT 后重试。')
    return parts
