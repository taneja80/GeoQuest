"""Optional offline maintenance script to fetch reviewed facts from Wikidata (CC0).

Usage:
    python scripts/refresh_wikidata.py --limit 30

Outputs suggestions to data/wikidata_candidates.json for HUMAN REVIEW before merging
into data/verified_country_facts.json. Never writes directly to the production DB.
"""

import argparse
import json
import pathlib
import urllib.parse
import urllib.request

SPARQL_ENDPOINT = 'https://query.wikidata.org/sparql'

QUERY_TEMPLATE = """
SELECT ?iso3 ?countryLabel ?highestPeakLabel ?peakElev ?longestRiverLabel WHERE {
  ?country wdt:P31 wd:Q3624078;
           wdt:P298 ?iso3.
  OPTIONAL {
    ?country wdt:P610 ?highestPeak.
    OPTIONAL { ?highestPeak wdt:P2044 ?peakElev. }
  }
  OPTIONAL { ?country wdt:P469 ?longestRiver. }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
}
LIMIT %d
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit', type=int, default=50)
    args = parser.parse_args()

    query = QUERY_TEMPLATE % args.limit
    url = f'{SPARQL_ENDPOINT}?{urllib.parse.urlencode({"query": query, "format": "json"})}'
    req = urllib.request.Request(url, headers={'User-Agent': 'GeoQuest-Edu/1.0'})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode('utf-8'))

    out_path = pathlib.Path(__file__).resolve().parent.parent / 'data' / 'wikidata_candidates.json'
    out_path.write_text(json.dumps(data.get('results', {}).get('bindings', []), indent=2), encoding='utf-8')
    print(f'Saved Wikidata candidates to {out_path} for human review.')


if __name__ == '__main__':
    main()
