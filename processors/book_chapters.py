"""Locate numbered chapters in extracted text and keep chapter usage auditable."""
import re


CHAPTERS_PER_RUN = 3
TOKENS_PER_RUN = 60_000
_HEADING = re.compile(r'(?m)^[ \t　]*(第([零〇一二三四五六七八九十百两兩0-9]{1,12})[回章](?:[ \t　]+[^\n]+)?)[ \t　]*$')
_DIGITS = {character: number for number, character in enumerate('零一二三四五六七八九')}
_DIGITS.update({'〇': 0, '两': 2, '兩': 2})


def _number(text):
    if text.isascii():
        return int(text)
    if any(character.isascii() for character in text):
        return 0
    if '十' not in text and '百' not in text:
        return int(''.join(str(_DIGITS[character]) for character in text))
    total = pending = 0
    for character in text:
        if character in ('十', '百'):
            total += (pending or 1) * (10 if character == '十' else 100)
            pending = 0
        else:
            pending = _DIGITS[character]
    return total + pending


def chapter_index(pages):
    matches = [(page, match.start(), match[1].strip(), _number(match[2]))
               for page, text in enumerate(pages, 1) for match in _HEADING.finditer(text)]
    if len(matches) < 2 or [match[3] for match in matches] != list(range(1, len(matches) + 1)):
        return []
    ends = [(page, offset) for page, offset, _, _ in matches[1:]] + [(len(pages) + 1, 0)]
    return [dict(number=number, title=title, start=[page, offset], end=list(end))
            for (page, offset, title, number), end in zip(matches, ends)]


def chapter_text(pages, chapter, location):
    first, start = chapter['start']
    last, stop = chapter['end']
    parts = []
    for number in range(first, min(last, len(pages)) + 1):
        text = pages[number - 1][start if number == first else 0:stop if number == last else None].strip()
        if text:
            parts.append(f'[{location(number)}]\n{text}')
    return '\n\n'.join(parts)


def recorded_usage(raw):
    fields = ('input_tokens', 'output_tokens', 'cached_input_tokens')
    result = {key: raw[key] for key in fields if type(raw.get(key)) is int and raw[key] >= 0}
    return result if {'input_tokens', 'output_tokens'} <= result.keys() else None


def usage_summary(attempts):
    reported = [attempt['usage'] for attempt in attempts if attempt.get('usage') is not None]
    return dict(attempts=len(attempts), reported=len(reported),
                input_tokens=sum(value['input_tokens'] for value in reported) if reported else None,
                output_tokens=sum(value['output_tokens'] for value in reported) if reported else None)
