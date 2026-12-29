# -*- coding: utf-8 -*-
r"""Check hanzi card artwork files and create labeled visual-review sheets.

Usage:
  python validate_hanzi_art.py --csv ..\..\第三批100个简单汉字.csv --batch-dir batch-03

The checks verify file coverage and exact source-cell placement. The labeled review
sheets are for checking whether each picture actually matches its hanzi/meaning;
that semantic judgment cannot be inferred from image dimensions or filenames alone.
"""
import argparse
import csv
import json
import os
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageChops, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--csv', required=True, help='CSV with 序号,汉字,拼音,释义 columns')
parser.add_argument('--batch-dir', required=True, help='Batch folder containing artwork_sheets/ and card folders')
parser.add_argument('--allow-partial-sheet', action='store_true', help='Leave unused card positions blank on the final duplex sheet')
args = parser.parse_args()

def full(path):
    return os.path.abspath(os.path.join(HERE, path))

csv_path = full(args.csv)
batch_dir = full(args.batch_dir)
sheets_dir = os.path.join(batch_dir, 'artwork_sheets')
front_dir = os.path.join(batch_dir, 'hanzi_front')
back_dir = os.path.join(batch_dir, 'hanzi_back')
rows = list(csv.DictReader(open(csv_path, encoding='utf-8-sig')))
errors = []
warnings = []
chars = [r['汉字'] for r in rows]
issues_path = os.path.join(batch_dir, 'semantic-issues.json')
semantic_issues = json.load(open(issues_path, encoding='utf-8')).get('mismatches', []) if os.path.isfile(issues_path) else []
issue_map = {item['hanzi']: item for item in semantic_issues}
for item in semantic_issues:
    if item.get('hanzi') not in chars:
        errors.append(f"semantic issue references hanzi absent from CSV: {item.get('hanzi')}")
if len(chars) % 4 and not args.allow_partial_sheet:
    errors.append(f'{len(chars)} characters is not divisible by 4')
if len(set(chars)) != len(chars):
    errors.append('duplicate hanzi in CSV')

font_path = os.environ.get('HANZI_FONT', r'C:\Windows\Fonts\msyhbd.ttc')
if not os.path.exists(font_path):
    font_path = r'C:\Windows\Fonts\simsun.ttc'
try:
    label_font = ImageFont.truetype(font_path, 20)
    small_font = ImageFont.truetype(font_path, 16)
except OSError:
    label_font = ImageFont.load_default()
    small_font = ImageFont.load_default()

def source_tile(index):
    override = os.path.join(batch_dir, 'artwork_overrides', f'override-{index:03d}.png')
    if os.path.isfile(override):
        with Image.open(override) as source:
            return source.convert('RGB')
    p = os.path.join(sheets_dir, f'sheet-{index // 25 + 1:02d}.png')
    if not os.path.exists(p):
        raise FileNotFoundError(p)
    with Image.open(p) as source:
        sheet = source.convert('RGBA')
    if min(sheet.width, sheet.height) < 5 or abs(sheet.width - sheet.height) > 2:
        raise ValueError(f'{os.path.basename(p)} must be a nearly square 5x5 sheet')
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

review_count = 25
for start in range(0, len(rows), review_count):
    page_rows = rows[start:start + review_count]
    cell_w, art_h, label_h = 250, 200, 88
    contact = Image.new('RGB', (cell_w * 5, (art_h + label_h) * 5), 'white')
    draw = ImageDraw.Draw(contact)
    for local, row in enumerate(page_rows):
        index = start + local
        x, y = (local % 5) * cell_w, (local // 5) * (art_h + label_h)
        try:
            art = ImageOps.pad(source_tile(index), (art_h, art_h), method=Image.Resampling.LANCZOS, color='#FFFCF6')
        except (FileNotFoundError, ValueError) as exc:
            errors.append(str(exc))
            continue
        contact.paste(art, (x + (cell_w - art_h) // 2, y))
        flagged = row['汉字'] in issue_map
        draw.text((x + 8, y + art_h + 2), f"{row['序号']}. {row['汉字']}  {row['拼音']}",
                  font=label_font, fill='#17202A')
        draw.text((x + 8, y + art_h + 29), row['释义'], font=small_font, fill='#46515C')
        if flagged:
            draw.text((x + 8, y + art_h + 52), '配图错误，待重做', font=small_font, fill='#B42318')
        draw.rectangle((x, y, x + cell_w - 1, y + art_h + label_h - 1),
                       outline='#B42318' if flagged else '#D5DDE5', width=3 if flagged else 1)
    out = os.path.join(batch_dir, f'art-review-{start // review_count + 1:02d}.png')
    contact.save(out, optimize=True)

for i, row in enumerate(rows):
    name = f"c{i:03d}_{row['汉字']}.png"
    for folder in (front_dir, back_dir):
        p = os.path.join(folder, name)
        if not os.path.isfile(p):
            errors.append(f'missing card image: {p}')
    front_path = os.path.join(front_dir, name)
    if os.path.isfile(front_path):
        try:
            with Image.open(front_path) as card:
                card = card.convert('RGB')
                actual = card.crop((165, 105, 985, 925))
            expected = ImageOps.pad(source_tile(i), (820, 820), method=Image.Resampling.LANCZOS, color='#FFFCF6')
            if ImageChops.difference(actual, expected).getbbox() is not None:
                errors.append(f'artwork placement differs from source cell {i + 1}: {row["汉字"]}')
        except (OSError, ValueError, FileNotFoundError) as exc:
            errors.append(f'artwork verification failed for {row["汉字"]}: {exc}')

report = {
    'csv': csv_path,
    'batch_dir': batch_dir,
    'characters': len(rows),
    'unique_hanzi': len(set(chars)),
    'checked_front_back_files': len(rows) * 2,
    'checks': ['CSV uniqueness', 'card file coverage', 'front artwork matches indexed source cell'],
    'semantic_picture_review': 'manual review required; see art-review-*.png',
    'known_semantic_mismatches': semantic_issues,
    'status': 'needs-regeneration' if errors or semantic_issues else 'passed-structural-checks-review-pictures',
    'errors': errors,
    'warnings': warnings,
}
report_path = os.path.join(batch_dir, 'validation-report.json')
with open(report_path, 'w', encoding='utf-8') as f:
    json.dump(report, f, ensure_ascii=False, indent=2)
print(json.dumps(report, ensure_ascii=False, indent=2))
print('Review sheets:', os.path.join(batch_dir, 'art-review-*.png'))
sys.exit(1 if errors or semantic_issues else 0)
