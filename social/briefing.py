"""A three-story edition, sourced strictly from FG News. No model or article downloads."""
from datetime import timedelta
import json
import re
from zoneinfo import ZoneInfo

from refresh import FEEDS, SENSITIVE, canonical, identifier, timestamp
from social.prepare import identity
from social.render import AQUA, CREAM, GOLD, GREY, INK, RED, Canvas, artwork, export, fonts, tools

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


def select(rows, now, seen=()):
    """Keep the freshest headlines and vary desks. No guesses for missing summaries."""
    pool = sorted((r for r in rows if suitable(r, now)),
                  key=lambda r: timestamp(r['at']), reverse=True)
    used, titles, desks = set(seen), set(), set()
    selected = []
    for diversify in (True, False):
        for row in pool:
            key, label = identity(row['url']), identifier(row['title'])
            if key in used or label in titles or (diversify and row['desk'] in desks):
                continue
            used.add(key)
            titles.add(label)
            desks.add(row['desk'])
            selected.append(row)
            if len(selected) == 3:
                return selected
    return []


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
            return
    raise ValueError('Unsafe layout')


def compose(rows, folder, issue):
    if len(rows) != 3:
        raise ValueError('A complete briefing needs three items')
    folder.mkdir(parents=True, exist_ok=True)
    title = 'FG News · ' + issue.strftime('%d %b %Y') + ' · ' + (
        'Morning briefing' if issue.hour < 12 else 'Evening briefing')
    target = folder / 'LinkedIn.pdf'
    c = Canvas(str(target), pagesize=(540, 675))
    c.setTitle(title)
    c.setAuthor('FG News')
    alt, instagram, linkedin = [], [title], [title]
    for i, row in enumerate(rows, 1):
        head, line, box, _ = tools(c, row)
        local = timestamp(row['at']).astimezone(ROME)
        when = local.strftime('%H:%M %Z')
        desk, headline, source = row['desk'], row['title'], row['source']
        summary = row['summary']
        if i == 1:
            head(i)
            c.drawImage(str(artwork(row, folder)), 0, 707, width=1080, height=463, mask='auto')
            line(title.rsplit(' · ', 1)[-1].upper(), 68, 725, 34, 'Bold', RED)
            more = len(headline) <= 68 and len({r['desk'] for r in rows}) == 3
            fit(line, headline, 775, 1095 if more else 1187, 'Serif', 104, 44, INK)
            if more:
                line('Also inside   /   ' + '   /   '.join(r['desk'] for r in rows[1:]),
                     68, 1160, 40, 'Body', GREY)
        else:
            dark = i == 2
            fg, accent, body = (CREAM, GOLD, AQUA) if dark else (INK, RED, GREY)
            head(i, dark, when)
            line(desk, 61, 442, 246, 'Serif', accent)
            box(68, 525, 944, 5, accent)
            show_summary = bool(summary) and len(summary) <= 175
            fit(line, headline, 588, 956 if show_summary else 1175, 'Serif', 97, 44, fg)
            if show_summary:
                fit(line, summary, 974, 1196, 'Body', 43, 29, body)
        c.showPage()
        alt.append(f"{desk}. {headline} {summary} — {source}, {local:%d %b %Y}, {when}")
        instagram.append(f"{desk} · {headline}\n{source}" +
                         (f"\n{summary}" if summary and summary != headline else ""))
        linkedin.append(f"{desk} · {headline}\n{source} · {row['url']}")
    export(c, target, folder)
    instagram.append('Full coverage at FG News.')
    linkedin.append('More from FG News\n' + HOME)
    for service, parts in [('instagram', instagram), ('linkedin', linkedin)]:
        caption = '\n\n'.join(parts)
        if len(caption) > (2100 if service == 'instagram' else 2800):
            raise ValueError('Caption too long')
        (folder / f'{service}.txt').write_text(caption + '\n')
    for name, value in [('sources', rows), ('alt', alt)]:
        (folder / f'{name}.json').write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    return title
