from . import db
from sqlalchemy.orm import relationship
from werkzeug.security import generate_password_hash, check_password_hash
import math
from datetime import datetime, timezone


def utcnow():
    """Return naive UTC datetime for consistent SQLite comparisons."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    __tablename__ = 'user'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    display_name = db.Column(db.String(80), unique=True, nullable=True)
    password_hash = db.Column(db.String(255), nullable=True)
    score = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=utcnow)
    total_questions_answered = db.Column(db.Integer, default=0)
    correct_answers_count = db.Column(db.Integer, default=0)
    highest_streak = db.Column(db.Integer, default=0)
    games_played = db.Column(db.Integer, default=0)

    # XP & Level system (xp is the canonical lifetime progress metric; score mirrors xp)
    xp = db.Column(db.Integer, default=0)
    daily_streak = db.Column(db.Integer, default=0)
    last_daily_date = db.Column(db.Date, nullable=True)
    last_login_date = db.Column(db.Date, nullable=True)
    countries_collected = db.Column(db.Integer, default=0)

    # Kid-safe privacy & learning preferences (private & opt-in by default)
    show_on_leaderboard = db.Column(db.Boolean, default=False, nullable=False)
    profile_public = db.Column(db.Boolean, default=False, nullable=False)
    reading_level = db.Column(db.String(20), default='navigator', nullable=False)  # explorer | navigator | scholar
    theme_pref = db.Column(db.String(20), default='light', nullable=False)         # light | dark | high-contrast
    reduced_motion = db.Column(db.Boolean, default=False, nullable=False)

    achievements = relationship('UserAchievement', back_populates='user_relation', cascade='all, delete-orphan')
    collected_countries = relationship('CollectedCountry', back_populates='user_relation', cascade='all, delete-orphan')
    region_progress = relationship('RegionProgress', back_populates='user_relation', cascade='all, delete-orphan')
    daily_completions = relationship('DailyCompletion', back_populates='user_relation', cascade='all, delete-orphan')
    active_challenges = relationship('ActiveChallenge', back_populates='user_relation', cascade='all, delete-orphan')
    quiz_attempts = relationship('QuizAttempt', back_populates='user_relation', cascade='all, delete-orphan', lazy='dynamic')
    country_masteries = relationship('CountryMastery', back_populates='user_relation', cascade='all, delete-orphan', lazy='dynamic')
    concept_masteries = relationship('ConceptMastery', back_populates='user_relation', cascade='all, delete-orphan', lazy='dynamic')
    mission_progress = relationship('MissionProgress', back_populates='user_relation', cascade='all, delete-orphan', lazy='dynamic')

    @property
    def safe_display_name(self):
        return self.display_name or self.username

    @property
    def level(self):
        """Level = floor(sqrt(xp / 50)) + 1, so L2 at 50 XP, L3 at 200, L4 at 450..."""
        return int(math.floor(math.sqrt(max(0, self.xp or 0) / 50))) + 1

    @property
    def xp_for_current_level(self):
        lvl = self.level
        return ((lvl - 1) ** 2) * 50

    @property
    def xp_for_next_level(self):
        lvl = self.level
        return (lvl ** 2) * 50

    @property
    def xp_progress_pct(self):
        current = self.xp_for_current_level
        nxt = self.xp_for_next_level
        if nxt == current:
            return 100
        return max(0, min(100, round(((self.xp or 0) - current) / (nxt - current) * 100)))

    RANK_TABLE = [
        (1, 'Map Rookie', '🗺️'),
        (3, 'Trail Scout', '🥾'),
        (5, 'Continent Scout', '🧭'),
        (8, 'Globe Trotter', '✈️'),
        (12, 'World Sage', '📚'),
        (16, 'Grand Explorer', '🔭'),
        (20, 'Atlas Legend', '👑'),
    ]

    @property
    def rank_name(self):
        name = 'Map Rookie'
        for lvl_req, r_name, _ in self.RANK_TABLE:
            if self.level >= lvl_req:
                name = r_name
        return name

    @property
    def rank_icon(self):
        icon = '🗺️'
        for lvl_req, _, r_icon in self.RANK_TABLE:
            if self.level >= lvl_req:
                icon = r_icon
        return icon

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        if not self.password_hash or not password:
            return False
        return check_password_hash(self.password_hash, password)

    def __repr__(self):
        return f'<User {self.username}>'


class ActiveChallenge(db.Model):
    """Server-side store for active quiz/game questions so answers never leak to cookies."""
    __tablename__ = 'active_challenge'
    id = db.Column(db.Integer, primary_key=True)
    token = db.Column(db.String(64), unique=True, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    game_type = db.Column(db.String(32), nullable=False, index=True)
    payload_json = db.Column(db.JSON, nullable=False, default=dict)
    issued_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    answered = db.Column(db.Boolean, default=False, nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)

    user_relation = relationship('User', back_populates='active_challenges')


class UserAchievement(db.Model):
    __tablename__ = 'user_achievement'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    achievement_id = db.Column(db.String(100), nullable=False)
    unlocked_at = db.Column(db.DateTime, default=utcnow)

    user_relation = relationship('User', back_populates='achievements')

    __table_args__ = (db.UniqueConstraint('user_id', 'achievement_id', name='_user_ach_uc'),)

    def __repr__(self):
        return f'<UserAchievement {self.user_id} - {self.achievement_id}>'


class DataSourceMeta(db.Model):
    """Tracks provenance, sync status, and reference year for every authoritative source."""
    __tablename__ = 'data_source_meta'
    id = db.Column(db.Integer, primary_key=True)
    source_key = db.Column(db.String(64), unique=True, nullable=False)
    name = db.Column(db.String(200), nullable=False)
    url = db.Column(db.String(500), nullable=True)
    last_synced_at = db.Column(db.DateTime, nullable=True)
    reference_year = db.Column(db.String(40), nullable=True)
    record_count = db.Column(db.Integer, default=0)
    status = db.Column(db.String(40), default='pending')  # ok | partial | failed | pending
    notes = db.Column(db.Text, nullable=True)


class Continent(db.Model):
    __tablename__ = 'continent'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=True)
    area_sq_km = db.Column(db.Float, nullable=True)
    population = db.Column(db.BigInteger, nullable=True)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    timezones = db.Column(db.Text, nullable=True)
    highest_point = db.Column(db.String(200), nullable=True)
    lowest_point = db.Column(db.String(200), nullable=True)
    data_source = db.Column(db.String(200), nullable=True)
    as_of = db.Column(db.String(40), nullable=True)
    countries = relationship('Country', back_populates='continent_relation')

    def __repr__(self):
        return f'<Continent {self.name}>'


class Country(db.Model):
    __tablename__ = 'country'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    cca2 = db.Column(db.String(2), unique=True, nullable=True)
    cca3 = db.Column(db.String(3), unique=True, nullable=True)
    official_name = db.Column(db.String(255), nullable=True)
    capital = db.Column(db.String(100), nullable=True)
    population = db.Column(db.BigInteger, nullable=True)
    population_year = db.Column(db.Integer, nullable=True)
    area = db.Column(db.Float, nullable=True)
    region = db.Column(db.String(100), nullable=True)
    subregion = db.Column(db.String(100), nullable=True)
    flag_url_png = db.Column(db.String(255), nullable=True)
    flag_url_svg = db.Column(db.String(255), nullable=True)
    coat_of_arms_url_png = db.Column(db.String(255), nullable=True)
    coat_of_arms_url_svg = db.Column(db.String(255), nullable=True)
    currencies = db.Column(db.JSON, nullable=True)
    languages = db.Column(db.JSON, nullable=True)
    maps_google = db.Column(db.String(255), nullable=True)
    maps_osm = db.Column(db.String(255), nullable=True)

    continent_name = db.Column(db.String(100), db.ForeignKey('continent.name'), nullable=True)
    continent_relation = relationship('Continent', back_populates='countries')

    trivia = db.Column(db.Text, nullable=True)

    # REST Countries API fields
    borders = db.Column(db.JSON, nullable=True)
    landlocked = db.Column(db.Boolean, nullable=True)
    timezones = db.Column(db.JSON, nullable=True)
    demonyms = db.Column(db.String(100), nullable=True)
    driving_side = db.Column(db.String(10), nullable=True)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    start_of_week = db.Column(db.String(20), nullable=True)

    # Verified World Bank / UNDP official indicators
    gdp_billion_usd = db.Column(db.Float, nullable=True)
    gdp_ppp_billion_usd = db.Column(db.Float, nullable=True)
    gdp_per_capita_usd = db.Column(db.Integer, nullable=True)
    gdp_per_capita_ppp_usd = db.Column(db.Integer, nullable=True)
    gdp_year = db.Column(db.Integer, nullable=True)
    government_type = db.Column(db.String(200), nullable=True)
    legal_system = db.Column(db.Text, nullable=True)
    undp_hdi = db.Column(db.Float, nullable=True)
    hdi_year = db.Column(db.Integer, nullable=True)
    forest_area_pct = db.Column(db.Float, nullable=True)
    urban_pop_pct = db.Column(db.Float, nullable=True)
    life_expectancy = db.Column(db.Float, nullable=True)
    hdi_ranking = db.Column(db.Integer, nullable=True)
    gdp_ranking = db.Column(db.Integer, nullable=True)
    population_ranking = db.Column(db.Integer, nullable=True)
    area_ranking = db.Column(db.Integer, nullable=True)

    # Verified World Bank v2 economic structure, land, energy & resource indicators
    gdp_agri_pct = db.Column(db.Float, nullable=True)
    gdp_industry_pct = db.Column(db.Float, nullable=True)
    gdp_services_pct = db.Column(db.Float, nullable=True)
    arable_land_pct = db.Column(db.Float, nullable=True)
    renewable_energy_pct = db.Column(db.Float, nullable=True)
    natural_resource_rent_pct = db.Column(db.Float, nullable=True)
    economy_data_year = db.Column(db.Integer, nullable=True)

    # Audited, source-cited curated data (NULL when uncurated — never fabricated)
    key_cities = db.Column(db.Text, nullable=True)
    key_industries = db.Column(db.Text, nullable=True)
    fun_facts = db.Column(db.Text, nullable=True)
    famous_animals = db.Column(db.Text, nullable=True)
    climate = db.Column(db.Text, nullable=True)
    provinces_states = db.Column(db.Text, nullable=True)
    major_rivers = db.Column(db.Text, nullable=True)
    major_mountains = db.Column(db.Text, nullable=True)
    national_animal = db.Column(db.String(100), nullable=True)
    national_sport = db.Column(db.String(100), nullable=True)
    national_bird = db.Column(db.String(100), nullable=True)
    state_religion = db.Column(db.String(100), nullable=True)
    major_religions = db.Column(db.Text, nullable=True)
    exports = db.Column(db.Text, nullable=True)
    imports = db.Column(db.Text, nullable=True)
    geographic_features = db.Column(db.Text, nullable=True)
    natural_resources = db.Column(db.Text, nullable=True)
    agricultural_products = db.Column(db.Text, nullable=True)
    economic_highlights = db.Column(db.Text, nullable=True)
    unique_geographic_features = db.Column(db.Text, nullable=True)

    # Native & historic names
    native_name = db.Column(db.String(255), nullable=True)
    historic_name = db.Column(db.String(255), nullable=True)

    # Greeting data
    hello_phrase = db.Column(db.String(200), nullable=True)
    hello_pronunciation = db.Column(db.String(200), nullable=True)
    hello_language = db.Column(db.String(100), nullable=True)

    # Learning tier & provenance
    difficulty_tier = db.Column(db.Integer, default=2, nullable=False)  # 1=starter, 2=intermediate, 3=advanced
    is_curated = db.Column(db.Boolean, default=False, nullable=False)
    data_source = db.Column(db.String(255), nullable=True)
    data_updated_at = db.Column(db.DateTime, nullable=True)
    facts_as_of = db.Column(db.String(40), nullable=True)

    @property
    def population_density(self):
        if self.population and self.area and self.area > 0:
            return round(self.population / self.area, 1)
        return None

    def __repr__(self):
        return f'<Country {self.name}>'


# Geographic feature models
class Ocean(db.Model):
    __tablename__ = 'ocean'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    area_sq_km = db.Column(db.Float, nullable=True)
    avg_depth_m = db.Column(db.Integer, nullable=True)
    max_depth_m = db.Column(db.Integer, nullable=True)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    description = db.Column(db.Text, nullable=True)
    data_source = db.Column(db.String(200), nullable=True)
    as_of = db.Column(db.String(40), nullable=True)


class Mountain(db.Model):
    __tablename__ = 'mountain'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    elevation_m = db.Column(db.Integer, nullable=True)
    location = db.Column(db.String(200), nullable=True)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    description = db.Column(db.Text, nullable=True)
    data_source = db.Column(db.String(200), nullable=True)
    as_of = db.Column(db.String(40), nullable=True)


class River(db.Model):
    __tablename__ = 'river'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    length_km = db.Column(db.Integer, nullable=True)
    location = db.Column(db.String(200), nullable=True)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    description = db.Column(db.Text, nullable=True)
    data_source = db.Column(db.String(200), nullable=True)
    as_of = db.Column(db.String(40), nullable=True)


class Forest(db.Model):
    __tablename__ = 'forest'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    area_sq_km = db.Column(db.Float, nullable=True)
    location = db.Column(db.String(200), nullable=True)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    description = db.Column(db.Text, nullable=True)
    data_source = db.Column(db.String(200), nullable=True)
    as_of = db.Column(db.String(40), nullable=True)


class Desert(db.Model):
    __tablename__ = 'desert'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    area_sq_km = db.Column(db.Float, nullable=True)
    location = db.Column(db.String(200), nullable=True)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    description = db.Column(db.Text, nullable=True)
    data_source = db.Column(db.String(200), nullable=True)
    as_of = db.Column(db.String(40), nullable=True)


class Volcano(db.Model):
    __tablename__ = 'volcano'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    elevation_m = db.Column(db.Integer, nullable=True)
    location = db.Column(db.String(200), nullable=True)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    status = db.Column(db.String(50), nullable=True)
    description = db.Column(db.Text, nullable=True)
    data_source = db.Column(db.String(200), nullable=True)
    as_of = db.Column(db.String(40), nullable=True)


class Wonder(db.Model):
    __tablename__ = 'wonder'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), unique=True, nullable=False)
    location = db.Column(db.String(200), nullable=True)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    year_built = db.Column(db.String(100), nullable=True)
    description = db.Column(db.Text, nullable=True)
    data_source = db.Column(db.String(200), nullable=True)
    as_of = db.Column(db.String(40), nullable=True)


class Landform(db.Model):
    """Verified physical landform examples (lagoons, atolls, islands, straits, deltas, fjords, etc.)."""
    __tablename__ = 'landform'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), unique=True, nullable=False)
    category = db.Column(db.String(40), nullable=False, index=True)
    diagram_key = db.Column(db.String(40), nullable=True)
    location = db.Column(db.String(200), nullable=True)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    metric_label = db.Column(db.String(60), nullable=True)
    metric_value = db.Column(db.Float, nullable=True)
    metric_unit = db.Column(db.String(30), nullable=True)
    formation_summary = db.Column(db.Text, nullable=True)
    description = db.Column(db.Text, nullable=True)
    data_source = db.Column(db.String(200), nullable=True)
    as_of = db.Column(db.String(40), nullable=True)


class CollectedCountry(db.Model):
    __tablename__ = 'collected_country'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    country_id = db.Column(db.Integer, db.ForeignKey('country.id'), nullable=False)
    collected_at = db.Column(db.DateTime, default=utcnow)

    user_relation = relationship('User', back_populates='collected_countries')
    country_relation = relationship('Country')

    __table_args__ = (db.UniqueConstraint('user_id', 'country_id', name='_user_country_uc'),)


class RegionProgress(db.Model):
    __tablename__ = 'region_progress'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    region_name = db.Column(db.String(100), nullable=False)
    correct_count = db.Column(db.Integer, default=0)
    unlocked = db.Column(db.Boolean, default=False)

    user_relation = relationship('User', back_populates='region_progress')

    __table_args__ = (db.UniqueConstraint('user_id', 'region_name', name='_user_region_uc'),)


class DailyCompletion(db.Model):
    __tablename__ = 'daily_completion'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    completed_date = db.Column(db.Date, nullable=False)
    is_correct = db.Column(db.Boolean, default=True, nullable=False)
    bonus_xp = db.Column(db.Integer, default=0)

    user_relation = relationship('User', back_populates='daily_completions')

    __table_args__ = (db.UniqueConstraint('user_id', 'completed_date', name='_user_daily_uc'),)


class QuizAttempt(db.Model):
    """Records every quiz answer for history, skill tracking, spaced repetition, and reports."""
    __tablename__ = 'quiz_attempt'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    country_id = db.Column(db.Integer, db.ForeignKey('country.id'), nullable=True)
    question_type = db.Column(db.String(50), nullable=False)
    question_text = db.Column(db.String(500), nullable=False)
    submitted_answer = db.Column(db.String(200), nullable=False)
    correct_answer = db.Column(db.String(200), nullable=False)
    is_correct = db.Column(db.Boolean, nullable=False)
    time_taken_ms = db.Column(db.Integer, nullable=True)
    quiz_mode = db.Column(db.String(50), default='practice')
    created_at = db.Column(db.DateTime, default=utcnow, index=True)

    user_relation = relationship('User', back_populates='quiz_attempts')
    country_relation = relationship('Country')


class CountryMastery(db.Model):
    """Tracks mastery level (0-5 stars) and Leitner spaced-repetition schedule per country."""
    __tablename__ = 'country_mastery'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    country_id = db.Column(db.Integer, db.ForeignKey('country.id'), nullable=False)
    stars = db.Column(db.Integer, default=0)
    categories_correct = db.Column(db.JSON, default=list)
    total_correct = db.Column(db.Integer, default=0)
    total_attempts = db.Column(db.Integer, default=0)
    last_answered = db.Column(db.DateTime, default=utcnow)
    mastered_at = db.Column(db.DateTime, nullable=True)
    next_review_at = db.Column(db.DateTime, nullable=True)
    interval_days = db.Column(db.Integer, default=1, nullable=False)
    consecutive_correct = db.Column(db.Integer, default=0, nullable=False)

    user_relation = relationship('User', back_populates='country_masteries')
    country_relation = relationship('Country')

    __table_args__ = (db.UniqueConstraint('user_id', 'country_id', name='_user_country_mastery_uc'),)


class ConceptMastery(db.Model):
    """Tracks comprehension and Leitner review schedule per geography concept/skill."""
    __tablename__ = 'concept_mastery'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    concept_key = db.Column(db.String(64), nullable=False)
    total_attempts = db.Column(db.Integer, default=0, nullable=False)
    total_correct = db.Column(db.Integer, default=0, nullable=False)
    consecutive_correct = db.Column(db.Integer, default=0, nullable=False)
    interval_days = db.Column(db.Integer, default=1, nullable=False)
    next_review_at = db.Column(db.DateTime, nullable=True)
    last_answered = db.Column(db.DateTime, default=utcnow)

    user_relation = relationship('User', back_populates='concept_masteries')

    __table_args__ = (db.UniqueConstraint('user_id', 'concept_key', name='_user_concept_mastery_uc'),)


class MissionProgress(db.Model):
    """Tracks user progress through story mode missions and themed journeys."""
    __tablename__ = 'mission_progress'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    mission_id = db.Column(db.String(50), nullable=False)
    questions_completed = db.Column(db.Integer, default=0)
    correct_count = db.Column(db.Integer, default=0)
    completed = db.Column(db.Boolean, default=False)
    completed_at = db.Column(db.DateTime, nullable=True)
    started_at = db.Column(db.DateTime, default=utcnow)

    user_relation = relationship('User', back_populates='mission_progress')

    __table_args__ = (db.UniqueConstraint('user_id', 'mission_id', name='_user_mission_uc'),)
