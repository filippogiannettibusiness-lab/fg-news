"""Editorial selection and photo credits. No outbound requests or generated claims."""
import re
from hashlib import sha256
from pathlib import Path

from refresh import timestamp
from reportlab.lib.utils import ImageReader

PHOTOS = Path(__file__).parent / 'photos'
CREDITS = {
    'eu': ('Alexander Van Steenberge', 'EU flags outside a building'),
    'work': ('Olena Kholina', 'Two people reviewing paperwork'),
    'research': ('Leiada Krözjhen', 'A shelf of documents and books'),
    'money': ('Mediamodifier', 'A calculator and financial paperwork'),
    'tech': ('Taylor Vick', 'Server racks in a data centre'),
}

# These hand-edited leads are tied to the exact public release and expire
# automatically with the normal 24-hour story selection window.
EDITS = {
    'https://www.aljazeera.com/news/2026/12/20/cyberattack-hits-australias-home-affairs-department': (
        'Why did Australia take government forms offline?',
        'Reuters reports that Home Affairs disabled some forms and portals while investigating a cyberattack. The department said it took the sites offline as a precaution.',
        'Cybersecurity', 'tech', 34),
    'https://www.france24.com/en/europe/20261220-kharkiv-some-people-collective-raving-culture-war-ukraine': (
        'What keeps a dance floor open in wartime?',
        'In Kharkiv, Ukraine, the Some People collective keeps the city’s nightlife going under shelling. France 24 follows the people behind it.',
        'Europe', 'research', 33),
    'https://www.aljazeera.com/news/2026/12/20/pakistan-and-india-summon-diplomats-over-border-incident': (
        'India and Pakistan give conflicting accounts of border gunfire',
        'India says an armed man crossed the border and fired. Pakistan says he was unarmed and never crossed. Reuters could not independently verify the details.',
        'Diplomacy', 'work', 32),
    'https://www.ecb.europa.eu/press/pr/date/2026/html/ecb.pr261218~93a5f27344.en.html': (
        'Does a 2.7% wage figure mean a 2.7% raise?',
        'The ECB’s 2027 figure tracks negotiated pay. So far, those agreements cover 30.6% of employees in participating countries.',
        'Pay', 'work', 34),
    'https://news.mit.edu/2026/to-adapt-ai-model-to-small-device-keep-training-notes-concise-1217': (
        'Could you fine-tune AI on your phone?',
        'MIT researchers tested a way to compress the calculations saved during training. It saved memory on a Raspberry Pi. On some tasks, accuracy fell slightly.',
        'AI', 'tech', 32),
    'https://www.consilium.europa.eu/en/press/press-releases/2026/12/18/enlargement-eu-opens-accession-negotiations-with-ukraine-on-the-remaining-two-clusters/': (
        'Ukraine’s EU talks now cover all six policy areas',
        'The final two groups of talks cover issues including energy, transport and agriculture. The terms of membership still have to be negotiated.',
        'Europe', 'eu', 30),
}

WORK = re.compile(r'\b(?:jobs?|workers?|hiring|workplace|workforce|wages?|pay|salar(?:y|ies)|unemployment|employment|skills|layoffs?|labou?r|pensions?|apprentice\w*)\b', re.I)
AI = re.compile(r'\b(?:AI|artificial intelligence|LLMs?|machine learning|chatbots?|robots?|robotics|deepfakes?)\b', re.I)
POLITICS = re.compile(r'\b(?:elect\w+|treaty|tariffs?|law|vote\w*|sanctions?|regulat\w+|negotiations?|diplomacy|ceasefire|trade|refugees?|democra\w+|parliament|human rights|peace|accession|aid|immigration)\b', re.I)
COST = re.compile(r'\b(?:inflation|interest rates?|mortgages?|affordab\w+|cost of living|household\w*|rent|prices?|poverty|housing|consumer\w*|energy bills?)\b', re.I)
ROUTINE = re.compile(r'\b(?:media advisory|photo opportunity|opening remarks|welcoming remarks|introductory remarks|transcript|calendar|meeting dates|notice of meeting|press invitation|press conference schedule|provisional agenda|public consultation on draft technical)\b', re.I)


def topic(row):
    title = row['title']
    if re.search(r'\b(?:cyberattacks?|cybersecurity|data breach)\b', title, re.I):
        return 'Cybersecurity'
    if WORK.search(title):
        return 'Work'
    if AI.search(title) or row['desk'] == 'AI':
        return 'AI'
    if COST.search(title):
        return 'Cost of living'
    if POLITICS.search(title):
        return 'World affairs'
    return row['desk']


def priority(row, now):
    # Readership relevance, concretely quantified changes, then recency.
    edited = EDITS.get(row['url'])
    if edited:
        return edited[4]
    label = topic(row)
    weight = {'Work': 12, 'AI': 9, 'Cybersecurity': 9, 'Cost of living': 10,
              'World affairs': 9}.get(label, 0)
    if row['desk'] == 'AI' and not AI.search(row['title']):
        weight = 0
    if re.search(r'\d[.,\d]*%|[$€£]\d', row['title']):
        weight += 3
    return weight - (now - timestamp(row['at'])).total_seconds() / 10800


def copy_for(row):
    if row['url'] in EDITS:
        return EDITS[row['url']][:3]
    title, summary = row['title'], row['summary'].strip()
    if summary.casefold() == title.casefold():
        summary = ''
    return title, summary, topic(row)


def select_photo(row, used):
    topic_name = topic(row)
    if row['url'] in EDITS:
        key = EDITS[row['url']][3]
        choices = [key]
    elif topic_name in ('AI', 'Cybersecurity'):
        choices = ['tech', 'research']
    elif topic_name == 'Work':
        choices = ['work', 'money'] if re.search(r'wages?|pay|salary|pensions?', row['title'], re.I) else ['work', 'research']
    elif topic_name == 'Cost of living' or row['desk'] == 'Markets':
        choices = ['money', 'work']
    elif row['source'] == 'Council of the EU':
        choices = ['eu', 'research']
    elif row['desk'] == 'Global':
        choices = ['research', 'work']
    else:
        choices = ['research', 'work']
    if len(choices) > 1 and sha256(row['url'].encode()).digest()[0] % 4 == 0:
        choices.reverse()
    choice = next((p for p in choices if p not in used), choices[0])
    used.add(choice)
    return choice


def draw_photo(canvas, key, top, height):
    # Preserve the original image, clipping only inside the PDF frame.
    image = ImageReader(str(PHOTOS / (key + '.jpg')))
    w, h = image.getSize()
    scale = max(1080 / w, height / h)
    x = (1080 - w * scale) / 2
    bottom = 1350 - top - height
    y = bottom + (height - h * scale) / 2
    canvas.saveState()
    clip = canvas.beginPath()
    clip.rect(0, bottom, 1080, height)
    canvas.clipPath(clip, stroke=0, fill=0)
    canvas.drawImage(image, x, y, width=w * scale, height=h * scale)
    canvas.restoreState()
