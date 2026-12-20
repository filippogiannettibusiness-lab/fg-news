"""One to three fresh stories from FG News. No model or article downloads."""
from datetime import timedelta
import json
import re
from zoneinfo import ZoneInfo

from refresh import FEEDS, SENSITIVE, canonical, identifier, timestamp
from social.prepare import identity
from social.render import AQUA, CREAM, GOLD, GREY, INK, RED, Canvas, export, fonts, tools
from social.newsroom import CREDITS, ROUTINE, copy_for, draw_photo, priority, select_photo, topic

HOME = 'https://filippogiannettibusiness-lab.github.io/fg-news/'
ROME = ZoneInfo('Europe/Rome')
UNSAFE = re.compile(r'https?://|www\.|[\x00-\x1f#@\u202a-\u202e\u2066-\u2069]|\b(?:live|today)\b', re.I)


def suitable(row, now):
    try:
        source, url, title = row['source'], row['url'], row['title']
        summary = row['summary']
        if not (10 <= len(title) <= 144 and len(summary) <= 300 and len(url) <= 520):
            return False
        if row['desk'] != FEEDS[source][0] or canonical(source, url) != url:
            return False
        age = now - timestamp(row['at'])
        text = title + ' ' + summary
        return (timedelta(0) <= age <= timedelta(hours=24)
                and not (SENSITIVE.search(text) or UNSAFE.search(text))
                and all(ord(ch) in fonts.getFont('Serif').face.charWidths for ch in text)
                and max(fonts.stringWidth(w, 'Serif', 44) for w in text.split()) <= 940)
    except (KeyError, ValueError, TypeError, AttributeError, IndexError, OverflowError):
        return False


def select(rows, now, seen=(), *, allow_short=False):
    """Prioritise consequential stories and avoid repeating a desk or topic."""
    pool = sorted((r for r in rows if suitable(r, now) and not ROUTINE.search(r["title"])),
                  key=lambda r: (priority(r, now), timestamp(r['at'])), reverse=True)
    used, titles, desks = set(seen), set(), set()
    selected, topics = [], set()
    for diversify in (2, 1, 0):
        for row in pool:
            key, label = identity(row['url']), identifier(row['title'])
            if key in used or label in titles or (diversify and row['desk'] in desks):
                continue
            if diversify == 2 and topic(row) in topics:
                continue
            used.add(key)
            titles.add(label)
            desks.add(row['desk'])
            topics.add(topic(row))
            selected.append(row)
            if len(selected) == 3:
                return selected
    return selected if allow_short else []


def fit(line, text, top, bottom, face, maximum, minimum, color):
    """Fit the complete headline, avoiding text loss or a clipped last line."""
    for size in range(maximum, minimum - 1, -1):
        lines = []
        for word in text.split():
            if lines and fonts.stringWidth(lines[-1] + ' ' + word, face, size) <= 940:
                lines[-1] += ' ' + word
            else:
                lines.append(word)
        step = round(1.13 * size)
        if len(lines) * step <= bottom - top and all(
                fonts.stringWidth(t, face, size) <= 940 for t in lines):
            for i, t in enumerate(lines):
                line(t, 68, top + round(size * .84) + i * step, size, face, color)
            return top + step * len(lines)
    raise ValueError('Unsafe layout')


def compose(rows, folder, issue):
    if not 1 <= len(rows) <= 3:
        raise ValueError('A briefing needs one to three items')
    folder.mkdir(parents=True, exist_ok=True)
    period = 'Morning' if issue.hour < 12 else 'Midday' if issue.hour < 16 else 'Evening'
    title = 'FG News · ' + issue.strftime('%d %b %Y') + ' · ' + period + ' briefing'
    target = folder / 'LinkedIn.pdf'
    c = Canvas(str(target), pagesize=(540, 675))
    c.setTitle(title)
    c.setAuthor('FG News')
    alt, instagram, linkedin, used = [], [], [], set()
    for i, row in enumerate(rows, 1):
        head, line, box, _ = tools(c, row)
        local = timestamp(row['at']).astimezone(ROME)
        source = row['source']
        headline, context, label = copy_for(row)
        key = select_photo(row, used)
        author, subject = CREDITS[key]
        dark = i == 2
        fg, accent, body = (CREAM, GOLD, AQUA) if dark else (INK, RED, GREY)
        head(i, dark, label, total=len(rows))
        draw_photo(c, key, 141, 488)
        line('Illustrative photo   /   ' + author + '   /   Unsplash', 68, 672, 27, 'Body', body)
        box(68, 710, 65, 8, accent)
        line('0' + str(i) + '    ' + period.upper() + ' BRIEFING',
             156, 727, 30, 'Bold', accent)
        show = bool(context) and len(context) <= 187 and len(headline) <= 105
        top = fit(line, headline, 765, 1000 if show else 1190,
                  'Serif', 88 if show else 99, 41, fg)
        if show:
            try:
                fit(line, context, top + 23, 1196, 'Body', 43, 30, body)
            except ValueError:
                # The full source remains linked even if a long word will not fit.
                pass
        c.showPage()
        alt.append(f"{label}. {headline} {context} — {source}, {local:%d %b %Y}. Photo: {subject}.")
        detail = ('\n' + context) if context else ''
        instagram.append(f"{headline}{detail}\n{source} · {local:%d %b}")
        linkedin.append(f"{headline}{detail}\n{source} · {row['url']}")
    export(c, target, folder)
    instagram.append('FG News   /   ' + issue.strftime('%d %b %Y') + '  ·  @fgnews24')
    linkedin.append('More from FG News\n' + HOME)
    for service, parts in [('instagram', instagram), ('linkedin', linkedin)]:
        cap = 2100 if service == 'instagram' else 2800
        # Always keep each primary source. Shorten supporting copy first.
        for j in reversed(range(len(rows))):
            if len('\n\n'.join(parts)) <= cap:
                break
            parts[j] = parts[j].split('\n')[0] + '\n' + parts[j].split('\n')[-1]
        caption = '\n\n'.join(parts)
        if len(caption) > cap:
            raise ValueError('Caption too long')
        (folder / f'{service}.txt').write_text(caption + '\n')
    for name, value in [('sources', rows), ('alt', alt)]:
        (folder / f'{name}.json').write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    return title
