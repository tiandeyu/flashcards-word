# -*- coding: utf-8 -*-
import csv, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
BATCH_DIR = os.environ.get('HANZI_BATCH_DIR', HERE)
CSV = os.environ.get('HANZI_CSV', os.path.join(HERE, '..', '..', '100个简单汉字.csv'))
SHEETS = os.path.join(BATCH_DIR, 'artwork_sheets')
OUT = os.path.join(BATCH_DIR, 'hanzi_front')
BACK = os.path.join(BATCH_DIR, 'hanzi_back')
os.makedirs(OUT, exist_ok=True)
os.makedirs(BACK, exist_ok=True)
rows = list(csv.DictReader(open(CSV, encoding='utf-8-sig')))
FONT = os.environ.get('HANZI_FONT', r'C:\Windows\Fonts\msyhbd.ttc')
if not os.path.exists(FONT):
    FONT = r'C:\Windows\Fonts\simsun.ttc'
W, H = 1150, 1634

KAI = os.environ.get('HANZI_KAI_FONT', r'C:\Windows\Fonts\simkai.ttf')
if not os.path.exists(KAI):
    KAI = FONT

def font(size, face=FONT):
    return ImageFont.truetype(face, size)

def center(draw, xy, text, face, fill):
    box = draw.textbbox((0, 0), text, font=face)
    if box[2] - box[0] > W - 130 or xy[1] + (box[3]-box[1])/2 >= H - 60:
        raise ValueError(f'Text exceeds the printable area: {text}')
    draw.text((xy[0] - (box[2] - box[0]) / 2 - box[0],
               xy[1] - (box[3] - box[1]) / 2 - box[1]),
              text, font=face, fill=fill)

def illustration(index):
    override = os.path.join(BATCH_DIR, 'artwork_overrides', f'override-{index:03d}.png')
    if os.path.isfile(override):
        with Image.open(override) as source:
            return source.convert('RGB')
    sheet = Image.open(os.path.join(SHEETS, f'sheet-{index // 25 + 1:02d}.png')).convert('RGBA')
    local = index % 25
    col, row = local % 5, local // 5
    pixels = np.asarray(sheet.convert('RGB'))
    row_scores = (pixels > 247).all(axis=2).mean(axis=1)
    col_scores = (pixels > 247).all(axis=2).mean(axis=0)
    def bounds(scores, length):
        if os.environ.get('HANZI_RULED_GRID') == '1':
            return [0] + [
                max(range(center - 24, center + 25), key=lambda i: scores[i])
                for center in (round(k * length / 5) for k in range(1, 5))
            ] + [length]
        if os.environ.get('HANZI_FIXED_GRID') == '1':
            return [round(k * length / 5) for k in range(6)]
        cuts = [0]
        for k in range(1, 5):
            expected = round(k * length / 5)
            lo, hi = max(0, expected - 110), min(length, expected + 111)
            candidates = np.flatnonzero(scores[lo:hi] > .8) + lo
            groups = np.split(candidates, np.where(np.diff(candidates) > 1)[0] + 1)
            groups = [g for g in groups if len(g)]
            if groups:
                group = min(groups, key=lambda g: abs(float(g.mean()) - expected))
                cuts.append(int(round(float(group.mean()))))
            else:
                cuts.append(lo + int(np.argmax(scores[lo:hi])))
        cuts.append(length)
        return cuts
    if os.environ.get('HANZI_RULED_GRID') == '1':
        gray = pixels.astype(np.float32).mean(axis=2)
        row_scores = np.pad(np.median((gray[:-2] + gray[2:]) / 2 - gray[1:-1], axis=1), 1)
        col_scores = np.pad(np.median((gray[:, :-2] + gray[:, 2:]) / 2 - gray[:, 1:-1], axis=0), 1)
    xs, ys = bounds(col_scores, sheet.width), bounds(row_scores, sheet.height)
    inset = int(os.environ.get('HANZI_ART_INSET', '3'))
    tile = sheet.crop((xs[col] + inset, ys[row] + inset, xs[col + 1] - inset, ys[row + 1] - inset))
    matte = Image.new('RGBA', tile.size, '#EAF5FF')
    matte.alpha_composite(tile)
    return matte.convert('RGB')

for i, row in enumerate(rows):
    key = f"c{i:03d}_{row['汉字']}"
    im = Image.new('RGB', (W, H), '#FFFCF6')
    draw = ImageDraw.Draw(im)
    draw.rounded_rectangle((55, 55, W - 55, H - 55), radius=45,
                           outline='#EDDFC5', width=5, fill='#FFFCF6')
    art = illustration(i)
    art = ImageOps.pad(art, (820, 820), method=Image.Resampling.LANCZOS, color='#FFFCF6')
    im.paste(art, ((W - art.width) // 2, 105))
    center(draw, (W // 2, 1100), row['汉字'], font(304, KAI), '#20242B')
    center(draw, (W // 2, 1320), row['拼音'], font(88), '#B35C24')
    if os.environ.get('HANZI_SHOW_GLOSS', '1') == '1':
        center(draw, (W // 2, 1460), row['释义'], font(min(57, 920 // max(1, len(row['释义'])))), '#675842')
    im.save(os.path.join(OUT, key + '.png'))

    back = Image.new('RGB', (W, H), 'white')
    back_draw = ImageDraw.Draw(back)
    back_draw.rounded_rectangle((55, 55, W - 55, H - 55), radius=45,
                                outline='#D7DDE6', width=5, fill='white')
    center(back_draw, (W // 2, 817), row['汉字'], font(935, KAI), '#20242B')
    back.save(os.path.join(BACK, key + '.png'))

print('generated', len(rows), 'full-color illustrated hanzi cards')
