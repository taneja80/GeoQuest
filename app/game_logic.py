import random
import re
import uuid
from collections import deque
from datetime import date, timedelta

from sqlalchemy.exc import IntegrityError

from .models import (
    ActiveChallenge,
    CollectedCountry,
    ConceptMastery,
    Country,
    CountryMastery,
    DailyCompletion,
    Desert,
    Forest,
    MissionProgress,
    Mountain,
    Ocean,
    QuizAttempt,
    RegionProgress,
    River,
    User,
    UserAchievement,
    Volcano,
    Wonder,
    db,
    utcnow,
)

# ─────────────────────────────────────────────
# Constants & Mode Configs
# ─────────────────────────────────────────────

BASE_POINTS = 10
SPEED_BONUS = 5
HINT_COST = 0  # Supportive clues are free for learners!
REGION_UNLOCK_THRESHOLD = 10
DAILY_BONUS_XP = 25
DAILY_STREAK_BONUS = 5
MISSION_PASS_RATIO = 0.6
LEITNER_INTERVALS = [1, 3, 7, 14]

READING_LEVEL_MAX_TIER = {
    'explorer': 1,   # Ages 6-9: starter well-known countries
    'navigator': 2,  # Ages 10-13: starter + intermediate
    'scholar': 3,    # Ages 14+: all countries
}

QUIZ_MODES = {
    'practice': {
        'name': 'Explorer Practice',
        'icon': '🌱',
        'description': 'Untimed, unlimited lives, free 2-step clues. Learn at your own pace!',
        'lives': None,
        'timer_sec': 0,
        'xp_multiplier': 1.0,
        'question_limit': None,
        'category': 'learn',
    },
    'smart_review': {
        'name': 'Smart Review',
        'icon': '🧠',
        'description': 'Focuses on countries and concepts due for review with spaced repetition.',
        'lives': None,
        'timer_sec': 0,
        'xp_multiplier': 1.2,
        'question_limit': 10,
        'category': 'learn',
    },
    'classic': {
        'name': 'Classic',
        'icon': '🎮',
        'description': '3 lives, 15 s timer. Streaks & speed bonuses.',
        'lives': 3,
        'timer_sec': 15,
        'xp_multiplier': 1.0,
        'question_limit': None,
        'category': 'timed',
    },
    'lightning': {
        'name': 'Lightning Round',
        'icon': '⚡',
        'description': '10 questions, 8 seconds each. 1.5× XP!',
        'lives': 1,
        'timer_sec': 8,
        'xp_multiplier': 1.5,
        'question_limit': 10,
        'category': 'timed',
    },
    'survival': {
        'name': 'Survival',
        'icon': '🛡️',
        'description': 'One wrong answer ends the run. 2× XP!',
        'lives': 1,
        'timer_sec': 15,
        'xp_multiplier': 2.0,
        'question_limit': None,
        'category': 'timed',
    },
    'marathon': {
        'name': 'Marathon',
        'icon': '🏃',
        'description': '25 questions, untimed, unlimited lives. Track accuracy!',
        'lives': None,
        'timer_sec': 0,
        'xp_multiplier': 1.0,
        'question_limit': 25,
        'category': 'timed',
    },
}

QUESTION_TYPES = [
    'capital', 'flag', 'population', 'area', 'continent', 'language', 'landlocked',
    'neighbors', 'border_hop', 'climate', 'timezone', 'density', 'physical',
    'landform_visual', 'earth_systems', 'resources_economy',
]

QUESTION_TYPE_LABELS = {
    'capital': 'Capitals',
    'flag': 'Flags',
    'population': 'Population',
    'area': 'Land Area',
    'continent': 'Continents',
    'language': 'Languages',
    'landlocked': 'Coastlines',
    'neighbors': 'Borders & Neighbors',
    'border_hop': 'Spatial Routes',
    'climate': 'Climate & Latitude',
    'timezone': 'Time Zones',
    'density': 'Density & Scale',
    'physical': 'Landforms',
    'landform_visual': 'Visual Landforms',
    'earth_systems': 'Earth Systems & Core',
    'resources_economy': 'Resources & Economy',
    'map_quiz': 'Map Reading',
    'fact_match': 'Fact Match',
    'two_truths': 'Fact Checking',
    'comparison': 'Comparisons',
}

SKILL_TO_LEARN_SLUG = {
    'climate': 'climate-biomes',
    'timezone': 'timezones-rotation',
    'landlocked': 'borders-landlocked',
    'neighbors': 'borders-landlocked',
    'border_hop': 'borders-landlocked',
    'density': 'population-density',
    'population': 'population-density',
    'area': 'population-density',
    'physical': 'landforms-people',
    'landform_visual': 'borders-landlocked',
    'earth_systems': 'earth-core-atmosphere',
    'resources_economy': 'resources-global-economy',
    'continent': 'latitude-seasons',
}

AREA_ANCHORS = [
    (9_500_000, 'roughly the size of the United States or China'),
    (3_287_000, 'roughly the size of India'),
    (1_964_000, 'roughly the size of Mexico'),
    (1_000_000, 'roughly the size of Egypt'),
    (640_000, 'roughly the size of France'),
    (378_000, 'roughly the size of Japan or Germany'),
    (243_000, 'roughly the size of the United Kingdom'),
    (100_000, 'roughly the size of South Korea or Iceland'),
    (41_000, 'roughly the size of Switzerland or the Netherlands'),
    (730, 'roughly the size of Singapore'),
]

HANDLE_ADJECTIVES = [
    'Curious', 'Brave', 'Clever', 'Sunny', 'Swift', 'Bright', 'Happy',
    'Cosmic', 'Kind', 'Agile', 'Bold', 'Quiet', 'Calm', 'Starry', 'Wild',
]
HANDLE_ANIMALS = [
    'Panda', 'Falcon', 'Toucan', 'Otter', 'Koala', 'Fox', 'Dolphin',
    'Penguin', 'Lynx', 'Tiger', 'Owl', 'Whale', 'Badger', 'Puffin', 'Jaguar',
]


# ─────────────────────────────────────────────
# Kid-Safe Handles & ActiveChallenge Helpers
# ─────────────────────────────────────────────

def generate_kid_safe_handle(rng=None):
    r = rng or random
    for _ in range(30):
        candidate = f'{r.choice(HANDLE_ADJECTIVES)}{r.choice(HANDLE_ANIMALS)}{r.randint(10, 999)}'
        if not User.query.filter_by(display_name=candidate).first():
            return candidate
    return f'Explorer{uuid.uuid4().hex[:6]}'


def create_challenge(user_id, game_type, payload, ttl_minutes=60):
    """Persist an active question server-side and return the ActiveChallenge row."""
    now = utcnow()
    token = uuid.uuid4().hex
    ch = ActiveChallenge(
        token=token,
        user_id=user_id,
        game_type=game_type,
        payload_json=payload,
        issued_at=now,
        answered=False,
        expires_at=now + timedelta(minutes=ttl_minutes),
    )
    db.session.add(ch)
    db.session.commit()
    return ch


def get_valid_challenge(token, user_id, game_type=None, allow_answered=False):
    if not token:
        return None
    q = ActiveChallenge.query.filter_by(token=token, user_id=user_id)
    if game_type:
        q = q.filter_by(game_type=game_type)
    ch = q.first()
    if not ch:
        return None
    if not allow_answered and ch.answered:
        return None
    if ch.expires_at and ch.expires_at < utcnow():
        return None
    return ch


def cleanup_expired_challenges():
    cutoff = utcnow() - timedelta(hours=24)
    ActiveChallenge.query.filter(
        (ActiveChallenge.expires_at < cutoff) | ((ActiveChallenge.answered == True) & (ActiveChallenge.issued_at < cutoff))
    ).delete(synchronize_session=False)
    db.session.commit()


# ─────────────────────────────────────────────
# Formatting & Deterministic Selection Helpers
# ─────────────────────────────────────────────

def _format_pop(pop):
    if pop is None:
        return 'N/A'
    if pop >= 1_000_000_000:
        return f'{pop / 1_000_000_000:.2f} billion'
    if pop >= 1_000_000:
        return f'{pop / 1_000_000:.1f} million'
    return f'{int(pop):,}'


def _format_area(area):
    if area is None:
        return 'N/A'
    if area >= 1_000_000:
        return f'{area / 1_000_000:.2f} million km²'
    return f'{area:,.0f} km²'


def _area_anchor(area_km2):
    if not area_km2 or area_km2 <= 0:
        return None
    best = min(AREA_ANCHORS, key=lambda pair: abs(pair[0] - area_km2))
    ratio = area_km2 / best[0]
    if 0.65 <= ratio <= 1.45:
        return best[1]
    if ratio < 0.65 and area_km2 < 500:
        return 'smaller than many major cities'
    return None


def _parse_utc_offset(tz_str):
    """Parse strings like 'UTC+05:30', 'UTC-04:00', 'UTC' into float hours."""
    if not tz_str:
        return None
    s = tz_str.strip().upper()
    if s in ('UTC', 'UTC+00:00', 'UTC-00:00', 'Z'):
        return 0.0
    m = re.match(r'^UTC([+-])(\d{1,2})(?::?(\d{2}))?$', s)
    if not m:
        return None
    sign = 1.0 if m.group(1) == '+' else -1.0
    hours = int(m.group(2))
    mins = int(m.group(3) or 0)
    return sign * (hours + mins / 60.0)


def _format_utc(offset):
    sign = '+' if offset >= 0 else '-'
    total_mins = int(round(abs(offset) * 60))
    h, m = divmod(total_mins, 60)
    return f'UTC{sign}{h}' if m == 0 else f'UTC{sign}{h}:{m:02d}'


def _format_clock_from_noon(delta_hours):
    total_mins = int(round((12 * 60) + delta_hours * 60)) % (24 * 60)
    h24, m = divmod(total_mins, 60)
    suffix = 'AM' if h24 < 12 else 'PM'
    h12 = h24 % 12 or 12
    return f'{h12}:{m:02d} {suffix}'


def _base_country_query(continent_filter=None, tier_max=None):
    q = Country.query
    if continent_filter:
        if isinstance(continent_filter, (list, tuple, set)):
            q = q.filter(Country.continent_name.in_(list(continent_filter)))
        else:
            q = q.filter(Country.continent_name == continent_filter)
    if tier_max is not None and tier_max < 3:
        # Only apply tier filter if enough countries match in DB
        tiered = q.filter(Country.difficulty_tier <= tier_max)
        if tiered.count() >= 4:
            q = tiered
    return q


def _pick_rows(query, count, rng=None, exclude_id=None):
    """Select `count` rows deterministically when `rng` is provided."""
    if exclude_id is not None:
        query = query.filter(Country.id != exclude_id)
    rows = query.order_by(Country.id.asc()).all()
    if not rows:
        return []
    r = rng or random
    if len(rows) <= count:
        result = list(rows)
        r.shuffle(result)
        return result
    return r.sample(rows, count)


def _build_options(correct, wrong_pool, fallbacks, rng=None):
    r = rng or random
    options = []
    for item in wrong_pool:
        if item and item != correct and item not in options:
            options.append(item)
        if len(options) >= 3:
            break
    options.append(correct)
    for fb in fallbacks:
        if len(options) >= 4:
            break
        if fb and fb != correct and fb not in options:
            options.append(fb)
    options = list(dict.fromkeys(options))
    if correct not in options:
        if len(options) >= 4:
            options[r.randint(0, 3)] = correct
        else:
            options.append(correct)
    r.shuffle(options)
    return options[:4]


# ─────────────────────────────────────────────
# Explanations & Scaffolded Clues
# ─────────────────────────────────────────────

def build_explanation(q_data):
    """Return a concise, kid-friendly explanation dict for any answered question."""
    q_type = q_data.get('type', '')
    cid = q_data.get('country_id')
    country = db.session.get(Country, cid) if cid else None
    learn_slug = SKILL_TO_LEARN_SLUG.get(q_type)
    compare_anchor = None

    if q_data.get('explanation_text'):
        text = q_data['explanation_text']
        compare_anchor = q_data.get('compare_anchor')
    elif q_type == 'capital' and country:
        extra = f' It is located in {country.subregion or country.continent_name}.' if (country.subregion or country.continent_name) else ''
        text = f'{country.capital} is the capital of {country.name}.{extra}'
    elif q_type == 'flag' and country:
        extra = f' Its capital is {country.capital}' if country.capital else ''
        cont = f' in {country.continent_name}' if country.continent_name else ''
        text = f'That is the flag of {country.name}.{extra}{cont}.'
    elif q_type == 'continent' and country:
        sub = f' ({country.subregion})' if country.subregion else ''
        text = f'{country.name} is located in {country.continent_name}{sub}.'
    elif q_type == 'language' and country:
        all_langs = ', '.join(list((country.languages or {}).values())[:3])
        text = f'{q_data["correct_answer"]} is spoken in {country.name}. Languages listed: {all_langs}.'
    elif q_type == 'landlocked' and country:
        if country.landlocked:
            nb = len(country.borders or [])
            text = f'{country.name} is landlocked — surrounded on all sides by {nb} neighboring countries with no direct ocean coastline.'
        else:
            text = f'{country.name} has a coastline touching an ocean or major sea, allowing direct sea trade and coastal ports.'
    elif q_type == 'population' and country:
        yr = f' ({country.population_year})' if country.population_year else ''
        text = f'{country.name} has about {_format_pop(country.population)} people{yr}.'
    elif q_type == 'area' and country:
        text = f'{country.name} covers {_format_area(country.area)}.'
        compare_anchor = _area_anchor(country.area)
    else:
        text = f'The correct answer is {q_data.get("correct_answer", "")}.'

    return {
        'text': text,
        'compare_anchor': compare_anchor,
        'learn_slug': learn_slug,
        'country_name': country.name if country else None,
        'country_url': f'/country/{country.name}' if country else None,
    }


def build_reasoning_clue(q_data):
    """Build a deductive geography clue (Step 1) that teaches how to reason out the answer."""
    if q_data.get('clue_text'):
        return q_data['clue_text']
    q_type = q_data.get('type', '')
    cid = q_data.get('country_id')
    country = db.session.get(Country, cid) if cid else None
    if not country:
        return 'Think about the region and compare the clues carefully!'

    if q_type == 'capital':
        cap = country.capital or ''
        parts = []
        if country.continent_name:
            parts.append(f'in {country.continent_name}')
        if cap:
            parts.append(f'starts with "{cap[0]}" ({len(cap)} letters)')
        return f'Clue: {country.name} is ' + ', and its capital '.join(parts) + '.'
    if q_type == 'flag':
        hints = []
        if country.continent_name:
            hints.append(f'it is in {country.continent_name}')
        if country.capital:
            hints.append(f'its capital is {country.capital}')
        return 'Clue: ' + ' and '.join(hints).capitalize() + '.' if hints else 'Look closely at the flag colors and symbols!'
    if q_type == 'continent':
        if country.subregion:
            return f'Clue: This country is in the {country.subregion} subregion.'
        if country.latitude is not None:
            hemi = 'Northern' if country.latitude >= 0 else 'Southern'
            return f'Clue: It sits in the {hemi} Hemisphere.'
    if q_type == 'landlocked':
        nb = len(country.borders or [])
        if nb == 0:
            return 'Clue: This country has NO land borders with other countries.'
        return f'Clue: This country shares land borders with {nb} neighbor(s).'
    if q_type == 'climate' and country.latitude is not None:
        return f'Clue: {country.name} is near latitude {abs(country.latitude):.0f}° {"N" if country.latitude >= 0 else "S"}.'
    if q_type == 'neighbors' and country.continent_name:
        return f'Clue: Look mentally at the map of {country.subregion or country.continent_name}.'
    if q_type == 'border_hop':
        return 'Clue: Think about which large country links the two places on the map.'
    if q_type == 'timezone':
        return 'Clue: East is ahead of UTC (+), and West is behind UTC (−).'
    if q_type == 'density':
        return 'Clue: Density = Population ÷ Land Area. Small countries with many people rank highest!'
    return f'Clue: Think about {country.name} in {country.subregion or country.continent_name or "the world"}.'


# ─────────────────────────────────────────────
# Question Generators (deterministic-friendly & filterable)
# ─────────────────────────────────────────────

def generate_capital_quiz_question(rng=None, target_country=None, continent_filter=None, tier_max=None):
    r = rng or random
    if target_country and target_country.capital:
        country = target_country
    else:
        q = _base_country_query(continent_filter, tier_max).filter(
            Country.capital.isnot(None), Country.capital != ''
        )
        picked = _pick_rows(q, 1, rng=r)
        if not picked:
            return None
        country = picked[0]

    wrong_q = Country.query.filter(Country.capital.isnot(None), Country.capital != '')
    if continent_filter:
        same_cont = _base_country_query(continent_filter, None).filter(
            Country.capital.isnot(None), Country.capital != ''
        )
        wrong = _pick_rows(same_cont, 3, rng=r, exclude_id=country.id)
        if len(wrong) < 3:
            wrong += _pick_rows(wrong_q, 3 - len(wrong), rng=r, exclude_id=country.id)
    else:
        wrong = _pick_rows(wrong_q, 3, rng=r, exclude_id=country.id)

    options = _build_options(
        country.capital,
        [c.capital for c in wrong],
        ['London', 'Paris', 'Berlin', 'Tokyo', 'Cairo'],
        rng=r,
    )
    return {
        'id': f'capital_{country.id}',
        'country_id': country.id,
        'type': 'capital',
        'difficulty': country.difficulty_tier or 1,
        'question_text': f'What is the capital of {country.name}?',
        'image_url': None,
        'options': options,
        'correct_answer': country.capital,
    }


def generate_flag_quiz_question(rng=None, target_country=None, continent_filter=None, tier_max=None):
    r = rng or random
    if target_country and (target_country.flag_url_svg or target_country.flag_url_png):
        country = target_country
    else:
        q = _base_country_query(continent_filter, tier_max).filter(
            (Country.flag_url_svg.isnot(None)) | (Country.flag_url_png.isnot(None))
        )
        picked = _pick_rows(q, 1, rng=r)
        if not picked:
            return None
        country = picked[0]

    wrong_q = _base_country_query(continent_filter, tier_max)
    wrong = _pick_rows(wrong_q, 3, rng=r, exclude_id=country.id)
    if len(wrong) < 3:
        wrong += _pick_rows(Country.query, 3 - len(wrong), rng=r, exclude_id=country.id)

    options = _build_options(
        country.name,
        [c.name for c in wrong],
        ['France', 'Germany', 'Japan', 'Brazil', 'Egypt'],
        rng=r,
    )
    return {
        'id': f'flag_{country.id}',
        'country_id': country.id,
        'type': 'flag',
        'difficulty': country.difficulty_tier or 1,
        'question_text': 'Which country does this flag belong to?',
        'image_url': country.flag_url_svg or country.flag_url_png,
        'image_alt': 'Mystery country flag to identify',
        'options': options,
        'correct_answer': country.name,
    }


def generate_population_quiz_question(rng=None, target_country=None, continent_filter=None, tier_max=None):
    r = rng or random
    q = _base_country_query(continent_filter, tier_max).filter(Country.population > 0)
    countries = _pick_rows(q, 4, rng=r)
    if target_country and target_country.population and target_country.id not in [c.id for c in countries]:
        countries = [target_country] + countries[:3]
    if len(countries) < 2:
        return None
    # Avoid ties for max population
    pops = [c.population for c in countries]
    if len(set(pops)) < len(pops):
        return None
    correct = max(countries, key=lambda c: c.population)
    options = [c.name for c in countries]
    r.shuffle(options)
    yr = f' ({correct.population_year})' if correct.population_year else ''
    return {
        'id': f'population_{correct.id}',
        'country_id': correct.id,
        'type': 'population',
        'difficulty': 2,
        'question_text': 'Which of these countries has the largest population?',
        'image_url': None,
        'options': options,
        'correct_answer': correct.name,
        'explanation_text': (
            f'{correct.name} is the largest here with about {_format_pop(correct.population)} people{yr}. '
            + ' | '.join(f'{c.name}: {_format_pop(c.population)}' for c in sorted(countries, key=lambda x: x.population, reverse=True))
        ),
    }


def generate_area_quiz_question(rng=None, target_country=None, continent_filter=None, tier_max=None):
    r = rng or random
    q = _base_country_query(continent_filter, tier_max).filter(Country.area > 0)
    countries = _pick_rows(q, 4, rng=r)
    if target_country and target_country.area and target_country.id not in [c.id for c in countries]:
        countries = [target_country] + countries[:3]
    if len(countries) < 2:
        return None
    correct = max(countries, key=lambda c: c.area)
    options = [c.name for c in countries]
    r.shuffle(options)
    return {
        'id': f'area_{correct.id}',
        'country_id': correct.id,
        'type': 'area',
        'difficulty': 2,
        'question_text': 'Which of these countries is the largest by land area?',
        'image_url': None,
        'options': options,
        'correct_answer': correct.name,
        'compare_anchor': _area_anchor(correct.area),
        'explanation_text': (
            f'{correct.name} is the largest by area at {_format_area(correct.area)}. '
            + ' | '.join(f'{c.name}: {_format_area(c.area)}' for c in sorted(countries, key=lambda x: x.area, reverse=True))
        ),
    }


def generate_continent_quiz_question(rng=None, target_country=None, continent_filter=None, tier_max=None):
    r = rng or random
    if target_country and target_country.continent_name:
        country = target_country
    else:
        q = _base_country_query(continent_filter, tier_max).filter(Country.continent_name.isnot(None))
        picked = _pick_rows(q, 1, rng=r)
        if not picked:
            return None
        country = picked[0]

    all_continents = [
        'Africa', 'Antarctica', 'Asia', 'Europe',
        'North America', 'Oceania', 'South America',
    ]
    options = _build_options(
        country.continent_name,
        [c for c in all_continents if c != country.continent_name],
        [],
        rng=r,
    )
    return {
        'id': f'continent_{country.id}',
        'country_id': country.id,
        'type': 'continent',
        'difficulty': 1,
        'question_text': f'Which continent is {country.name} located in?',
        'image_url': country.flag_url_svg or country.flag_url_png,
        'image_alt': f'Flag of {country.name}',
        'options': options,
        'correct_answer': country.continent_name,
    }


def generate_language_quiz_question(rng=None, target_country=None, continent_filter=None, tier_max=None):
    r = rng or random
    if target_country and target_country.languages:
        country = target_country
    else:
        q = _base_country_query(continent_filter, tier_max).filter(Country.languages.isnot(None))
        picked = _pick_rows(q, 1, rng=r)
        if not picked:
            return None
        country = picked[0]

    langs = [v for v in (country.languages or {}).values() if v]
    if not langs:
        return None
    correct_lang = r.choice(sorted(langs))

    others = _pick_rows(Country.query.filter(Country.languages.isnot(None)), 10, rng=r, exclude_id=country.id)
    wrong_langs = []
    for o in others:
        for l in (o.languages or {}).values():
            if l and l != correct_lang and l not in langs and l not in wrong_langs:
                wrong_langs.append(l)
        if len(wrong_langs) >= 3:
            break

    options = _build_options(
        correct_lang,
        wrong_langs,
        ['English', 'French', 'Spanish', 'Arabic', 'Mandarin Chinese'],
        rng=r,
    )
    return {
        'id': f'language_{country.id}',
        'country_id': country.id,
        'type': 'language',
        'difficulty': 2,
        'question_text': f'Which language is officially spoken in {country.name}?',
        'image_url': country.flag_url_svg or country.flag_url_png,
        'image_alt': f'Flag of {country.name}',
        'options': options,
        'correct_answer': correct_lang,
    }


def generate_landlocked_quiz_question(rng=None, target_country=None, continent_filter=None, tier_max=None):
    r = rng or random
    if target_country and target_country.landlocked is not None:
        country = target_country
    else:
        q = _base_country_query(continent_filter, tier_max).filter(Country.landlocked.isnot(None))
        picked = _pick_rows(q, 1, rng=r)
        if not picked:
            return None
        country = picked[0]

    correct = 'Landlocked' if country.landlocked else 'Has a Coastline'
    options = ['Landlocked', 'Has a Coastline']
    r.shuffle(options)
    return {
        'id': f'landlocked_{country.id}',
        'country_id': country.id,
        'type': 'landlocked',
        'difficulty': 1,
        'question_text': f'Is {country.name} landlocked or does it have a coastline?',
        'image_url': country.flag_url_svg or country.flag_url_png,
        'image_alt': f'Flag of {country.name}',
        'options': options,
        'correct_answer': correct,
    }


# ─── New Conceptual "Why & How" Generators ───

def generate_neighbor_quiz_question(rng=None, target_country=None, continent_filter=None, tier_max=None):
    """Spatial mental-map question: Which country shares a land border with X?"""
    r = rng or random
    all_countries = Country.query.filter(Country.cca3.isnot(None)).all()
    by_cca3 = {c.cca3.upper(): c for c in all_countries}
    candidates = [
        c for c in _base_country_query(continent_filter, tier_max).filter(Country.borders.isnot(None)).all()
        if c.borders and any(b.upper() in by_cca3 for b in c.borders)
    ]
    if target_country and target_country.borders and any(b.upper() in by_cca3 for b in target_country.borders):
        country = target_country
    elif candidates:
        candidates.sort(key=lambda c: c.id)
        country = r.choice(candidates)
    else:
        return None

    neighbor_codes = {b.upper() for b in (country.borders or []) if b.upper() in by_cca3}
    correct_nb = by_cca3[r.choice(sorted(neighbor_codes))]

    non_neighbors = [
        c.name for c in all_countries
        if c.id != country.id and c.cca3.upper() not in neighbor_codes
    ]
    r.shuffle(non_neighbors)
    options = _build_options(correct_nb.name, non_neighbors[:3], ['Australia', 'Japan', 'Iceland'], rng=r)
    all_nb_names = sorted(by_cca3[code].name for code in neighbor_codes)
    return {
        'id': f'neighbors_{country.id}',
        'country_id': country.id,
        'type': 'neighbors',
        'difficulty': 2,
        'question_text': f'Which country shares a land border with {country.name}?',
        'image_url': None,
        'options': options,
        'correct_answer': correct_nb.name,
        'explanation_text': (
            f'{country.name} shares a land border with {correct_nb.name}. '
            f'All listed neighbors ({len(all_nb_names)}): {", ".join(all_nb_names[:6])}'
            + ('…' if len(all_nb_names) > 6 else '.')
        ),
    }


def generate_border_hop_quiz_question(rng=None, target_country=None, continent_filter=None, tier_max=None):
    """BFS border-graph reasoning: Traveling overland from A to C, which country sits directly between them?"""
    r = rng or random
    all_countries = Country.query.filter(Country.cca3.isnot(None)).all()
    by_cca3 = {c.cca3.upper(): c for c in all_countries}
    adj = {}
    for c in all_countries:
        adj[c.cca3.upper()] = sorted(b.upper() for b in (c.borders or []) if b.upper() in by_cca3)

    pool = sorted(
        [c for c in _base_country_query(continent_filter, tier_max).all() if c.cca3 and len(adj.get(c.cca3.upper(), [])) >= 2],
        key=lambda c: c.id,
    )
    if target_country and target_country.cca3 and len(adj.get(target_country.cca3.upper(), [])) >= 2:
        middle_pool = [target_country]
    else:
        middle_pool = pool
    r.shuffle(middle_pool)

    for mid in middle_pool[:15]:
        mid_code = mid.cca3.upper()
        nbs = adj[mid_code]
        # Find two neighbors (a, c) of mid that do NOT border each other directly
        for i in range(len(nbs)):
            for j in range(i + 1, len(nbs)):
                a, c_code = nbs[i], nbs[j]
                if c_code in adj.get(a, []):
                    continue
                # Verify shortest path via BFS is length 2 and passes through mid (prefer clear bridges)
                ca, cc = by_cca3[a], by_cca3[c_code]
                non_rel = [
                    x.name for x in all_countries
                    if x.cca3.upper() not in {mid_code, a, c_code} and x.cca3.upper() not in adj.get(a, [])
                ]
                r.shuffle(non_rel)
                if len(non_rel) < 3:
                    continue
                options = _build_options(mid.name, non_rel[:3], ['Australia', 'Japan', 'Brazil'], rng=r)
                return {
                    'id': f'border_hop_{mid.id}',
                    'country_id': mid.id,
                    'type': 'border_hop',
                    'difficulty': 3,
                    'question_text': f'If you travel overland from {ca.name} to {cc.name}, which country connects them directly?',
                    'image_url': None,
                    'options': options,
                    'correct_answer': mid.name,
                    'explanation_text': (
                        f'{mid.name} borders both {ca.name} and {cc.name}, forming a direct land bridge '
                        f'between them ({ca.name} → {mid.name} → {cc.name}).'
                    ),
                }
    return None


def generate_climate_hemisphere_quiz_question(rng=None, target_country=None, continent_filter=None, tier_max=None):
    """Latitude -> Climate Zone or Northern/Southern Hemisphere opposite-season reasoning."""
    r = rng or random
    if target_country and target_country.latitude is not None:
        country = target_country
    else:
        q = _base_country_query(continent_filter, tier_max).filter(Country.latitude.isnot(None))
        picked = _pick_rows(q, 1, rng=r)
        if not picked:
            return None
        country = picked[0]

    lat = float(country.latitude)
    abs_lat = abs(lat)
    ask_season = r.random() < 0.45 and abs_lat >= 15

    if ask_season:
        season = 'Summer' if lat >= 0 else 'Winter'
        options = ['Summer', 'Winter']
        hemi = 'Northern' if lat >= 0 else 'Southern'
        return {
            'id': f'climate_{country.id}',
            'country_id': country.id,
            'type': 'climate',
            'difficulty': 2,
            'question_text': f'In July, what season is it in most of {country.name}?',
            'image_url': None,
            'options': options,
            'correct_answer': season,
            'explanation_text': (
                f'{country.name} sits around {abs_lat:.1f}° {"N" if lat >= 0 else "S"} in the {hemi} Hemisphere. '
                f'Because Earth tilts on its axis, July is {season.lower()} there!'
            ),
        }

    if abs_lat <= 23.4366:
        zone = 'Tropical Zone'
        why = 'between the Tropic of Cancer (23.4°N) and Tropic of Capricorn (23.4°S)'
    elif abs_lat <= 66.5634:
        zone = 'Temperate Zone'
        why = 'between 23.4° and 66.6° latitude, where sunlight shifts with four seasons'
    else:
        zone = 'Polar Zone'
        why = 'beyond 66.6° latitude near Earth’s poles'

    options = ['Tropical Zone', 'Temperate Zone', 'Polar Zone']
    r.shuffle(options)
    return {
        'id': f'climate_{country.id}',
        'country_id': country.id,
        'type': 'climate',
        'difficulty': 2,
        'question_text': f'Based on its latitude ({abs_lat:.1f}° {"N" if lat >= 0 else "S"}), which climate zone is most of {country.name} in?',
        'image_url': None,
        'options': options,
        'correct_answer': zone,
        'explanation_text': f'At {abs_lat:.1f}° latitude, {country.name} lies in the {zone} — {why}.',
    }


def generate_timezone_quiz_question(rng=None, target_country=None, continent_filter=None, tier_max=None):
    """Earth-rotation & UTC offset reasoning."""
    r = rng or random
    candidates = []
    for c in _base_country_query(continent_filter, tier_max).filter(Country.timezones.isnot(None)).order_by(Country.id.asc()).all():
        tzs = c.timezones or []
        if len(tzs) == 1:
            off = _parse_utc_offset(tzs[0])
            if off is not None and off == int(off):
                candidates.append((c, off))
    if len(candidates) < 2:
        return None

    r.shuffle(candidates)
    c1, off1 = candidates[0]
    if target_country:
        match = next(((c, o) for c, o in candidates if c.id == target_country.id), None)
        if match:
            c1, off1 = match

    pair = next(((c, o) for c, o in candidates if c.id != c1.id and abs(o - off1) >= 2 and abs(o - off1) <= 11), None)
    if not pair:
        return None
    c2, off2 = pair
    diff = off2 - off1
    correct_time = _format_clock_from_noon(diff)
    wrong_times = [
        _format_clock_from_noon(-diff),
        _format_clock_from_noon(diff + 3),
        _format_clock_from_noon(diff - 3),
    ]
    options = _build_options(correct_time, wrong_times, ['6:00 AM', '9:00 PM', '3:00 PM', '12:00 AM'], rng=r)
    direction = 'ahead of' if diff > 0 else 'behind'
    return {
        'id': f'timezone_{c2.id}',
        'country_id': c2.id,
        'type': 'timezone',
        'difficulty': 3,
        'question_text': (
            f'If it is 12:00 PM noon in {c1.name} ({_format_utc(off1)}), '
            f'what time is it in {c2.name} ({_format_utc(off2)})?'
        ),
        'image_url': None,
        'options': options,
        'correct_answer': correct_time,
        'explanation_text': (
            f'{c2.name} ({_format_utc(off2)}) is {abs(int(diff))} hours {direction} {c1.name} ({_format_utc(off1)}), '
            f'so 12:00 PM becomes {correct_time}. Earth rotates 15° of longitude every hour!'
        ),
    }


def generate_density_scale_quiz_question(rng=None, target_country=None, continent_filter=None, tier_max=None):
    """Compare population density or World Bank forest cover % between two countries."""
    r = rng or random
    q = _base_country_query(continent_filter, tier_max).filter(Country.population > 0, Country.area > 0)
    use_forest = r.random() < 0.35

    if use_forest:
        fq = q.filter(Country.forest_area_pct.isnot(None))
        pair = _pick_rows(fq, 2, rng=r)
        if len(pair) == 2 and abs((pair[0].forest_area_pct or 0) - (pair[1].forest_area_pct or 0)) >= 5:
            winner = max(pair, key=lambda c: c.forest_area_pct)
            loser = pair[1] if pair[0].id == winner.id else pair[0]
            opts = [pair[0].name, pair[1].name]
            r.shuffle(opts)
            return {
                'id': f'density_{winner.id}',
                'country_id': winner.id,
                'type': 'density',
                'difficulty': 2,
                'question_text': 'Which country has a higher percentage of its land covered by forest?',
                'image_url': None,
                'options': opts,
                'correct_answer': winner.name,
                'explanation_text': (
                    f'{winner.name} is {winner.forest_area_pct:.1f}% forested compared to '
                    f'{loser.forest_area_pct:.1f}% in {loser.name} (World Bank Open Data).'
                ),
            }

    pair = _pick_rows(q, 2, rng=r)
    if len(pair) < 2:
        return None
    d0 = pair[0].population_density or 0
    d1 = pair[1].population_density or 0
    if d0 == d1 or abs(d0 - d1) < 5:
        return None
    winner = pair[0] if d0 > d1 else pair[1]
    loser = pair[1] if d0 > d1 else pair[0]
    opts = [pair[0].name, pair[1].name]
    r.shuffle(opts)
    return {
        'id': f'density_{winner.id}',
        'country_id': winner.id,
        'type': 'density',
        'difficulty': 2,
        'question_text': 'Which country is MORE densely populated (more people per km²)?',
        'image_url': None,
        'options': opts,
        'correct_answer': winner.name,
        'explanation_text': (
            f'Density = Population ÷ Area. {winner.name} averages {winner.population_density:,.1f} people/km² '
            f'vs. {loser.population_density:,.1f} people/km² in {loser.name}.'
        ),
    }


def generate_physical_connection_quiz_question(rng=None):
    """Connect real mountains, rivers, deserts, oceans, forests, volcanoes, and wonders to locations."""
    r = rng or random
    pools = [
        (Mountain, 'location', 'Where is the mountain "{name}" located?', '{name} ({val}) is located in {loc}.'),
        (River, 'location', 'Which region or country is home to the {name} River?', 'The {name} River ({val}) flows through {loc}.'),
        (Desert, 'location', 'Where is the {name} located?', 'The {name} ({val}) is in {loc}.'),
        (Wonder, 'location', 'Where can you visit {name}?', '{name} is located in {loc}.'),
        (Volcano, 'location', 'Where is the volcano {name} located?', '{name} is located in {loc}.'),
    ]
    r.shuffle(pools)
    for model_cls, loc_attr, q_tmpl, exp_tmpl in pools:
        items = model_cls.query.order_by(model_cls.id.asc()).all()
        items = [x for x in items if getattr(x, loc_attr, None)]
        if len(items) < 4:
            continue
        target = r.choice(items)
        correct_loc = getattr(target, loc_attr)
        wrong_locs = list({getattr(x, loc_attr) for x in items if getattr(x, loc_attr) != correct_loc})
        r.shuffle(wrong_locs)
        options = _build_options(
            correct_loc,
            wrong_locs[:3],
            ['Australia', 'Brazil', 'Canada', 'Japan'],
            rng=r,
        )
        metric = ''
        if hasattr(target, 'elevation_m') and target.elevation_m:
            metric = f'{target.elevation_m:,} m'
        elif hasattr(target, 'length_km') and target.length_km:
            metric = f'{target.length_km:,} km'
        elif hasattr(target, 'area_sq_km') and target.area_sq_km:
            metric = _format_area(target.area_sq_km)
        return {
            'id': f'physical_{model_cls.__tablename__}_{target.id}',
            'country_id': None,
            'type': 'physical',
            'difficulty': 2,
            'question_text': q_tmpl.format(name=target.name),
            'image_url': None,
            'options': options,
            'correct_answer': correct_loc,
            'explanation_text': exp_tmpl.format(name=target.name, val=metric, loc=correct_loc) + (
                f' {target.description}' if target.description else ''
            ),
        }
    return None


# ─── v3 Visual, Earth Systems & Economic Generators ───

def generate_landform_visual_quiz_question(rng=None, tier_max=None):
    """Visual SVG cross-section quiz: identify landforms from textbook diagrams."""
    from .earth_content import LANDFORM_GUIDE
    r = rng or random
    guide = [g for g in LANDFORM_GUIDE if g['key'] != 'lat_lng_grid']
    if not guide:
        return None
    item = r.choice(guide)
    wrong = [g['name'] for g in guide if g['key'] != item['key']]
    r.shuffle(wrong)
    options = _build_options(item['name'], wrong[:3], ['River Delta', 'Fjord', 'Rain Shadow'], rng=r)
    return {
        'id': f'landform_visual_{item["key"]}',
        'country_id': None,
        'type': 'landform_visual',
        'difficulty': 1,
        'diagram_key': item['key'],
        'diagram_caption': 'Study this geographic cross-section / top-down diagram.',
        'question_text': 'Which geographic landform or process is shown in this diagram?',
        'image_url': None,
        'options': options,
        'correct_answer': item['name'],
        'clue_text': f'Clue: {item["short_definition"]}',
        'explanation_text': f'{item["name"]}: {item["how_it_forms"]} {item["key_distinction"]}',
    }


def generate_earth_systems_quiz_question(rng=None, tier_max=None):
    """Source-cited NASA/USGS/NOAA quiz on core, geodynamo, rotation, atmosphere & plate tectonics."""
    from .earth_content import EARTH_QUIZ_BANK
    r = rng or random
    pool = [q for q in EARTH_QUIZ_BANK if (tier_max is None or q.get('difficulty', 1) <= tier_max)]
    if not pool:
        pool = list(EARTH_QUIZ_BANK)
    if not pool:
        return None
    item = r.choice(pool)
    opts = list(item['options'])
    r.shuffle(opts)
    return {
        'id': f'earth_systems_{item["id"]}',
        'country_id': None,
        'type': 'earth_systems',
        'difficulty': item.get('difficulty', 2),
        'diagram_key': item.get('diagram_key'),
        'diagram_caption': 'Reference diagram (NASA / USGS / NOAA).',
        'question_text': item['question_text'],
        'image_url': None,
        'options': opts,
        'correct_answer': item['correct_answer'],
        'clue_text': item.get('clue_text'),
        'explanation_text': item.get('explanation_text'),
    }


def generate_resources_economy_quiz_question(rng=None, target_country=None, continent_filter=None, tier_max=None):
    """Analytical quiz grounded strictly in verified World Bank sector data & curated resources."""
    r = rng or random
    base_q = _base_country_query(continent_filter, tier_max)

    # Prefer World Bank sector share question if data exists
    sector_pool = [
        c for c in base_q.filter(
            Country.gdp_agri_pct.isnot(None),
            Country.gdp_industry_pct.isnot(None),
            Country.gdp_services_pct.isnot(None),
        ).all()
    ]
    resource_pool = [
        c for c in base_q.filter(Country.natural_resources.isnot(None)).all()
    ]

    choices = []
    if sector_pool:
        choices.append('sector')
    if len(resource_pool) >= 4:
        choices.append('resource')
    if not choices:
        return None

    mode = r.choice(choices)
    if mode == 'sector':
        c = target_country if (target_country in sector_pool) else r.choice(sorted(sector_pool, key=lambda x: x.id))
        shares = [
            ('Services (Tertiary)', c.gdp_services_pct),
            ('Industry & Manufacturing (Secondary)', c.gdp_industry_pct),
            ('Agriculture, Forestry & Fishing (Primary)', c.gdp_agri_pct),
        ]
        shares.sort(key=lambda pair: pair[1], reverse=True)
        # Avoid exact ties
        if shares[0][1] == shares[1][1]:
            return None
        correct = shares[0][0]
        opts = [p[0] for p in shares]
        r.shuffle(opts)
        yr = f' ({c.economy_data_year})' if c.economy_data_year else ''
        return {
            'id': f'resources_economy_sec_{c.id}',
            'country_id': c.id,
            'type': 'resources_economy',
            'difficulty': 2,
            'question_text': f'According to World Bank data{yr}, which economic sector contributes the largest share of {c.name}’s GDP?',
            'image_url': c.flag_url_svg or c.flag_url_png,
            'image_alt': f'Flag of {c.name}',
            'options': opts,
            'correct_answer': correct,
            'clue_text': f'Clue: Compare primary (farming/extraction), secondary (manufacturing), and tertiary (finance, tech, trade) roles in {c.name}.',
            'explanation_text': (
                f'World Bank sector shares for {c.name}{yr}: '
                f'Services {c.gdp_services_pct:.1f}%, Industry {c.gdp_industry_pct:.1f}%, Agriculture {c.gdp_agri_pct:.1f}%.'
            ),
        }

    # Natural resources matching question
    c = target_country if (target_country in resource_pool) else r.choice(sorted(resource_pool, key=lambda x: x.id))
    primary_mat = c.natural_resources.split(',')[0].strip()
    wrong_countries = [
        o.name for o in sorted(resource_pool, key=lambda x: x.id)
        if o.id != c.id and primary_mat.lower() not in (o.natural_resources or '').lower()
    ]
    if len(wrong_countries) < 3:
        return None
    r.shuffle(wrong_countries)
    options = _build_options(c.name, wrong_countries[:3], ['Japan', 'Singapore', 'Switzerland'], rng=r)
    return {
        'id': f'resources_economy_res_{c.id}',
        'country_id': c.id,
        'type': 'resources_economy',
        'difficulty': 2,
        'question_text': f'Which of these countries is well known for the natural resource "{primary_mat}"?',
        'image_url': None,
        'options': options,
        'correct_answer': c.name,
        'clue_text': f'Clue: This country is located in {c.subregion or c.continent_name}.',
        'explanation_text': f'{c.name}’s key natural resources include: {c.natural_resources}.',
    }


TYPE_GEN_MAP = {
    'capital': generate_capital_quiz_question,
    'flag': generate_flag_quiz_question,
    'population': generate_population_quiz_question,
    'area': generate_area_quiz_question,
    'continent': generate_continent_quiz_question,
    'language': generate_language_quiz_question,
    'landlocked': generate_landlocked_quiz_question,
    'neighbors': generate_neighbor_quiz_question,
    'border_hop': generate_border_hop_quiz_question,
    'climate': generate_climate_hemisphere_quiz_question,
    'timezone': generate_timezone_quiz_question,
    'density': generate_density_scale_quiz_question,
    'physical': generate_physical_connection_quiz_question,
    'landform_visual': generate_landform_visual_quiz_question,
    'earth_systems': generate_earth_systems_quiz_question,
    'resources_economy': generate_resources_economy_quiz_question,
}

STANDARD_GENERATORS = [
    generate_capital_quiz_question,
    generate_flag_quiz_question,
    generate_population_quiz_question,
    generate_area_quiz_question,
    generate_continent_quiz_question,
    generate_language_quiz_question,
    generate_landlocked_quiz_question,
]

COMPREHENSION_GENERATORS = [
    generate_neighbor_quiz_question,
    generate_border_hop_quiz_question,
    generate_climate_hemisphere_quiz_question,
    generate_timezone_quiz_question,
    generate_density_scale_quiz_question,
    generate_physical_connection_quiz_question,
    generate_landform_visual_quiz_question,
    generate_earth_systems_quiz_question,
    generate_resources_economy_quiz_question,
]

ALL_GENERATORS = STANDARD_GENERATORS + COMPREHENSION_GENERATORS


def get_quiz_question(skill=None, reading_level='navigator', rng=None):
    """Return a quiz question adapted to optional skill focus and reading level."""
    r = rng or random
    tier_max = READING_LEVEL_MAX_TIER.get(reading_level, 2)

    if skill and skill in TYPE_GEN_MAP:
        gen = TYPE_GEN_MAP[skill]
        if skill == 'physical':
            q = gen(rng=r)
        else:
            q = gen(rng=r, tier_max=tier_max)
        if q:
            return q

    # Younger explorers see fewer abstract timezone/border_hop questions
    if reading_level == 'explorer':
        pool = [
            generate_flag_quiz_question,
            generate_capital_quiz_question,
            generate_continent_quiz_question,
            generate_landlocked_quiz_question,
            generate_climate_hemisphere_quiz_question,
            generate_neighbor_quiz_question,
            generate_physical_connection_quiz_question,
            generate_landform_visual_quiz_question,
            generate_earth_systems_quiz_question,
        ]
    else:
        pool = ALL_GENERATORS

    for _ in range(10):
        gen = r.choice(pool)
        if gen is generate_physical_connection_quiz_question:
            q = gen(rng=r)
        else:
            q = gen(rng=r, tier_max=tier_max)
        if q:
            return q

    return {
        'id': 'fallback_001',
        'country_id': None,
        'type': 'fallback',
        'difficulty': 1,
        'question_text': 'Is the Earth a roughly spherical planet?',
        'image_url': None,
        'options': ['Yes', 'No'],
        'correct_answer': 'Yes',
        'explanation_text': 'Earth is an oblate spheroid — slightly wider at the Equator than pole to pole.',
    }


# ─────────────────────────────────────────────
# Two Truths, Comparison, Fact Match & Map Quiz
# ─────────────────────────────────────────────

def generate_two_truths_question(rng=None):
    """Generate a 'Two Truths and a Lie' question with disjoint truth/lie categories."""
    r = rng or random
    q = Country.query.filter(
        Country.capital.isnot(None),
        Country.population > 0,
        Country.area > 0,
        Country.continent_name.isnot(None),
    )
    picked = _pick_rows(q, 1, rng=r)
    if not picked:
        return None
    country = picked[0]

    # Tag truths by category so the lie NEVER comes from the same category
    true_facts = [
        ('capital', f'Its capital is {country.capital}.'),
        ('population', f'It has a population of about {_format_pop(country.population)}.'),
        ('continent', f'It is located in {country.continent_name}.'),
        ('area', f'It covers an area of {_format_area(country.area)}.'),
    ]
    if country.landlocked is not None:
        true_facts.append(('landlocked', f'It is {"landlocked" if country.landlocked else "not landlocked"}.'))
    if country.driving_side:
        true_facts.append(('driving_side', f'People drive on the {country.driving_side} side of the road.'))
    if country.languages:
        langs = list(country.languages.values())
        if langs:
            true_facts.append(('language', f'One official language is {langs[0]}.'))

    wrong_country = _pick_rows(Country.query.filter(Country.capital.isnot(None)), 1, rng=r, exclude_id=country.id)
    lies = []
    if wrong_country and wrong_country[0].capital and wrong_country[0].capital != country.capital:
        lies.append(('capital', f'Its capital is {wrong_country[0].capital}.', f'Its real capital is {country.capital}.'))
    all_continents = ['Africa', 'Asia', 'Europe', 'North America', 'South America', 'Oceania']
    wrong_cont = r.choice([c for c in all_continents if c != country.continent_name])
    lies.append(('continent', f'It is located in {wrong_cont}.', f'It is actually in {country.continent_name}.'))
    if country.landlocked is not None:
        lies.append((
            'landlocked',
            f'It is {"not landlocked" if country.landlocked else "landlocked"}.',
            f'It is actually {"landlocked" if country.landlocked else "on the coast (not landlocked)"}.',
        ))

    if not lies:
        return None
    lie_cat, lie_text, lie_fix = r.choice(lies)

    # Filter out any truth in the same category as the lie
    disjoint_truths = [txt for cat, txt in true_facts if cat != lie_cat]
    if len(disjoint_truths) < 2:
        return None

    chosen_truths = r.sample(disjoint_truths, 2)
    statements = chosen_truths + [lie_text]
    r.shuffle(statements)

    return {
        'id': f'ttal_{country.id}',
        'country_id': country.id,
        'type': 'two_truths',
        'country_name': country.name,
        'flag_url': country.flag_url_svg or country.flag_url_png,
        'statements': statements,
        'lie': lie_text,
        'correct_index': statements.index(lie_text),
        'explanation_text': f'The false statement was: "{lie_text}" {lie_fix}',
    }


COMPARISON_TEMPLATES = [
    {
        'attr': 'population',
        'question': 'Which country has a larger population?',
        'filter': lambda q: q.filter(Country.population > 0),
        'value': lambda c: c.population,
        'fmt': lambda c: _format_pop(c.population) + (f' ({c.population_year})' if c.population_year else ''),
        'pick_max': True,
    },
    {
        'attr': 'area',
        'question': 'Which country has a larger land area?',
        'filter': lambda q: q.filter(Country.area > 0),
        'value': lambda c: c.area,
        'fmt': lambda c: _format_area(c.area),
        'pick_max': True,
    },
    {
        'attr': 'latitude',
        'question': 'Which country is closer to the Equator?',
        'filter': lambda q: q.filter(Country.latitude.isnot(None)),
        'value': lambda c: abs(c.latitude),
        'fmt': lambda c: f'{abs(c.latitude):.1f}° {"N" if c.latitude >= 0 else "S"}',
        'pick_max': False,
    },
    {
        'attr': 'population_low',
        'question': 'Which country has a smaller population?',
        'filter': lambda q: q.filter(Country.population > 0),
        'value': lambda c: c.population,
        'fmt': lambda c: _format_pop(c.population) + (f' ({c.population_year})' if c.population_year else ''),
        'pick_max': False,
    },
]


def generate_comparison_question(rng=None):
    r = rng or random
    template = r.choice(COMPARISON_TEMPLATES)
    q = template['filter'](Country.query)
    for _ in range(5):
        pair = _pick_rows(q, 2, rng=r)
        if len(pair) < 2:
            return None
        v0 = template['value'](pair[0])
        v1 = template['value'](pair[1])
        if v0 is None or v1 is None or v0 == v1:
            continue
        if template['pick_max']:
            correct = pair[0] if v0 > v1 else pair[1]
        else:
            correct = pair[0] if v0 < v1 else pair[1]
        return {
            'id': f'cmp_{correct.id}',
            'country_id': correct.id,
            'type': 'comparison',
            'question_text': template['question'],
            'options': [
                {'name': pair[0].name, 'flag': pair[0].flag_url_svg or pair[0].flag_url_png},
                {'name': pair[1].name, 'flag': pair[1].flag_url_svg or pair[1].flag_url_png},
            ],
            'correct_answer': correct.name,
            'country_a': pair[0].name,
            'country_b': pair[1].name,
            'explanation_text': (
                f'{pair[0].name}: {template["fmt"](pair[0])} vs. '
                f'{pair[1].name}: {template["fmt"](pair[1])}.'
            ),
        }
    return None


def generate_fact_match_round(count=6, rng=None):
    """Generate a Fact Match round guaranteeing UNIQUE fact values so no card is ambiguous."""
    r = rng or random
    fact_types = ['capital', 'continent', 'language']
    chosen_type = r.choice(fact_types)

    pool = Country.query.filter(
        Country.capital.isnot(None),
        Country.capital != '',
        (Country.flag_url_svg.isnot(None)) | (Country.flag_url_png.isnot(None)),
    ).order_by(Country.id.asc()).all()
    r.shuffle(pool)

    pairs = []
    seen_facts = set()
    for c in pool:
        if chosen_type == 'capital':
            fact = c.capital
        elif chosen_type == 'continent':
            fact = c.continent_name
        else:
            langs = list((c.languages or {}).values())
            fact = langs[0] if langs else None

        if not fact:
            continue
        fact_key = fact.strip().lower()
        if fact_key in seen_facts:
            continue
        seen_facts.add(fact_key)
        pairs.append({
            'country_id': c.id,
            'country_name': c.name,
            'flag': c.flag_url_svg or c.flag_url_png,
            'fact': fact,
        })
        if len(pairs) >= count:
            break

    # Fall back to capital if continent/language didn't yield enough unique facts
    if len(pairs) < 3 and chosen_type != 'capital':
        chosen_type = 'capital'
        pairs = []
        seen_facts = set()
        for c in pool:
            if not c.capital:
                continue
            fk = c.capital.strip().lower()
            if fk in seen_facts:
                continue
            seen_facts.add(fk)
            pairs.append({
                'country_id': c.id,
                'country_name': c.name,
                'flag': c.flag_url_svg or c.flag_url_png,
                'fact': c.capital,
            })
            if len(pairs) >= count:
                break

    if len(pairs) < 3:
        return None

    return {
        'fact_type': chosen_type,
        'fact_label': {'capital': 'Capital City', 'continent': 'Continent', 'language': 'Language'}.get(chosen_type, chosen_type),
        'pairs': pairs,
    }


def generate_map_quiz_question(rng=None, tier_max=None):
    r = rng or random
    q = _base_country_query(tier_max=tier_max).filter(
        Country.latitude.isnot(None),
        Country.longitude.isnot(None),
        (Country.flag_url_svg.isnot(None)) | (Country.flag_url_png.isnot(None)),
    )
    picked = _pick_rows(q, 1, rng=r)
    if not picked:
        return None
    country = picked[0]
    return {
        'id': f'mapq_{country.id}',
        'country_id': country.id,
        'cca3': country.cca3,
        'type': 'map_quiz',
        'country_name': country.name,
        'flag_url': country.flag_url_svg or country.flag_url_png,
        'target_lat': country.latitude,
        'target_lng': country.longitude,
        'continent': country.continent_name,
    }


# ─────────────────────────────────────────────
# Achievements & Unified Scoring / Outcome Engine
# ─────────────────────────────────────────────

ACHIEVEMENTS = {
    'first_correct': {'title': '🌍 First Landmark', 'description': 'Answered a quiz question correctly.', 'icon': '📍', 'bonus': 10},
    'streak_5': {'title': '🔥 Streak Starter', 'description': 'Reached a correct answer streak of 5.', 'icon': '⚡', 'bonus': 30},
    'streak_10': {'title': '👑 Ultimate Explorer', 'description': 'Reached a correct answer streak of 10.', 'icon': '👑', 'bonus': 100},
    'perfect_game': {'title': '🏆 Geographic Master', 'description': 'Earned 100+ points in a timed game with all lives intact.', 'icon': '🛡️', 'bonus': 50},
    'speed_demon': {'title': '⚡ Speed Demon', 'description': 'Answered a question in under 3 seconds.', 'icon': '🏎️', 'bonus': 20},
    'no_hint_hero': {'title': '🧠 Independent Scholar', 'description': 'Answered 5 questions in a row without using clues.', 'icon': '🧠', 'bonus': 40},
    'globetrotter': {'title': '✈️ Globetrotter', 'description': 'Accumulated 200 total XP.', 'icon': '✈️', 'bonus': 50},
    'legendary_navigator': {'title': '💫 Legendary Navigator', 'description': 'Accumulated 500 total XP.', 'icon': '🔮', 'bonus': 150},
    'collector_10': {'title': '🃏 Card Starter', 'description': 'Collected 10 country cards.', 'icon': '🃏', 'bonus': 25},
    'collector_50': {'title': '📚 Card Collector', 'description': 'Collected 50 country cards.', 'icon': '📚', 'bonus': 75},
    'collector_100': {'title': '🗂️ Card Hoarder', 'description': 'Collected 100 country cards.', 'icon': '🗂️', 'bonus': 120},
    'daily_streak_7': {'title': '📅 Weekly Warrior', 'description': 'Completed daily challenges 7 days in a row.', 'icon': '📅', 'bonus': 60},
    'daily_streak_30': {'title': '📅 Monthly Devotee', 'description': 'Completed daily challenges 30 days in a row.', 'icon': '📅', 'bonus': 200},
    'africa_expert': {'title': '🦁 African Expert', 'description': 'Answered 20 Africa questions correctly.', 'icon': '🦁', 'bonus': 50},
    'asia_expert': {'title': '🏯 Asian Expert', 'description': 'Answered 20 Asia questions correctly.', 'icon': '🏯', 'bonus': 50},
    'europe_expert': {'title': '🗼 European Expert', 'description': 'Answered 20 Europe questions correctly.', 'icon': '🗼', 'bonus': 50},
    'americas_expert': {'title': '🗽 Americas Expert', 'description': 'Answered 20 Americas questions correctly.', 'icon': '🗽', 'bonus': 50},
    'oceania_expert': {'title': '🦘 Oceania Expert', 'description': 'Answered 20 Oceania questions correctly.', 'icon': '🦘', 'bonus': 50},
    'flag_master': {'title': '🏳️ Flag Master', 'description': 'Answered 50 flag questions correctly.', 'icon': '🏳️', 'bonus': 75},
    'capital_master': {'title': '🏛️ Capital Master', 'description': 'Answered 50 capital questions correctly.', 'icon': '🏛️', 'bonus': 75},
    'population_master': {'title': '👥 Population Master', 'description': 'Answered 50 population questions correctly.', 'icon': '👥', 'bonus': 75},
    'speed_learner': {'title': '⚡ Speed Learner', 'description': 'Earned 10 speed bonuses in a single session.', 'icon': '⚡', 'bonus': 40},
    'lightning_reflexes': {'title': '🏎️ Lightning Reflexes', 'description': 'Answered 5 questions in under 3 seconds in one session.', 'icon': '🏎️', 'bonus': 60},
    'centurion': {'title': '💯 Centurion', 'description': 'Answered 100 questions correctly in total.', 'icon': '💯', 'bonus': 80},
    'five_hundred_club': {'title': '🌟 500 Club', 'description': 'Answered 500 questions correctly in total.', 'icon': '🌟', 'bonus': 200},
    'thousand_club': {'title': '👑 1000 Club', 'description': 'Answered 1000 questions correctly in total.', 'icon': '👑', 'bonus': 500},
    'streak_25': {'title': '🔥 Streak Legend', 'description': 'Reached a correct answer streak of 25.', 'icon': '🔥', 'bonus': 150},
    'xp_1000': {'title': '🚀 XP Rocket', 'description': 'Accumulated 1000 XP.', 'icon': '🚀', 'bonus': 100},
    'xp_5000': {'title': '💎 Diamond Explorer', 'description': 'Accumulated 5000 XP.', 'icon': '💎', 'bonus': 300},
}

MISSIONS = {
    'island_hoppers': {
        'name': 'Island Hoppers',
        'icon': '🏝️',
        'continent': None,
        'description': 'Quick 5-question journey across island nations and archipelagos!',
        'story_intro': 'Set sail across the oceans to explore island countries with zero land borders!',
        'question_count': 5,
        'xp_reward': 60,
        'badge_id': 'mission_island_hoppers',
        'theme': 'islands',
    },
    'capitals_101': {
        'name': 'Capitals 101',
        'icon': '🏛️',
        'continent': None,
        'description': 'A crisp 5-question starter tour of famous world capitals!',
        'story_intro': 'Every country has a seat of government—sometimes NOT its largest city. Ready?',
        'question_count': 5,
        'xp_reward': 60,
        'badge_id': 'mission_capitals_101',
        'theme': 'capitals',
    },
    'great_rivers_peaks': {
        'name': 'Great Rivers & Peaks',
        'icon': '⛰️',
        'continent': None,
        'description': 'Discover the mountains, rivers, deserts, and wonders shaping Earth!',
        'story_intro': 'Explore five iconic natural landforms and learn why people live beside them.',
        'question_count': 5,
        'xp_reward': 60,
        'badge_id': 'mission_great_rivers_peaks',
        'theme': 'physical',
    },
    'african_safari': {
        'name': 'African Safari',
        'icon': '🦁',
        'continent': 'Africa',
        'description': 'Journey across the savannas, deserts, and cities of Africa!',
        'story_intro': 'From the Nile Valley to the Cape of Good Hope, complete 10 questions for your Safari Badge!',
        'question_count': 10,
        'xp_reward': 100,
        'badge_id': 'mission_african_safari',
    },
    'asian_expedition': {
        'name': 'Asian Expedition',
        'icon': '🏯',
        'continent': 'Asia',
        'description': 'Explore the mountains, rivers, and diverse cultures of Asia!',
        'story_intro': 'From the Himalayas to island archipelagos, prove your knowledge across 10 questions!',
        'question_count': 10,
        'xp_reward': 100,
        'badge_id': 'mission_asian_expedition',
    },
    'european_tour': {
        'name': 'European Tour',
        'icon': '🗼',
        'continent': 'Europe',
        'description': 'Tour the capitals, borders, and landmarks of Europe!',
        'story_intro': 'Europe packs dozens of countries and languages into a compact continent. 10 questions ahead!',
        'question_count': 10,
        'xp_reward': 100,
        'badge_id': 'mission_european_tour',
    },
    'americas_adventure': {
        'name': 'Americas Adventure',
        'icon': '🗽',
        'continent': None,
        'continents': ['North America', 'South America'],
        'description': 'From the Arctic tundra to the Amazon and Andes!',
        'story_intro': 'Two continents, one incredible journey across the Western Hemisphere!',
        'question_count': 10,
        'xp_reward': 100,
        'badge_id': 'mission_americas_adventure',
    },
    'oceania_quest': {
        'name': 'Oceania Quest',
        'icon': '🦘',
        'continent': 'Oceania',
        'description': 'Dive into the island nations and wonders of Oceania!',
        'story_intro': 'Across the Pacific, Oceania spans vast ocean distances and unique wildlife!',
        'question_count': 10,
        'xp_reward': 100,
        'badge_id': 'mission_oceania_quest',
    },
    'world_explorer': {
        'name': 'World Explorer',
        'icon': '🌍',
        'continent': None,
        'description': 'The ultimate 15-question challenge from every corner of the globe!',
        'story_intro': 'Combine capitals, flags, borders, climate, and landforms to earn the World Explorer badge!',
        'question_count': 15,
        'xp_reward': 200,
        'badge_id': 'mission_world_explorer',
    },
}

for _mid, _mdata in MISSIONS.items():
    ACHIEVEMENTS[_mdata['badge_id']] = {
        'title': f'{_mdata["icon"]} {_mdata["name"]}',
        'description': f'Completed the {_mdata["name"]} mission!',
        'icon': _mdata['icon'],
        'bonus': _mdata['xp_reward'],
    }


def _sync_xp(user, delta):
    """Canonical XP updater — keeps legacy user.score synced with user.xp."""
    user.xp = max(0, (user.xp or 0) + int(delta))
    user.score = user.xp


def calc_speed_bonus(time_taken_ms, time_limit_ms=15000):
    if time_taken_ms is None or time_taken_ms <= 0:
        return 0
    ratio = max(0.0, 1.0 - (time_taken_ms / time_limit_ms))
    return round(SPEED_BONUS * ratio)


def _extract_question_info(question_id):
    if not question_id:
        return None, None
    qid = question_id[6:] if question_id.startswith('daily_') else question_id
    parts = qid.rsplit('_', 1)
    if len(parts) != 2:
        return None, None
    try:
        return parts[0], int(parts[1])
    except (ValueError, TypeError):
        return parts[0], None


def _try_collect_country(user, country_id):
    if not country_id:
        return
    country = db.session.get(Country, country_id)
    if not country:
        return

    existing = CollectedCountry.query.filter_by(user_id=user.id, country_id=country.id).first()
    if not existing:
        db.session.add(CollectedCountry(user_id=user.id, country_id=country.id))
        user.countries_collected = (user.countries_collected or 0) + 1

    if country.continent_name:
        rp = RegionProgress.query.filter_by(user_id=user.id, region_name=country.continent_name).first()
        if not rp:
            rp = RegionProgress(user_id=user.id, region_name=country.continent_name, correct_count=0)
            db.session.add(rp)
        rp.correct_count = (rp.correct_count or 0) + 1
        if rp.correct_count >= REGION_UNLOCK_THRESHOLD and not rp.unlocked:
            rp.unlocked = True


def _update_leitner(record, is_correct, now):
    if is_correct:
        record.consecutive_correct = (record.consecutive_correct or 0) + 1
        idx = min(len(LEITNER_INTERVALS) - 1, record.consecutive_correct - 1)
        record.interval_days = LEITNER_INTERVALS[idx]
    else:
        record.consecutive_correct = 0
        record.interval_days = 1
    record.next_review_at = now + timedelta(days=record.interval_days)


def _update_country_mastery(user_id, country_id, question_type, is_correct):
    now = utcnow()
    mastery = CountryMastery.query.filter_by(user_id=user_id, country_id=country_id).first()
    if not mastery:
        mastery = CountryMastery(
            user_id=user_id, country_id=country_id,
            stars=0, categories_correct=[], total_correct=0, total_attempts=0,
            interval_days=1, consecutive_correct=0,
        )
        db.session.add(mastery)

    mastery.total_attempts = (mastery.total_attempts or 0) + 1
    mastery.last_answered = now
    _update_leitner(mastery, is_correct, now)

    if is_correct:
        mastery.total_correct = (mastery.total_correct or 0) + 1
        cats = list(mastery.categories_correct or [])
        if question_type and question_type not in cats:
            cats.append(question_type)
            mastery.categories_correct = cats
        prev_stars = mastery.stars or 0
        mastery.stars = min(5, len(mastery.categories_correct or []))
        if mastery.stars >= 5 and prev_stars < 5 and mastery.mastered_at is None:
            mastery.mastered_at = now


def _update_concept_mastery(user_id, concept_key, is_correct):
    if not concept_key:
        return
    now = utcnow()
    cm = ConceptMastery.query.filter_by(user_id=user_id, concept_key=concept_key).first()
    if not cm:
        cm = ConceptMastery(
            user_id=user_id, concept_key=concept_key,
            total_attempts=0, total_correct=0, consecutive_correct=0, interval_days=1,
        )
        db.session.add(cm)
    cm.total_attempts = (cm.total_attempts or 0) + 1
    if is_correct:
        cm.total_correct = (cm.total_correct or 0) + 1
    cm.last_answered = now
    _update_leitner(cm, is_correct, now)


def _unlock_achievement(user, unlocked_ids, achievement_id, newly_unlocked):
    if achievement_id in unlocked_ids or achievement_id not in ACHIEVEMENTS:
        return
    ach_data = ACHIEVEMENTS[achievement_id]
    try:
        with db.session.begin_nested():
            ua = UserAchievement(user_id=user.id, achievement_id=achievement_id)
            db.session.add(ua)
            db.session.flush()
    except IntegrityError:
        return
    unlocked_ids.add(achievement_id)
    _sync_xp(user, ach_data['bonus'])
    newly_unlocked.append({
        'id': achievement_id,
        'title': ach_data['title'],
        'description': ach_data['description'],
        'icon': ach_data['icon'],
        'bonus': ach_data['bonus'],
    })


def evaluate_achievements(user, is_correct=False, streak=0, time_taken_ms=None,
                          lives=None, max_lives=None, round_score=0,
                          streak_no_hints=0, session_speed_bonuses=0,
                          session_fast_answers=0, q_type=None, country_id=None):
    unlocked_ids = {a.achievement_id for a in user.achievements}
    newly_unlocked = []

    def unlock(ach_id):
        _unlock_achievement(user, unlocked_ids, ach_id, newly_unlocked)

    if is_correct:
        unlock('first_correct')
    if streak >= 5:
        unlock('streak_5')
    if streak >= 10:
        unlock('streak_10')
    if streak >= 25:
        unlock('streak_25')
    if is_correct and time_taken_ms is not None and time_taken_ms <= 3000:
        unlock('speed_demon')
    if streak_no_hints >= 5:
        unlock('no_hint_hero')
    if max_lives and lives is not None and lives == max_lives and round_score >= 100:
        unlock('perfect_game')
    if (user.xp or 0) >= 200:
        unlock('globetrotter')
    if (user.xp or 0) >= 500:
        unlock('legendary_navigator')
    if (user.xp or 0) >= 1000:
        unlock('xp_1000')
    if (user.xp or 0) >= 5000:
        unlock('xp_5000')

    collected_count = CollectedCountry.query.filter_by(user_id=user.id).count()
    if collected_count >= 10:
        unlock('collector_10')
    if collected_count >= 50:
        unlock('collector_50')
    if collected_count >= 100:
        unlock('collector_100')

    if (user.daily_streak or 0) >= 7:
        unlock('daily_streak_7')
    if (user.daily_streak or 0) >= 30:
        unlock('daily_streak_30')

    correct_total = user.correct_answers_count or 0
    if correct_total >= 100:
        unlock('centurion')
    if correct_total >= 500:
        unlock('five_hundred_club')
    if correct_total >= 1000:
        unlock('thousand_club')

    if session_speed_bonuses >= 10:
        unlock('speed_learner')
    if session_fast_answers >= 5:
        unlock('lightning_reflexes')

    # DB-backed counts (caller already flushed QuizAttempt so counts include current answer!)
    cat_ach = {'flag': 'flag_master', 'capital': 'capital_master', 'population': 'population_master'}
    if is_correct and q_type in cat_ach and cat_ach[q_type] not in unlocked_ids:
        cat_correct = QuizAttempt.query.filter_by(
            user_id=user.id, question_type=q_type, is_correct=True
        ).count()
        if cat_correct >= 50:
            unlock(cat_ach[q_type])

    cont_ach = {
        'Africa': 'africa_expert',
        'Asia': 'asia_expert',
        'Europe': 'europe_expert',
        'Oceania': 'oceania_expert',
    }
    if is_correct and country_id:
        country_obj = db.session.get(Country, country_id)
        if country_obj and country_obj.continent_name:
            cont = country_obj.continent_name
            if cont in cont_ach and cont_ach[cont] not in unlocked_ids:
                cont_ids = [c.id for c in Country.query.filter_by(continent_name=cont).all()]
                cont_correct = QuizAttempt.query.filter(
                    QuizAttempt.user_id == user.id,
                    QuizAttempt.country_id.in_(cont_ids),
                    QuizAttempt.is_correct == True,
                ).count()
                if cont_correct >= 20:
                    unlock(cont_ach[cont])
            if cont in ('North America', 'South America') and 'americas_expert' not in unlocked_ids:
                americas_ids = [
                    c.id for c in Country.query.filter(
                        Country.continent_name.in_(['North America', 'South America'])
                    ).all()
                ]
                am_correct = QuizAttempt.query.filter(
                    QuizAttempt.user_id == user.id,
                    QuizAttempt.country_id.in_(americas_ids),
                    QuizAttempt.is_correct == True,
                ).count()
                if am_correct >= 20:
                    unlock('americas_expert')

    return newly_unlocked


def record_learning_outcome(user, question_type, question_text, submitted_answer,
                            correct_answer, is_correct, country_id=None,
                            time_taken_ms=None, quiz_mode='practice', xp_delta=0,
                            update_totals=True):
    """Unified recorder used across ALL game modes for history, mastery, collection & achievements."""
    if update_totals:
        user.total_questions_answered = (user.total_questions_answered or 0) + 1
        if is_correct:
            user.correct_answers_count = (user.correct_answers_count or 0) + 1
    if xp_delta:
        _sync_xp(user, xp_delta)
    if is_correct and country_id:
        _try_collect_country(user, country_id)

    attempt = QuizAttempt(
        user_id=user.id,
        country_id=country_id,
        question_type=question_type or 'unknown',
        question_text=(question_text or '')[:500],
        submitted_answer=str(submitted_answer)[:200],
        correct_answer=str(correct_answer)[:200],
        is_correct=bool(is_correct),
        time_taken_ms=time_taken_ms,
        quiz_mode=quiz_mode,
    )
    db.session.add(attempt)

    if country_id:
        _update_country_mastery(user.id, country_id, question_type, bool(is_correct))
    _update_concept_mastery(user.id, question_type, bool(is_correct))
    db.session.flush()


def check_answer_and_update_score(user, q_meta, submitted_answer, time_taken_ms=None,
                                  mode='practice', hint_used=False, session_state=None):
    """Evaluate a quiz answer server-side, update XP/mastery/achievements, return result dict."""
    state = session_state if session_state is not None else {}
    mode_cfg = QUIZ_MODES.get(mode, QUIZ_MODES['practice'])
    stored_correct = q_meta['correct_answer']
    is_correct = (submitted_answer == stored_correct)
    max_lives = mode_cfg['lives']
    lives = None if max_lives is None else state.get('lives', max_lives)
    streak = state.get('streak', 0)
    round_score = state.get('round_score', 0)
    streak_no_hints = state.get('streak_no_hints', 0)
    speed_bonuses_cnt = state.get('session_speed_bonuses', 0)
    fast_answers_cnt = state.get('session_fast_answers', 0)

    points_earned = 0
    speed_bonus = 0
    streak_bonus = 0
    xp_earned = 0

    if is_correct:
        streak += 1
        user.highest_streak = max(user.highest_streak or 0, streak)
        if mode_cfg['timer_sec'] and mode_cfg['timer_sec'] > 0:
            speed_bonus = calc_speed_bonus(time_taken_ms, time_limit_ms=mode_cfg['timer_sec'] * 1000)
        multiplier = 1 + min(2, (streak - 1) // 2)
        streak_bonus = BASE_POINTS * (multiplier - 1)
        points_earned = BASE_POINTS + speed_bonus + streak_bonus
        xp_earned = int(round(points_earned * mode_cfg['xp_multiplier']))
        round_score += xp_earned

        if not hint_used:
            streak_no_hints += 1
        else:
            streak_no_hints = 0

        if speed_bonus > 0:
            speed_bonuses_cnt += 1
        if mode_cfg['timer_sec'] and time_taken_ms is not None and time_taken_ms <= 3000:
            fast_answers_cnt += 1
    else:
        streak = 0
        streak_no_hints = 0
        if lives is not None:
            lives = max(0, lives - 1)

    game_over = (lives is not None and lives <= 0)
    if game_over:
        user.games_played = (user.games_played or 0) + 1

    # Record attempt FIRST so category/continent achievement counts include THIS answer
    q_type = q_meta.get('type')
    country_id = q_meta.get('country_id')
    if country_id is None:
        _, country_id = _extract_question_info(q_meta.get('id'))

    record_learning_outcome(
        user=user,
        question_type=q_type,
        question_text=q_meta.get('question_text', ''),
        submitted_answer=submitted_answer,
        correct_answer=stored_correct,
        is_correct=is_correct,
        country_id=country_id,
        time_taken_ms=time_taken_ms,
        quiz_mode=mode,
        xp_delta=xp_earned,
    )

    newly_unlocked = evaluate_achievements(
        user=user,
        is_correct=is_correct,
        streak=streak,
        time_taken_ms=time_taken_ms if mode_cfg['timer_sec'] else None,
        lives=lives,
        max_lives=max_lives,
        round_score=round_score,
        streak_no_hints=streak_no_hints,
        session_speed_bonuses=speed_bonuses_cnt,
        session_fast_answers=fast_answers_cnt,
        q_type=q_type,
        country_id=country_id,
    )

    # Persist updated session counters back
    state['lives'] = lives
    state['streak'] = streak
    state['round_score'] = round_score
    state['streak_no_hints'] = streak_no_hints
    state['session_speed_bonuses'] = speed_bonuses_cnt
    state['session_fast_answers'] = fast_answers_cnt

    explanation = build_explanation(q_meta)
    db.session.commit()

    return {
        'correct': is_correct,
        'points_earned': xp_earned,
        'base_points': BASE_POINTS if is_correct else 0,
        'speed_bonus': speed_bonus,
        'streak_bonus': streak_bonus,
        'streak': streak,
        'round_score': round_score,
        'total_score': user.xp or 0,
        'xp': user.xp or 0,
        'level': user.level,
        'correct_answer_was': stored_correct,
        'lives': lives,
        'max_lives': max_lives,
        'game_over': game_over,
        'newly_unlocked': newly_unlocked,
        'explanation': explanation,
    }


# ─────────────────────────────────────────────
# Spaced Repetition (Leitner Scheduler)
# ─────────────────────────────────────────────

def get_spaced_repetition_question(user_id, reading_level='navigator', rng=None):
    """Select a due/missed CountryMastery or ConceptMastery item and target it directly."""
    r = rng or random
    now = utcnow()
    tier_max = READING_LEVEL_MAX_TIER.get(reading_level, 2)

    due_countries = (
        CountryMastery.query
        .filter(
            CountryMastery.user_id == user_id,
            (CountryMastery.next_review_at.is_(None)) | (CountryMastery.next_review_at <= now),
        )
        .order_by(CountryMastery.consecutive_correct.asc(), CountryMastery.next_review_at.asc())
        .limit(10)
        .all()
    )
    if not due_countries:
        # Fall back to countries with any mistakes
        due_countries = (
            CountryMastery.query
            .filter(CountryMastery.user_id == user_id, CountryMastery.total_attempts > CountryMastery.total_correct)
            .order_by((CountryMastery.total_attempts - CountryMastery.total_correct).desc())
            .limit(10)
            .all()
        )

    weak_concepts = [
        cm.concept_key for cm in (
            ConceptMastery.query
            .filter(ConceptMastery.user_id == user_id, ConceptMastery.concept_key.in_(list(TYPE_GEN_MAP.keys())))
            .order_by(ConceptMastery.consecutive_correct.asc(), ConceptMastery.next_review_at.asc())
            .limit(5)
            .all()
        )
    ]

    if due_countries:
        chosen = r.choice(due_countries)
        target_country = db.session.get(Country, chosen.country_id)
        if target_country:
            # Prefer a category the user hasn't mastered yet for this country
            already = set(chosen.categories_correct or [])
            candidate_types = [t for t in weak_concepts if t not in already and t != 'physical']
            if not candidate_types:
                candidate_types = [
                    'capital', 'flag', 'continent', 'landlocked',
                    'neighbors', 'climate', 'language',
                ]
                r.shuffle(candidate_types)
            for qt in candidate_types:
                gen = TYPE_GEN_MAP.get(qt)
                if gen and qt != 'physical':
                    q = gen(rng=r, target_country=target_country, tier_max=tier_max)
                    if q:
                        q['review_reason'] = 'Due for Smart Review'
                        return q

    if weak_concepts:
        q = get_quiz_question(skill=weak_concepts[0], reading_level=reading_level, rng=r)
        if q:
            q['review_reason'] = f'Practicing {QUESTION_TYPE_LABELS.get(weak_concepts[0], weak_concepts[0])}'
            return q

    return get_quiz_question(reading_level=reading_level, rng=r)


# ─────────────────────────────────────────────
# Daily Challenge (100% Deterministic by Date)
# ─────────────────────────────────────────────

def get_daily_question(target_date=None):
    """Return the exact same question for everyone on a given calendar day."""
    today = target_date or date.today()
    seed = today.toordinal()
    rng = random.Random(seed)
    gen_pool = STANDARD_GENERATORS + [
        generate_neighbor_quiz_question,
        generate_climate_hemisphere_quiz_question,
        generate_density_scale_quiz_question,
    ]
    start_idx = rng.randrange(len(gen_pool))
    for offset in range(len(gen_pool)):
        gen = gen_pool[(start_idx + offset) % len(gen_pool)]
        local_rng = random.Random(seed)
        q = gen(rng=local_rng)
        if q:
            q['id'] = f"daily_{q['id']}"
            q['daily'] = True
            return q
    return None


def complete_daily_challenge(user, is_correct, target_date=None):
    """Record daily attempt (correct OR wrong) so users cannot refresh-retry."""
    today = target_date or date.today()
    existing = DailyCompletion.query.filter_by(user_id=user.id, completed_date=today).first()
    if existing:
        return {'already_done': True, 'bonus': 0, 'daily_streak': user.daily_streak or 0, 'newly_unlocked': []}

    total_bonus = 0
    if is_correct:
        yesterday = today - timedelta(days=1)
        if user.last_daily_date == yesterday:
            user.daily_streak = (user.daily_streak or 0) + 1
        elif user.last_daily_date != today:
            user.daily_streak = 1
        user.last_daily_date = today
        streak_xp = (user.daily_streak or 1) * DAILY_STREAK_BONUS
        total_bonus = DAILY_BONUS_XP + streak_xp
        _sync_xp(user, total_bonus)
    else:
        user.daily_streak = 0
        user.last_daily_date = today

    dc = DailyCompletion(user_id=user.id, completed_date=today, is_correct=bool(is_correct), bonus_xp=total_bonus)
    db.session.add(dc)
    db.session.flush()

    newly_unlocked = evaluate_achievements(user=user, is_correct=is_correct)
    db.session.commit()
    return {
        'already_done': False,
        'bonus': total_bonus,
        'daily_streak': user.daily_streak or 0,
        'newly_unlocked': newly_unlocked,
    }


# ─────────────────────────────────────────────
# Missions / Story Journeys (SQL-Filtered!)
# ─────────────────────────────────────────────

def get_mission_question(mission_id, rng=None):
    r = rng or random
    mission = MISSIONS.get(mission_id)
    if not mission:
        return get_quiz_question(rng=r)

    theme = mission.get('theme')
    if theme == 'physical':
        q = generate_physical_connection_quiz_question(rng=r)
        if q:
            return q
    if theme == 'capitals':
        q = generate_capital_quiz_question(rng=r, tier_max=1)
        if q:
            return q
    if theme == 'islands':
        islands = [
            c for c in Country.query.filter(Country.landlocked == False).order_by(Country.id.asc()).all()
            if not (c.borders or [])
        ]
        if islands:
            target = r.choice(islands)
            for gen in (generate_flag_quiz_question, generate_capital_quiz_question, generate_continent_quiz_question):
                q = gen(rng=r, target_country=target)
                if q:
                    return q

    cont_filter = mission.get('continents') or mission.get('continent')
    if cont_filter:
        gens = [
            generate_capital_quiz_question,
            generate_flag_quiz_question,
            generate_population_quiz_question,
            generate_area_quiz_question,
            generate_language_quiz_question,
            generate_landlocked_quiz_question,
            generate_climate_hemisphere_quiz_question,
            generate_neighbor_quiz_question,
        ]
        r.shuffle(gens)
        for gen in gens:
            q = gen(rng=r, continent_filter=cont_filter)
            if q:
                return q

    return get_quiz_question(rng=r)


def get_mission_status(user_id):
    progress_map = {p.mission_id: p for p in MissionProgress.query.filter_by(user_id=user_id).all()}
    result = []
    for mid, mdata in MISSIONS.items():
        p = progress_map.get(mid)
        result.append({
            'id': mid,
            'name': mdata['name'],
            'icon': mdata['icon'],
            'description': mdata['description'],
            'story_intro': mdata['story_intro'],
            'question_count': mdata['question_count'],
            'xp_reward': mdata['xp_reward'],
            'questions_completed': p.questions_completed if p else 0,
            'correct_count': p.correct_count if p else 0,
            'completed': p.completed if p else False,
            'completed_at': p.completed_at if p else None,
            'theme': mdata.get('theme'),
        })
    return result


# ─────────────────────────────────────────────
# Analytics, History & Mastery
# ─────────────────────────────────────────────

def get_skill_stats(user_id):
    stats = {}
    for qt in QUESTION_TYPES:
        total = QuizAttempt.query.filter_by(user_id=user_id, question_type=qt).count()
        correct = QuizAttempt.query.filter_by(user_id=user_id, question_type=qt, is_correct=True).count()
        pct = round(correct / total * 100) if total > 0 else 0
        stats[qt] = {
            'total': total,
            'correct': correct,
            'pct': pct,
            'label': QUESTION_TYPE_LABELS.get(qt, qt.title()),
        }
    return stats


def get_weekly_report(user_id):
    """Aggregate rolling last 7 UTC calendar days accurately."""
    now = utcnow()
    today = now.date()
    start_date = today - timedelta(days=6)
    start_dt = utcnow().replace(
        year=start_date.year, month=start_date.month, day=start_date.day,
        hour=0, minute=0, second=0, microsecond=0,
    )

    attempts = QuizAttempt.query.filter(
        QuizAttempt.user_id == user_id,
        QuizAttempt.created_at >= start_dt,
    ).all()

    by_date = {start_date + timedelta(days=i): {'total': 0, 'correct': 0} for i in range(7)}
    type_map = {}

    for a in attempts:
        if a.created_at:
            d = a.created_at.date()
            if d in by_date:
                by_date[d]['total'] += 1
                if a.is_correct:
                    by_date[d]['correct'] += 1
        qt = a.question_type
        type_map.setdefault(qt, {'total': 0, 'correct': 0})
        type_map[qt]['total'] += 1
        if a.is_correct:
            type_map[qt]['correct'] += 1

    for qt, t in type_map.items():
        t['pct'] = round(t['correct'] / t['total'] * 100) if t['total'] else 0
        t['label'] = QUESTION_TYPE_LABELS.get(qt, qt.title())

    qualified = {k: v for k, v in type_map.items() if v['total'] >= 3}
    strongest = max(qualified, key=lambda k: qualified[k]['pct']) if qualified else None
    weakest = min(qualified, key=lambda k: qualified[k]['pct']) if qualified else None

    # Countries FIRST mastered in this 7-day window (uses mastered_at, NOT last_answered!)
    new_mastered = CountryMastery.query.filter(
        CountryMastery.user_id == user_id,
        CountryMastery.stars >= 5,
        CountryMastery.mastered_at.isnot(None),
        CountryMastery.mastered_at >= start_dt,
    ).count()

    total = len(attempts)
    correct = sum(1 for a in attempts if a.is_correct)
    accuracy = round(correct / total * 100) if total else 0

    by_day = [
        {
            'day': d.strftime('%a'),
            'date_label': d.strftime('%b %d'),
            'iso': d.isoformat(),
            'total': counts['total'],
            'correct': counts['correct'],
        }
        for d, counts in sorted(by_date.items())
    ]

    return {
        'total_questions': total,
        'correct': correct,
        'accuracy': accuracy,
        'by_day': by_day,
        'by_type': type_map,
        'strongest': QUESTION_TYPE_LABELS.get(strongest, strongest) if strongest else None,
        'weakest': QUESTION_TYPE_LABELS.get(weakest, weakest) if weakest else None,
        'weakest_key': weakest,
        'new_countries_mastered': new_mastered,
    }


def get_quiz_history(user_id, limit=50):
    return (
        QuizAttempt.query
        .filter_by(user_id=user_id)
        .order_by(QuizAttempt.created_at.desc())
        .limit(limit)
        .all()
    )


def get_mastery_summary(user_id):
    total_countries = Country.query.count()
    masteries = CountryMastery.query.filter_by(user_id=user_id).all()
    mastered = sum(1 for m in masteries if (m.stars or 0) >= 5)
    in_progress = sum(1 for m in masteries if 0 < (m.stars or 0) < 5)
    return {
        'total': total_countries,
        'mastered': mastered,
        'in_progress': in_progress,
        'untouched': max(0, total_countries - mastered - in_progress),
        'masteries': masteries,
    }


def get_leaderboard(limit=20):
    """Only return users who explicitly opted in to the public leaderboard."""
    return (
        User.query
        .filter(User.show_on_leaderboard == True)
        .order_by(User.xp.desc(), User.score.desc())
        .limit(limit)
        .all()
    )
