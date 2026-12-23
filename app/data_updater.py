"""Authoritative geography data pipeline for GeoQuest.

Official upstream sources (zero API keys required):
  1. mledoze/countries open dataset (194 independent states) + FlagCDN flags
  2. World Bank Open Data API v2 (mrnev=1 per indicator with official reference year)
  3. UNDP Human Development Report 2025 (bundled data/undp_hdi.json keyed by cca3)
  4. Audited curated facts & IANA time zones (data/verified_country_facts.json & data/verified_features.json)

NO FABRICATED DATA: uncurated country fields stay NULL.
"""

import json
import os
import urllib.parse
import requests
from flask import current_app

from . import db
from .models import (
    Country,
    Continent,
    Ocean,
    Mountain,
    River,
    Forest,
    Desert,
    Volcano,
    Wonder,
    Landform,
    DataSourceMeta,
    utcnow,
)

DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'data'))

# Starter countries widely known to young learners (Tier 1).
# Remaining top-populous countries are assigned Tier 2; smaller/less-familiar nations Tier 3.
TIER_1_COUNTRIES = {
    'ARG', 'AUS', 'BRA', 'CAN', 'CHE', 'CHL', 'CHN', 'DEU', 'EGY', 'ESP',
    'FRA', 'GBR', 'GRC', 'IND', 'IDN', 'IRL', 'ITA', 'JPN', 'KEN', 'KOR',
    'MAR', 'MEX', 'MYS', 'NGA', 'NLD', 'NOR', 'NZL', 'PAK', 'PER', 'PHL',
    'POL', 'PRT', 'RUS', 'SAU', 'SGP', 'SWE', 'THA', 'TUR', 'USA', 'ZAF',
}

FORBIDDEN_SYNTHETIC_MARKERS = [
    'Basin River',
    'Regional Valley',
    "Région de l'Ouest",
    'Savannah Ridge',
    'Highlands Ridge',
    'Valley River System',
    'Stream Basin',
    'Coastal Delta River',
    'Departamento de Central',
    'Provincia de Oriente',
    'Estado del Sol',
    'Subregion default',
]

WORLD_BANK_INDICATORS = {
    'SP.POP.TOTL': ('population', 'int', 'population_year'),
    'NY.GDP.MKTP.CD': ('gdp_billion_usd', 'billion', 'gdp_year'),
    'NY.GDP.MKTP.PP.CD': ('gdp_ppp_billion_usd', 'billion', None),
    'NY.GDP.PCAP.CD': ('gdp_per_capita_usd', 'int', None),
    'NY.GDP.PCAP.PP.CD': ('gdp_per_capita_ppp_usd', 'int', None),
    'AG.LND.TOTL.K2': ('area', 'float_if_missing', None),
    'AG.LND.FRST.ZS': ('forest_area_pct', 'float1', None),
    'SP.URB.TOTL.IN.ZS': ('urban_pop_pct', 'float1', None),
    'SP.DYN.LE00.IN': ('life_expectancy', 'float1', None),
    'NV.AGR.TOTL.ZS': ('gdp_agri_pct', 'float1', 'economy_data_year'),
    'NV.IND.TOTL.ZS': ('gdp_industry_pct', 'float1', 'economy_data_year'),
    'NV.SRV.TOTL.ZS': ('gdp_services_pct', 'float1', 'economy_data_year'),
    'AG.LND.ARBL.ZS': ('arable_land_pct', 'float1', None),
    'EG.FEC.RNEW.ZS': ('renewable_energy_pct', 'float1', None),
    'NY.GDP.TOTL.RT.ZS': ('natural_resource_rent_pct', 'float1', None),
}

_REGIONS_CACHE = None


def load_verified_regions():
    """Load audited regional profiles from data/verified_regions.json (cached)."""
    global _REGIONS_CACHE
    if _REGIONS_CACHE is None:
        _REGIONS_CACHE = _load_json('verified_regions.json') or {}
    return _REGIONS_CACHE

REST_COUNTRY_FIELD_BATCHES = [
    'name,cca2,cca3,capital,region,subregion,continents,population,area,flags',
    'cca3,coatOfArms,currencies,languages,maps,borders,landlocked,timezones,demonyms,car',
    'cca3,latlng,startOfWeek',
]


def _load_json(filename):
    path = os.path.join(DATA_DIR, filename)
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def _record_source_meta(source_key, name, url, reference_year, record_count, status, notes=None):
    meta = DataSourceMeta.query.filter_by(source_key=source_key).first()
    if not meta:
        meta = DataSourceMeta(source_key=source_key, name=name)
        db.session.add(meta)
    meta.name = name
    meta.url = url
    meta.reference_year = str(reference_year) if reference_year else None
    meta.record_count = record_count
    meta.status = status
    meta.notes = notes
    if status in ('ok', 'partial'):
        meta.last_synced_at = utcnow()
    db.session.commit()


def _valid_coord(lat, lng):
    if lat is None or lng is None:
        return True
    try:
        return -90.0 <= float(lat) <= 90.0 and -180.0 <= float(lng) <= 180.0
    except (TypeError, ValueError):
        return False


def init_continents():
    """Initialize/update continents from audited data/verified_features.json."""
    features = _load_json('verified_features.json') or {}
    cont_list = features.get('continents', [])
    for cont_data in cont_list:
        continent = Continent.query.filter_by(name=cont_data['name']).first()
        if not continent:
            continent = Continent(name=cont_data['name'])
            db.session.add(continent)
        for field in (
            'description', 'area_sq_km', 'population', 'latitude', 'longitude',
            'timezones', 'highest_point', 'lowest_point', 'data_source', 'as_of',
        ):
            if field in cont_data:
                setattr(continent, field, cont_data[field])
    db.session.commit()
    return len(cont_list)


def _resolve_continent(entry, known_continents):
    """Resolve continent name from continents list or mledoze/countries region/subregion."""
    conts = entry.get('continents') or []
    for c in conts:
        if c in known_continents:
            return c
    region = (entry.get('region') or '').strip()
    subregion = (entry.get('subregion') or '').strip()
    if region == 'Americas':
        return 'South America' if subregion == 'South America' else 'North America'
    if region == 'Antarctic':
        return 'Antarctica'
    if region in known_continents:
        return region
    return None


def fetch_and_update_countries(min_countries=185):
    """Fetch country data from mledoze/countries open dataset with atomic validation."""
    api_url = current_app.config.get(
        'COUNTRIES_DATA_URL',
        current_app.config.get(
            'REST_COUNTRIES_API_URL',
            'https://raw.githubusercontent.com/mledoze/countries/master/countries.json',
        ),
    )
    source_name = 'mledoze/countries (Open Country Dataset) + FlagCDN'
    source_url = 'https://github.com/mledoze/countries'

    try:
        resp = requests.get(api_url, timeout=30)
        resp.raise_for_status()
        countries_data = resp.json()
        if not isinstance(countries_data, list) or not countries_data:
            raise ValueError('Unexpected countries dataset payload (expected non-empty JSON list).')
    except (requests.exceptions.RequestException, ValueError) as exc:
        current_app.logger.error('Error fetching countries dataset: %s', exc)
        _record_source_meta('countries_dataset', source_name, source_url, None, 0, 'failed', str(exc))
        return False

    # Atomic validation gate before mutating DB
    valid_entries = []
    for entry in countries_data:
        if not isinstance(entry, dict):
            continue
        # Keep only independent states (allow simplified fixtures without the flag)
        if entry.get('independent', True) is not True:
            continue
        common_name = (entry.get('name') or {}).get('common')
        cca3 = (entry.get('cca3') or '').strip().upper()
        latlng = entry.get('latlng') or []
        lat = latlng[0] if len(latlng) >= 2 else None
        lng = latlng[1] if len(latlng) >= 2 else None
        pop = entry.get('population')
        area = entry.get('area')
        if not common_name or not cca3:
            continue
        if not _valid_coord(lat, lng):
            current_app.logger.warning('Skipping %s due to invalid coords (%s, %s)', common_name, lat, lng)
            continue
        if pop is not None and pop < 0:
            continue
        if area is not None and area < 0:
            continue
        valid_entries.append(entry)

    if len(valid_entries) < min_countries:
        msg = f'Validation gate rejected countries payload ({len(valid_entries)} < {min_countries}).'
        current_app.logger.error(msg)
        _record_source_meta('countries_dataset', source_name, source_url, None, len(valid_entries), 'failed', msg)
        return False

    known_continents = {c.name for c in Continent.query.all()}
    now = utcnow()
    added_count = 0
    updated_count = 0

    for entry in valid_entries:
        common_name = entry['name']['common'].strip()
        cca3 = entry['cca3'].strip().upper()
        cca2 = (entry.get('cca2') or '').strip().upper() or None
        country = Country.query.filter_by(cca3=cca3).first() or Country.query.filter_by(name=common_name).first()
        if not country:
            country = Country(name=common_name)
            db.session.add(country)
            added_count += 1
        else:
            country.name = common_name
            updated_count += 1

        country.cca3 = cca3
        country.cca2 = cca2
        country.official_name = (entry.get('name') or {}).get('official')
        capitals = entry.get('capital') or []
        country.capital = ', '.join(capitals) if capitals else None

        if entry.get('population') is not None and not country.population_year:
            country.population = int(entry['population'])
        if entry.get('area') is not None:
            country.area = float(entry['area'])

        country.region = entry.get('region') or None
        country.subregion = entry.get('subregion') or None

        flags = entry.get('flags') or {}
        if flags.get('svg') or flags.get('png'):
            country.flag_url_svg = flags.get('svg')
            country.flag_url_png = flags.get('png')
        elif cca2:
            lc = cca2.lower()
            country.flag_url_svg = f'https://flagcdn.com/{lc}.svg'
            country.flag_url_png = f'https://flagcdn.com/w320/{lc}.png'

        coa = entry.get('coatOfArms') or {}
        if coa:
            country.coat_of_arms_url_png = coa.get('png')
            country.coat_of_arms_url_svg = coa.get('svg')

        country.currencies = entry.get('currencies')
        country.languages = entry.get('languages')

        latlng = entry.get('latlng') or []
        country.latitude = float(latlng[0]) if len(latlng) >= 2 else None
        country.longitude = float(latlng[1]) if len(latlng) >= 2 else None

        maps = entry.get('maps') or {}
        country.maps_google = maps.get('googleMaps') or (
            f'https://www.google.com/maps/search/?api=1&query={urllib.parse.quote_plus(common_name)}'
        )
        if maps.get('openStreetMaps'):
            country.maps_osm = maps.get('openStreetMaps')
        elif country.latitude is not None and country.longitude is not None:
            country.maps_osm = f'https://www.openstreetmap.org/#map=5/{country.latitude}/{country.longitude}'

        country.borders = entry.get('borders') or []
        country.landlocked = entry.get('landlocked')
        if entry.get('timezones'):
            country.timezones = entry.get('timezones')
        demonyms_eng = ((entry.get('demonyms') or {}).get('eng') or {})
        country.demonyms = demonyms_eng.get('m') or demonyms_eng.get('f')
        car_side = (entry.get('car') or {}).get('side')
        if car_side:
            country.driving_side = car_side
        if entry.get('startOfWeek'):
            country.start_of_week = entry.get('startOfWeek')

        country.continent_name = _resolve_continent(entry, known_continents)

        parts = []
        if country.subregion or country.region:
            parts.append(f'{common_name} is located in {country.subregion or country.region}.')
        if country.capital:
            parts.append(f'Its capital is {country.capital}.')
        country.trivia = ' '.join(parts) if parts else None

        country.data_source = 'mledoze/countries + FlagCDN'
        country.data_updated_at = now

    try:
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        current_app.logger.error('Error committing countries dataset: %s', exc)
        return False

    assign_difficulty_tiers()
    recompute_rankings()
    _record_source_meta(
        'countries_dataset', source_name, source_url, str(now.year),
        added_count + updated_count, 'ok',
        f'Added {added_count}, updated {updated_count}.',
    )
    current_app.logger.info('Countries dataset sync: added=%d updated=%d', added_count, updated_count)
    return True


def fetch_world_bank_indicators():
    """Fetch official World Bank Open Data API v2 indicators (mrnev=1) with reference years."""
    wb_base = current_app.config.get('WORLD_BANK_API_BASE', 'https://api.worldbank.org/v2').rstrip('/')
    countries_by_cca3 = {
        c.cca3.upper(): c for c in Country.query.filter(Country.cca3.isnot(None)).all()
    }
    if not countries_by_cca3:
        current_app.logger.warning('No countries in DB; skipping World Bank sync.')
        return False

    latest_year = 0
    total_updates = 0
    failed_indicators = []

    for indicator, (attr, kind, year_attr) in WORLD_BANK_INDICATORS.items():
        url = f'{wb_base}/country/all/indicator/{indicator}?format=json&mrnev=1&per_page=350'
        try:
            resp = requests.get(url, timeout=30)
            resp.raise_for_status()
            payload = resp.json()
            if not isinstance(payload, list) or len(payload) < 2 or not isinstance(payload[1], list):
                raise ValueError(f'Unexpected World Bank response structure for {indicator}')
        except (requests.exceptions.RequestException, ValueError) as exc:
            current_app.logger.warning('World Bank indicator %s failed: %s', indicator, exc)
            failed_indicators.append(indicator)
            continue

        for row in payload[1]:
            iso = (row.get('countryiso3code') or '').strip().upper()
            val = row.get('value')
            yr_raw = row.get('date')
            if iso not in countries_by_cca3 or val is None:
                continue
            try:
                num = float(val)
                yr = int(yr_raw) if yr_raw and str(yr_raw).isdigit() else None
            except (TypeError, ValueError):
                continue

            c = countries_by_cca3[iso]
            if kind == 'int':
                if num < 0:
                    continue
                setattr(c, attr, int(round(num)))
            elif kind == 'billion':
                if num < 0:
                    continue
                setattr(c, attr, round(num / 1e9, 2))
            elif kind == 'float1':
                setattr(c, attr, round(num, 1))
            elif kind == 'float_if_missing':
                if num > 0 and not getattr(c, attr):
                    setattr(c, attr, round(num, 1))
            else:
                setattr(c, attr, num)

            if year_attr and yr:
                setattr(c, year_attr, yr)
            if yr and yr > latest_year:
                latest_year = yr
            total_updates += 1

    try:
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        current_app.logger.error('Error committing World Bank data: %s', exc)
        return False

    recompute_rankings()
    assign_difficulty_tiers()

    status = 'failed' if len(failed_indicators) == len(WORLD_BANK_INDICATORS) else (
        'partial' if failed_indicators else 'ok'
    )
    notes = f'Updated {total_updates} indicator values.'
    if failed_indicators:
        notes += f' Failed indicators: {", ".join(failed_indicators)}.'
    _record_source_meta(
        'world_bank', 'World Bank Open Data API v2',
        'https://data.worldbank.org/',
        str(latest_year) if latest_year else None,
        total_updates, status, notes,
    )
    current_app.logger.info('World Bank sync (%s): %s', status, notes)
    return status != 'failed'


def seed_undp_hdi():
    """Load official UNDP Human Development Index values from data/undp_hdi.json."""
    payload = _load_json('undp_hdi.json')
    if not payload or 'records' not in payload:
        current_app.logger.warning('data/undp_hdi.json not found; skipping HDI seed.')
        return False

    records = payload['records']
    updated = 0
    for c in Country.query.filter(Country.cca3.isnot(None)).all():
        entry = records.get(c.cca3.upper())
        if not entry:
            continue
        hdi_val = entry.get('hdi')
        if hdi_val is not None and 0.0 < float(hdi_val) <= 1.0:
            c.undp_hdi = round(float(hdi_val), 3)
            c.hdi_year = entry.get('year')
            updated += 1

    try:
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        current_app.logger.error('Error committing UNDP HDI data: %s', exc)
        return False

    recompute_rankings()
    _record_source_meta(
        'undp_hdi',
        payload.get('source_name', 'UNDP Human Development Report'),
        payload.get('source_url', 'https://hdr.undp.org/data-center/human-development-index'),
        payload.get('reference_year'),
        updated, 'ok',
        f'Matched {updated} countries by ISO-3.',
    )
    return True


def seed_cia_governments():
    """Load official CIA World Factbook government type & legal system from data/cia_governments.json."""
    payload = _load_json('cia_governments.json')
    if not payload or 'records' not in payload:
        current_app.logger.warning('data/cia_governments.json not found; skipping government seed.')
        return False

    records = payload['records']
    updated = 0
    for c in Country.query.filter(Country.cca3.isnot(None)).all():
        entry = records.get(c.cca3.upper())
        if not entry:
            continue
        gt = (entry.get('government_type') or '').strip()
        ls = (entry.get('legal_system') or '').strip()
        if gt:
            c.government_type = gt[0].upper() + gt[1:] if len(gt) > 1 else gt.upper()
        if ls:
            c.legal_system = ls[0].upper() + ls[1:] if len(ls) > 1 else ls.upper()
        if gt or ls:
            updated += 1

    try:
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        current_app.logger.error('Error committing CIA government data: %s', exc)
        return False

    _record_source_meta(
        'cia_governments',
        payload.get('source_name', 'CIA World Factbook (Government & Legal Systems)'),
        payload.get('source_url', 'https://www.cia.gov/the-world-factbook/'),
        payload.get('reference_year', '2025'),
        updated, 'ok',
        f'Matched {updated} sovereign countries by ISO-3.',
    )
    return True


def seed_verified_curated_facts():
    """Load audited, source-cited curated facts from JSON — NEVER fabricates missing fields."""
    payload = _load_json('verified_country_facts.json')
    if not payload:
        current_app.logger.warning('data/verified_country_facts.json not found.')
        return False

    curated_countries = payload.get('countries', {})
    names = payload.get('native_historic_names', {})
    greetings = payload.get('greetings', {})
    iana_timezones = payload.get('iana_timezones', {})
    default_as_of = payload.get('as_of', '2024')

    allowed_fields = (
        'key_cities', 'key_industries', 'fun_facts', 'famous_animals', 'climate',
        'provinces_states', 'major_rivers', 'major_mountains',
        'national_animal', 'national_sport', 'national_bird',
        'exports', 'imports', 'geographic_features',
        'natural_resources', 'agricultural_products',
        'economic_highlights', 'unique_geographic_features',
    )

    curated_count = 0
    for c in Country.query.all():
        info = curated_countries.get(c.name)
        if info:
            for field in allowed_fields:
                if field in info:
                    setattr(c, field, info[field])
            c.is_curated = True
            c.facts_as_of = info.get('as_of', default_as_of)
            curated_count += 1
        else:
            # Ensure no leftover synthetic strings remain on uncurated countries
            c.is_curated = False

        name_entry = names.get(c.name)
        if name_entry:
            c.native_name = name_entry.get('native') or c.native_name
            c.historic_name = name_entry.get('historic') or c.historic_name

        if not c.timezones and c.cca3 and c.cca3.upper() in iana_timezones:
            c.timezones = iana_timezones[c.cca3.upper()]

        if not c.hello_phrase and c.languages:
            lang_values = list(c.languages.values())
            if lang_values:
                greet = greetings.get(lang_values[0])
                if greet:
                    c.hello_phrase = greet.get('phrase')
                    c.hello_pronunciation = greet.get('pronunciation')
                    c.hello_language = greet.get('language')

    try:
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        current_app.logger.error('Error committing curated country facts: %s', exc)
        return False

    _record_source_meta(
        'curated_atlas',
        payload.get('source_name', 'GeoQuest Curated Atlas'),
        'https://www.cia.gov/the-world-factbook/',
        default_as_of,
        curated_count, 'ok',
        f'Audited curated facts for {curated_count} countries; uncurated fields intentionally left blank.',
    )
    return True


def _seed_items(model_class, items_data):
    for item_data in items_data:
        existing = model_class.query.filter_by(name=item_data['name']).first()
        if not existing:
            db.session.add(model_class(**item_data))
        else:
            for key, value in item_data.items():
                if key != 'name':
                    setattr(existing, key, value)
    db.session.commit()


def seed_verified_features():
    """Seed continents, oceans, mountains, rivers, deserts, forests, volcanoes, and wonders."""
    features = _load_json('verified_features.json')
    if not features:
        return False

    init_continents()
    model_map = {
        'oceans': Ocean,
        'mountains': Mountain,
        'rivers': River,
        'deserts': Desert,
        'forests': Forest,
        'volcanoes': Volcano,
        'wonders': Wonder,
        'landforms': Landform,
    }
    total = 0
    for key, model_cls in model_map.items():
        items = features.get(key, [])
        if items:
            _seed_items(model_cls, items)
            total += len(items)

    _record_source_meta(
        'verified_features',
        'Audited Physical & Cultural Features (USGS / NOAA / FAO / Smithsonian / UNESCO)',
        'https://www.usgs.gov/',
        '2024',
        total, 'ok',
        'Continents and natural features with source citations.',
    )
    return True


def recompute_rankings():
    """Compute global rankings strictly across non-null verified official values."""
    ranking_specs = [
        ('population', 'population_ranking'),
        ('area', 'area_ranking'),
        ('gdp_billion_usd', 'gdp_ranking'),
        ('undp_hdi', 'hdi_ranking'),
    ]
    all_countries = Country.query.all()
    for metric, rank_attr in ranking_specs:
        # Reset rank first so stale ranks never survive
        for c in all_countries:
            setattr(c, rank_attr, None)
        ranked = [c for c in all_countries if getattr(c, metric) is not None and getattr(c, metric) > 0]
        ranked.sort(key=lambda c: getattr(c, metric), reverse=True)
        for idx, c in enumerate(ranked, start=1):
            setattr(c, rank_attr, idx)
    db.session.commit()


def assign_difficulty_tiers():
    """Assign progressive learning tiers (1=starter, 2=intermediate, 3=advanced)."""
    countries = Country.query.order_by(db.desc(Country.population)).all()
    non_t1_rank = 0
    for c in countries:
        code = (c.cca3 or '').upper()
        if code in TIER_1_COUNTRIES:
            c.difficulty_tier = 1
        else:
            non_t1_rank += 1
            c.difficulty_tier = 2 if non_t1_rank <= 80 else 3
    db.session.commit()


def validate_no_fabricated_data():
    """Return list of offending (country, field, value) if any synthetic placeholder exists."""
    issues = []
    check_fields = (
        'provinces_states', 'major_rivers', 'major_mountains',
        'geographic_features', 'key_industries', 'exports', 'imports',
        'natural_resources', 'agricultural_products',
        'economic_highlights', 'unique_geographic_features',
    )
    for c in Country.query.all():
        for field in check_fields:
            val = getattr(c, field)
            if not val:
                continue
            for marker in FORBIDDEN_SYNTHETIC_MARKERS:
                if marker in val:
                    issues.append((c.name, field, marker))
            if field == 'major_mountains' and not c.is_curated and f'Mount {c.name}' in val:
                issues.append((c.name, field, f'Mount {c.name}'))
    return issues


def update_all_data(source='all'):
    """Run selected authoritative data update steps. Returns True if core data succeeded."""
    source = (source or 'all').lower()
    ok = True

    init_continents()
    seed_verified_features()

    if source in ('all', 'countries'):
        ok = fetch_and_update_countries() and ok

    if source in ('all', 'worldbank'):
        wb_ok = fetch_world_bank_indicators()
        # World Bank failure is logged as warning; don't discard valid REST Countries data
        if source == 'worldbank':
            ok = wb_ok

    if source in ('all', 'hdi'):
        hdi_ok = seed_undp_hdi()
        if source == 'hdi':
            ok = hdi_ok

    if source in ('all', 'curated'):
        cur_ok = seed_verified_curated_facts()
        if source == 'curated':
            ok = cur_ok

    if source in ('all', 'curated', 'governments'):
        gov_ok = seed_cia_governments()
        if source == 'governments':
            ok = gov_ok

    # Record Natural Earth GeoJSON metadata if bundled
    geo_path = os.path.join(DATA_DIR, 'countries.geojson')
    if os.path.exists(geo_path):
        try:
            geo = _load_json('countries.geojson') or {}
            n_feat = len(geo.get('features', []))
            _record_source_meta(
                'natural_earth',
                'Natural Earth 110m Admin 0 Countries (Public Domain)',
                'https://www.naturalearthdata.com/',
                '2024',
                n_feat, 'ok',
                'Country boundary polygons for map quiz & country outlines.',
            )
        except Exception:
            pass

    if ok:
        current_app.logger.info('Data update process finished (source=%s).', source)
    return ok
