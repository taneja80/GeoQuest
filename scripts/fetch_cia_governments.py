"""Fetch official CIA World Factbook government type & legal system records
from the public factbook/factbook.json mirror and save data/cia_governments.json.

Only matches sovereign countries present in instance/geography.db — never invents data.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
import html
import json
import os
import re
import sqlite3
import unicodedata
import requests

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DB_PATH = os.path.join(REPO, 'instance', 'geography.db')
OUT_PATH = os.path.join(REPO, 'data', 'cia_governments.json')

TREE_URL = 'https://api.github.com/repos/factbook/factbook.json/git/trees/master?recursive=1'
RAW_BASE = 'https://raw.githubusercontent.com/factbook/factbook.json/master/'

PATH_OVERRIDES = {
    'central-america-n-caribbean/bf.json': 'BHS',
    'africa/iv.json': 'CIV',
    'africa/cg.json': 'COD',
    'africa/cf.json': 'COG',
    'central-america-n-caribbean/dr.json': 'DOM',
    'africa/ga.json': 'GMB',
}

# Explicit alias normalization: normalized factbook name -> ISO-3 (cca3)
ALIASES = {
    'turkey (turkiye)': 'TUR',
    'turkiye': 'TUR',
    'turkey': 'TUR',
    'korea, south': 'KOR',
    'korea, north': 'PRK',
    'congo, democratic republic of the': 'COD',
    'congo, republic of the': 'COG',
    'cote d\'ivoire': 'CIV',
    'cabo verde': 'CPV',
    'burma': 'MMR',
    'myanmar': 'MMR',
    'eswatini': 'SWZ',
    'gambia, the': 'GMB',
    'bahamas, the': 'BHS',
    'micronesia, federated states of': 'FSM',
    'holy see (vatican city)': 'VAT',
    'timor-leste': 'TLS',
    'north macedonia': 'MKD',
    'sao tome and principe': 'STP',
    'czechia': 'CZE',
    'united states': 'USA',
    'united kingdom': 'GBR',
    'russia': 'RUS',
    'brunei': 'BRN',
    'laos': 'LAO',
    'vietnam': 'VNM',
    'iran': 'IRN',
    'syria': 'SYR',
    'venezuela': 'VEN',
    'bolivia': 'BOL',
    'tanzania': 'TZA',
    'moldova': 'MDA',
    'bosnia and herzegovina': 'BIH',
    'saint kitts and nevis': 'KNA',
    'saint lucia': 'LCA',
    'saint vincent and the grenadines': 'VCT',
    'antigua and barbuda': 'ATG',
    'trinidad and tobago': 'TTO',
    'marshall islands': 'MHL',
    'solomon islands': 'SLB',
    'papua new guinea': 'PNG',
    'central african republic': 'CAF',
    'equatorial guinea': 'GNQ',
    'guinea-bissau': 'GNB',
    'sierra leone': 'SLE',
    'south sudan': 'SSD',
    'cape verde': 'CPV',
}

TAG_RE = re.compile(r'<[^>]+>')
SPACE_RE = re.compile(r'\s+')


def _norm(text):
    if not text:
        return ''
    s = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode('ascii')
    return SPACE_RE.sub(' ', s).strip().lower()


def _clean_text(raw):
    if not raw:
        return ''
    s = html.unescape(str(raw))
    s = TAG_RE.sub(' ', s)
    s = SPACE_RE.sub(' ', s).strip()
    return s


def _fetch_one(path):
    url = RAW_BASE + path
    try:
        r = requests.get(url, timeout=25)
        if not r.ok:
            return None
        d = r.json()
        gov = d.get('Government') or {}
        cname = ((gov.get('Country name') or {}).get('conventional short form') or {}).get('text') or ''
        gtype = _clean_text((gov.get('Government type') or {}).get('text'))
        legal = _clean_text((gov.get('Legal system') or {}).get('text'))
        if not cname or cname.lower() == 'none':
            cname = ((gov.get('Country name') or {}).get('conventional long form') or {}).get('text') or ''
        return (path, cname, gtype, legal)
    except Exception:
        return None


def main():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute('SELECT cca3, name, official_name FROM country WHERE cca3 IS NOT NULL').fetchall()
    conn.close()

    by_norm = {}
    valid_cca3 = set()
    for cca3, name, official in rows:
        code = cca3.upper()
        valid_cca3.add(code)
        by_norm[_norm(name)] = code
        if official:
            by_norm[_norm(official)] = code

    tree_resp = requests.get(TREE_URL, timeout=30)
    tree_resp.raise_for_status()
    paths = [
        t['path'] for t in tree_resp.json().get('tree', [])
        if t.get('path', '').endswith('.json')
        and '/' in t['path']
        and not t['path'].startswith('meta/')
        and not t['path'].startswith('oceans/')
        and not t['path'].startswith('world/')
    ]
    print(f'Fetching {len(paths)} Factbook files...')

    records = {}
    with ThreadPoolExecutor(max_workers=16) as ex:
        futs = [ex.submit(_fetch_one, p) for p in paths]
        for fut in as_completed(futs):
            res = fut.result()
            if not res:
                continue
            path, cname, gtype, legal = res
            if not gtype and not legal:
                continue
            key = _norm(cname)
            cca3 = PATH_OVERRIDES.get(path) or ALIASES.get(key) or by_norm.get(key)
            if not cca3:
                # Handle "Congo, Democratic Republic" style inversions
                if ',' in key:
                    parts = [p.strip() for p in key.split(',', 1)]
                    swapped = f'{parts[1]} {parts[0]}'
                    cca3 = ALIASES.get(swapped) or by_norm.get(swapped)
            if cca3 and cca3 in valid_cca3:
                rec = {}
                if gtype:
                    rec['government_type'] = gtype
                if legal:
                    rec['legal_system'] = legal
                records[cca3] = rec

    payload = {
        'source_name': 'CIA World Factbook (via factbook/factbook.json)',
        'source_url': 'https://www.cia.gov/the-world-factbook/',
        'reference_year': '2025',
        'records': dict(sorted(records.items())),
    }
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    missing = sorted(
        (cca3, name) for cca3, name, _ in rows if cca3.upper() not in records
    )
    print(f'Matched {len(records)}/{len(rows)} sovereign countries -> {OUT_PATH}')
    if missing:
        print('Unmatched:', missing)


if __name__ == '__main__':
    main()
