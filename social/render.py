"""Render three branded slides. No API credentials, downloads or generated artwork."""
from datetime import datetime
import json
import subprocess
from pathlib import Path
from zoneinfo import ZoneInfo
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics as fonts
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor

BASE = Path(__file__).resolve().parent
INK, CREAM, GOLD, RED, GREY, AQUA = '#112F32','#FCFBF7','#FFCE5E','#A43925','#435F61','#B4DAD4'
for face, font in [('Serif','LiberationSerif-Bold'), ('Body','LiberationSans-Regular'), ('Bold','LiberationSans-Bold')]:
    path = next(Path('/usr/share/fonts/truetype').glob('liberation*/' + font + '.ttf'))
    fonts.registerFont(TTFont(face, str(path)))

def artwork(d, folder):
    img = 'europe' if d['desk'] == 'Europe' else 'world'
    picture = folder.parent / (img + '.png')
    if not picture.exists():
        subprocess.run(['gdk-pixbuf-thumbnailer','-s','1800',str(BASE.parent / (img+'.svg')),str(picture)],check=True)
    return picture


def tools(c, d):
    def box(x,y,w,h,color):
        c.setFillColor(HexColor(color))
        c.rect(x,1350-y-h,w,h,stroke=0,fill=1)
    def line(s,x,y,size,face='Body',color=INK,align='left',width=946):
        while fonts.stringWidth(s,face,size)>width and size>27:
            size-=1
        if fonts.stringWidth(s,face,size)>width:
            raise ValueError('Line is too long')
        c.setFillColor(HexColor(color))
        c.setFont(face,size)
        (c.drawRightString if align=='right' else c.drawString)(x,1350-y,s)
    def block(s,y,size,step,limit,face='Serif',col=INK,minimum=36):
        for fs in range(size, minimum-1,-1):
            lines=['']
            for word in s.split():
                test=(lines[-1]+' '+word).strip()
                if fonts.stringWidth(test,face,fs)<=946:
                    lines[-1]=test
                else:
                    lines.append(word)
            if len(lines)<=limit and all(fonts.stringWidth(v,face,fs)<=946 for v in lines):
                for i,v in enumerate(lines):
                    line(v,68,y+i*step,fs,face,col)
                return
        raise ValueError('Copy exceeds the layout')
    def head(i,dark=False,desk=None,total=3):
        date = datetime.fromisoformat(d['at']).astimezone(ZoneInfo('Europe/Rome')).strftime('%d %b %Y')
        c.scale(.5,.5)
        fg,accent=(CREAM,GOLD) if dark else (INK,RED)
        box(0,0,1080,1350,INK if dark else CREAM)
        line('FG',66,107,65,'Bold',fg)
        line('News',160,107,65,'Body',fg)
        line('.',323,107,76,'Bold',accent)
        line((desk or d['desk']).upper(),1012,98,30,'Bold',accent,'right')
        box(68,139,944,3,fg)
        box(68,1227,944,2,AQUA if dark else GREY)
        line(d['source']+'   /   '+date,68,1286,31,'Bold',fg,width=808)
        line(f'{i} / {total}',1012,1286,31,'Bold',fg,'right')
        c.linkURL(d['url'],(68,30,820,122),relative=1,thickness=0)
    return head, line, box, block


def export(c, target, folder):
    c.save()
    subprocess.run(['pdftocairo','-jpeg','-jpegopt','quality=95','-r','144',str(target),str(folder/'Instagram')],check=True)


def render(d, folder):
    folder.mkdir(parents=True, exist_ok=True)
    date = datetime.fromisoformat(d['at']).astimezone(ZoneInfo('Europe/Rome')).strftime('%d %b %Y')
    picture = artwork(d, folder)
    target = folder / 'LinkedIn.pdf'
    c = Canvas(str(target),pagesize=(540,675))
    c.setTitle(d['headline'])
    c.setAuthor('FG News')
    head, line, box, block = tools(c, d)
    head(1)
    c.drawImage(str(picture),0,707,width=1080,height=463,mask='auto')
    line(d['kicker'].upper(),68,731,34,'Bold',RED)
    block(d['headline'],842,103,103,3,minimum=56)
    line(d['subhead'],68,1165,47,'Body',GREY)
    c.showPage()
    head(2,True)
    line(d['topic'].upper(),68,244,34,'Bold',GOLD)
    if d['of']:
        n,total = int(d['big']),int(d['of'])
        if not (0 <= n <= total <= 999 and total):
            raise ValueError('Invalid ratio')
        line(str(n),60,545,345,'Serif',CREAM,width=384)
        line('of '+str(total),458,534,145,'Serif',GOLD,width=546)
        if total<=50:
            gap=947/total
            for i in range(total):
                box(69+i*gap,708,gap*.7,78,GOLD if i<n else GREY)
        else:
            box(69,708,943,78,GREY)
            box(69,708,943*n/total,78,GOLD)
    else:
        line(d['big'],60,545,290,'Serif',CREAM)
        box(68,730,944,6,GOLD)
    line(d['legend'],70,634,61,'Bold',CREAM)
    block(d['body'],890,56,65,4,'Body',CREAM,minimum=37)
    line(d['takeaway'],68,1150,46,'Bold',AQUA)
    c.showPage()
    head(3)
    line('WHAT HAPPENS NEXT',68,245,34,'Bold',RED)
    block(d['question'],375,103,112,2,minimum=52)
    line(d['answer'],61,793,309,'Serif',RED)
    block(d['explanation'],917,51,66,4,'Body',INK)
    line('AI-assisted briefing  /  FG News',68,1176,35,'Body',GREY)
    c.showPage()
    export(c, target, folder)
    caption = '\n\nSource · '+d['source']+', '+date+'\nFG News · AI-assisted briefing'
    for channel in ['instagram','linkedin']:
        text = d[channel]+caption+('\n'+d['url'] if channel=='linkedin' else '')
        if len(text)>2100:
            raise ValueError('Caption too long')
        (folder/(channel+'.txt')).write_text(text)
    (folder/'alt.json').write_text(json.dumps([
        d['headline']+' '+d['subhead'],
        d['big']+(' of '+d['of'] if d['of'] else '')+' '+d['legend']+'. '+d['body'],
        d['question']+' '+d['answer']+' '+d['explanation']],ensure_ascii=False))
    (folder/'brief.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
