import time
from collections import defaultdict
from datetime import date
from functools import wraps

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from . import data_updater, earth_content, game_logic, geo_shapes
from .learn_content import LEARN_TOPICS, get_topic
from .models import (
    ActiveChallenge,
    CollectedCountry,
    Continent,
    Country,
    DailyCompletion,
    DataSourceMeta,
    Desert,
    Forest,
    Landform,
    MissionProgress,
    Mountain,
    Ocean,
    QuizAttempt,
    River,
    User,
    UserAchievement,
    Volcano,
    Wonder,
    db,
    utcnow,
)

main_bp = Blueprint('main', __name__)

# Simple in-memory login throttle: {(ip, username): [timestamps]}
_LOGIN_FAILURES = defaultdict(list)
_LOGIN_WINDOW_SEC = 600
_LOGIN_MAX_FAILS = 10


def _is_rate_limited(ip, username):
    if not current_app.config.get('RATE_LIMIT_ENABLED', True):
        return False
    now = time.time()
    key = (ip or 'unknown', (username or '').lower())
    recent = [t for t in _LOGIN_FAILURES[key] if now - t < _LOGIN_WINDOW_SEC]
    _LOGIN_FAILURES[key] = recent
    return len(recent) >= _LOGIN_MAX_FAILS


def _record_login_failure(ip, username):
    if not current_app.config.get('RATE_LIMIT_ENABLED', True):
        return
    key = (ip or 'unknown', (username or '').lower())
    _LOGIN_FAILURES[key].append(time.time())


def _clear_login_failures(ip, username):
    key = (ip or 'unknown', (username or '').lower())
    _LOGIN_FAILURES.pop(key, None)


def get_current_user():
    """Return authenticated User strictly from server-verified session user_id."""
    user_id = session.get('user_id')
    if not user_id:
        return None
    user = db.session.get(User, user_id)
    if not user:
        session.clear()
        return None
    return user


def _is_json_request():
    if request.path.startswith('/api/') or request.path.endswith('/complete'):
        return True
    if request.is_json:
        return True
    accept = request.headers.get('Accept', '')
    return 'application/json' in accept and 'text/html' not in accept


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = get_current_user()
        if not user:
            if _is_json_request():
                return jsonify({'error': 'Authentication required.'}), 401
            return redirect(url_for('main.login', next=request.path))
        return view(*args, **kwargs)
    return wrapped


def _active_reading_level(user=None):
    if user:
        return user.reading_level or 'navigator'
    return session.get('reading_level', 'navigator')


def _reset_round_session():
    for key in (
        'lives', 'streak', 'round_score', 'streak_no_hints',
        'session_speed_bonuses', 'session_fast_answers',
        'quiz_mode', 'questions_answered_in_mode', 'quiz_skill',
        'current_challenge_token',
    ):
        session.pop(key, None)


@main_bp.app_context_processor
def inject_globals():
    user = get_current_user()
    theme = user.theme_pref if user else session.get('theme_pref', 'light')
    reduced_motion = user.reduced_motion if user else session.get('reduced_motion', False)
    reading_level = _active_reading_level(user)
    return {
        'current_user': user,
        'active_theme': theme,
        'active_reduced_motion': reduced_motion,
        'active_reading_level': reading_level,
    }


# ─────────────────────────────────────────────
# Public Exploration Routes
# ─────────────────────────────────────────────

@main_bp.route('/')
def index():
    continents = Continent.query.order_by(Continent.name).all()
    random_countries = (
        Country.query
        .filter((Country.flag_url_svg.isnot(None)) | (Country.flag_url_png.isnot(None)))
        .order_by(db.func.random())
        .limit(4)
        .all()
    )
    if len(random_countries) < 4:
        random_countries = Country.query.order_by(db.func.random()).limit(4).all()
    country_count = Country.query.count()
    return render_template(
        'index.html',
        continents=continents,
        random_countries=random_countries,
        country_count=country_count,
    )


@main_bp.route('/countries')
def list_countries():
    page = request.args.get('page', 1, type=int)
    search_term = request.args.get('search', '').strip()
    active_continent = request.args.get('continent', '').strip()
    query = Country.query
    if search_term:
        query = query.filter(Country.name.ilike(f'%{search_term}%'))
    if active_continent:
        query = query.filter(Country.continent_name == active_continent)
    countries_pagination = query.order_by(Country.name).paginate(page=page, per_page=20, error_out=False)
    continents = Continent.query.order_by(Continent.name).all()
    return render_template(
        'countries.html',
        countries_pagination=countries_pagination,
        search_term=search_term,
        active_continent=active_continent,
        continents=continents,
    )


def _resolve_regional_profile(continent_name=None, subregion=None):
    if not continent_name:
        return None
    reg_data = data_updater.load_verified_regions() or {}
    subregions = reg_data.get('subregions', {})
    continents = reg_data.get('continents', {})
    if subregion and subregion in subregions:
        profile = dict(subregions[subregion])
        profile['scope_label'] = subregion
        return profile
    if continent_name in continents:
        profile = dict(continents[continent_name])
        profile['scope_label'] = continent_name
        return profile
    return None


@main_bp.route('/country/<name>')
def country_detail(name):
    country = Country.query.filter_by(name=name).first_or_404()
    border_countries = []
    if country.borders:
        border_countries = Country.query.filter(Country.cca3.in_(country.borders)).order_by(Country.name).all()
    wb_meta = DataSourceMeta.query.filter_by(source_key='world_bank').first()
    hdi_meta = DataSourceMeta.query.filter_by(source_key='undp_hdi').first()
    rc_meta = DataSourceMeta.query.filter_by(source_key='countries_dataset').first()
    regional_profile = _resolve_regional_profile(country.continent_name, country.subregion)
    return render_template(
        'country_detail.html',
        country=country,
        border_countries=border_countries,
        wb_meta=wb_meta,
        hdi_meta=hdi_meta,
        rc_meta=rc_meta,
        regional_profile=regional_profile,
    )


@main_bp.route('/continents')
def list_continents():
    continents = Continent.query.order_by(Continent.name).all()
    return render_template('continents.html', continents=continents)


@main_bp.route('/continent/<name>')
def continent_detail(name):
    continent = Continent.query.filter_by(name=name).first_or_404()
    countries_in_continent = Country.query.filter_by(continent_name=name).order_by(Country.name).all()
    regional_profile = _resolve_regional_profile(continent.name)
    return render_template(
        'continent_detail.html',
        continent=continent,
        countries=countries_in_continent,
        regional_profile=regional_profile,
    )


def get_model_by_name(model_name_singular):
    model_map = {
        'ocean': Ocean,
        'mountain': Mountain,
        'river': River,
        'forest': Forest,
        'desert': Desert,
        'volcano': Volcano,
        'wonder': Wonder,
    }
    return model_map.get(model_name_singular.lower())


_LANDFORM_ROUTE_CATS = {
    'islands': 'island',
    'island': 'island',
    'lagoons': 'lagoon',
    'lagoon': 'lagoon',
    'straits': 'strait',
    'strait': 'strait',
    'deltas': 'delta',
    'delta': 'delta',
    'fjords': 'fjord',
    'fjord': 'fjord',
    'plateaus': 'plateau_canyon',
}


@main_bp.route('/explore/<feature_type>')
def explore_feature(feature_type):
    ft_lower = feature_type.lower()
    items = []
    if ft_lower in _LANDFORM_ROUTE_CATS:
        cat = _LANDFORM_ROUTE_CATS[ft_lower]
        items = Landform.query.filter_by(category=cat).order_by(Landform.name).all()
    else:
        if ft_lower.endswith('oes'):
            singular_name = ft_lower[:-2]
        elif ft_lower.endswith('s'):
            singular_name = ft_lower[:-1]
        else:
            singular_name = ft_lower
        model_cls = get_model_by_name(singular_name)
        if model_cls:
            items = model_cls.query.order_by(model_cls.name).all()
        else:
            current_app.logger.warning('No model found for feature type: %s', feature_type)
    return render_template('explore.html', items=items, feature_type=feature_type.capitalize())


@main_bp.route('/earth')
def earth_studio():
    return render_template(
        'earth.html',
        layers=earth_content.EARTH_LAYERS,
        geodynamo=earth_content.GEODYNAMO_FACTS,
        atmosphere=earth_content.ATMOSPHERE_LAYERS,
        gases=earth_content.ATMOSPHERE_GASES,
        boundaries=earth_content.TECTONIC_BOUNDARIES,
        sources=earth_content.EARTH_SOURCES,
        last_reviewed=earth_content.EARTH_LAST_REVIEWED,
    )


@main_bp.route('/landforms')
def landforms_atlas():
    examples = Landform.query.order_by(Landform.category, Landform.name).all()
    return render_template(
        'landforms.html',
        guide=earth_content.LANDFORM_GUIDE,
        examples=examples,
    )


@main_bp.route('/map')
def world_map():
    return render_template('map.html')


@main_bp.route('/learn')
def learn_index():
    return render_template('learn.html', topics=LEARN_TOPICS)


@main_bp.route('/learn/<slug>')
def learn_topic(slug):
    topic = get_topic(slug)
    if not topic:
        abort(404)
    examples = Country.query.filter(Country.name.in_(topic['example_countries'])).order_by(Country.name).all()
    return render_template('learn_topic.html', topic=topic, examples=examples, all_topics=LEARN_TOPICS)


@main_bp.route('/about')
def about():
    sources = DataSourceMeta.query.order_by(DataSourceMeta.name).all()
    return render_template('about.html', sources=sources)


@main_bp.route('/parents')
def parents_info():
    sources = DataSourceMeta.query.order_by(DataSourceMeta.name).all()
    return render_template('parents.html', sources=sources)


# ─────────────────────────────────────────────
# Auth, Preferences & Kid-Safe Identity
# ─────────────────────────────────────────────

@main_bp.route('/api/shuffle-handle')
def api_shuffle_handle():
    return jsonify({'handle': game_logic.generate_kid_safe_handle()})


@main_bp.route('/preferences', methods=['POST'])
def update_preferences():
    data = request.get_json(silent=True) or request.form
    user = get_current_user()
    theme = data.get('theme_pref')
    level = data.get('reading_level')
    reduced = data.get('reduced_motion')

    if theme in ('dark', 'light', 'high-contrast'):
        session['theme_pref'] = theme
        if user:
            user.theme_pref = theme
    if level in ('explorer', 'navigator', 'scholar'):
        session['reading_level'] = level
        if user:
            user.reading_level = level
    if reduced is not None:
        val = str(reduced).lower() in ('1', 'true', 'yes', 'on')
        session['reduced_motion'] = val
        if user:
            user.reduced_motion = val
    if user:
        db.session.commit()

    if request.is_json:
        return jsonify({'ok': True})
    return redirect(request.referrer or url_for('main.index'))


@main_bp.route('/register', methods=['GET', 'POST'])
def register():
    if get_current_user():
        return redirect(url_for('main.index'))

    error = None
    suggested_handle = game_logic.generate_kid_safe_handle()

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        chosen_handle = request.form.get('display_name', '').strip() or game_logic.generate_kid_safe_handle()
        reading_level = request.form.get('reading_level', 'navigator')
        if reading_level not in ('explorer', 'navigator', 'scholar'):
            reading_level = 'navigator'

        if not username or not password:
            error = 'Please fill in all fields.'
        elif len(username) < 3 or len(username) > 40:
            error = 'Username must be between 3 and 40 characters.'
        elif len(password) < 8:
            error = 'Password must be at least 8 characters long.'
        elif User.query.filter_by(username=username).first():
            error = 'That username is already taken. Please try another.'
        else:
            if User.query.filter_by(display_name=chosen_handle).first():
                chosen_handle = game_logic.generate_kid_safe_handle()
            user = User(
                username=username,
                display_name=chosen_handle,
                score=0,
                xp=0,
                show_on_leaderboard=False,
                profile_public=False,
                reading_level=reading_level,
            )
            user.set_password(password)
            db.session.add(user)
            db.session.commit()

            session.clear()
            session['user_id'] = user.id
            session['username'] = user.username
            session['reading_level'] = user.reading_level
            return redirect(url_for('main.index'))

    return render_template('register.html', error=error, suggested_handle=suggested_handle)


@main_bp.route('/login', methods=['GET', 'POST'])
def login():
    if get_current_user():
        return redirect(url_for('main.index'))

    error = None
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        ip = request.remote_addr

        if _is_rate_limited(ip, username):
            error = 'Too many failed attempts. Please wait a few minutes before trying again.'
            return render_template('login.html', error=error), 429

        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            _clear_login_failures(ip, username)
            if not user.display_name:
                user.display_name = game_logic.generate_kid_safe_handle()
                db.session.commit()
            session.clear()
            session['user_id'] = user.id
            session['username'] = user.username
            session['reading_level'] = user.reading_level
            session['theme_pref'] = user.theme_pref
            session['reduced_motion'] = user.reduced_motion
            next_url = request.args.get('next', '')
            if next_url.startswith('/') and not next_url.startswith('//'):
                return redirect(next_url)
            return redirect(url_for('main.index'))
        _record_login_failure(ip, username)
        error = 'Invalid username or password.'

    return render_template('login.html', error=error)


@main_bp.route('/logout', methods=['POST'])
def logout():
    session.clear()
    return redirect(url_for('main.index'))


@main_bp.route('/settings', methods=['GET', 'POST'])
@login_required
def settings():
    user = get_current_user()
    message = None
    error = None
    if request.method == 'POST':
        action = request.form.get('action', 'save')
        if action == 'shuffle_handle':
            user.display_name = game_logic.generate_kid_safe_handle()
            db.session.commit()
            message = f'Your new explorer handle is {user.display_name}!'
        else:
            user.show_on_leaderboard = request.form.get('show_on_leaderboard') == 'on'
            user.profile_public = request.form.get('profile_public') == 'on'
            level = request.form.get('reading_level', user.reading_level)
            if level in ('explorer', 'navigator', 'scholar'):
                user.reading_level = level
                session['reading_level'] = level
            theme = request.form.get('theme_pref', user.theme_pref)
            if theme in ('dark', 'light', 'high-contrast'):
                user.theme_pref = theme
                session['theme_pref'] = theme
            user.reduced_motion = request.form.get('reduced_motion') == 'on'
            session['reduced_motion'] = user.reduced_motion
            db.session.commit()
            message = 'Settings saved!'

    return render_template('settings.html', user=user, message=message, error=error)


@main_bp.route('/account/export')
@login_required
def export_account():
    user = get_current_user()
    attempts = QuizAttempt.query.filter_by(user_id=user.id).order_by(QuizAttempt.created_at.desc()).all()
    payload = {
        'username': user.username,
        'display_name': user.safe_display_name,
        'xp': user.xp or 0,
        'level': user.level,
        'daily_streak': user.daily_streak or 0,
        'reading_level': user.reading_level,
        'show_on_leaderboard': user.show_on_leaderboard,
        'profile_public': user.profile_public,
        'attempts': [
            {
                'type': a.question_type,
                'question': a.question_text,
                'submitted': a.submitted_answer,
                'correct': a.correct_answer,
                'is_correct': a.is_correct,
                'mode': a.quiz_mode,
                'at': a.created_at.isoformat() if a.created_at else None,
            }
            for a in attempts
        ],
    }
    import json
    return Response(
        json.dumps(payload, indent=2),
        mimetype='application/json',
        headers={'Content-Disposition': 'attachment; filename="geoquest-progress.json"'},
    )


@main_bp.route('/account/delete', methods=['POST'])
@login_required
def delete_account():
    user = get_current_user()
    password = request.form.get('confirm_password', '')
    if not user.check_password(password):
        return render_template(
            'settings.html',
            user=user,
            error='Incorrect password. Account was not deleted.',
        ), 400
    db.session.delete(user)
    db.session.commit()
    session.clear()
    return redirect(url_for('main.index'))


@main_bp.route('/profile')
@login_required
def my_profile():
    user = get_current_user()
    return redirect(url_for('main.profile', username=user.username))


@main_bp.route('/profile/<username>')
def profile(username):
    user = User.query.filter_by(username=username).first_or_404()
    viewer = get_current_user()
    is_owner = viewer is not None and viewer.id == user.id
    if not user.profile_public and not is_owner:
        return render_template('private_profile.html', display_name=user.safe_display_name), 403

    accuracy = 0
    if user.total_questions_answered and user.total_questions_answered > 0:
        accuracy = round((user.correct_answers_count / user.total_questions_answered) * 100)

    unlocked_ids = {a.achievement_id for a in user.achievements}
    achievements_list = []
    for ach_id, data in game_logic.ACHIEVEMENTS.items():
        is_unlocked = ach_id in unlocked_ids
        unlocked_time = None
        if is_unlocked:
            record = next((a for a in user.achievements if a.achievement_id == ach_id), None)
            if record and record.unlocked_at:
                unlocked_time = record.unlocked_at.strftime('%Y-%m-%d %H:%M')
        achievements_list.append({
            'id': ach_id,
            'title': data['title'],
            'description': data['description'],
            'icon': data['icon'],
            'bonus': data['bonus'],
            'unlocked': is_unlocked,
            'unlocked_at': unlocked_time,
        })

    collected_count = CollectedCountry.query.filter_by(user_id=user.id).count()
    total_countries = Country.query.count()
    skill_stats = game_logic.get_skill_stats(user.id)
    mastery_summary = game_logic.get_mastery_summary(user.id)

    return render_template(
        'profile.html',
        user=user,
        is_owner=is_owner,
        accuracy=accuracy,
        rank=user.rank_name,
        achievements=achievements_list,
        collected_count=collected_count,
        total_countries=total_countries,
        skill_stats=skill_stats,
        mastery_summary=mastery_summary,
    )


# ─────────────────────────────────────────────
# Quiz Routes (Server-Side ActiveChallenge)
# ─────────────────────────────────────────────

@main_bp.route('/quiz', methods=['GET', 'POST'])
@main_bp.route('/quiz/<mode>', methods=['GET', 'POST'])
@login_required
def quiz(mode='practice'):
    user = get_current_user()
    if mode not in game_logic.QUIZ_MODES:
        mode = 'practice'
    mode_cfg = game_logic.QUIZ_MODES[mode]

    if request.method == 'POST':
        data = request.form

        # 1. Start Quiz mode selection
        if 'start_quiz' in data:
            chosen_mode = data.get('mode', mode)
            if chosen_mode not in game_logic.QUIZ_MODES:
                chosen_mode = 'practice'
            chosen_cfg = game_logic.QUIZ_MODES[chosen_mode]
            _reset_round_session()
            session['quiz_mode'] = chosen_mode
            session['lives'] = chosen_cfg['lives']
            session['streak'] = 0
            session['round_score'] = 0
            session['streak_no_hints'] = 0
            session['session_speed_bonuses'] = 0
            session['session_fast_answers'] = 0
            session['questions_answered_in_mode'] = 0
            skill = data.get('skill', '').strip()
            if skill in game_logic.TYPE_GEN_MAP:
                session['quiz_skill'] = skill
            return redirect(url_for('main.quiz', mode=chosen_mode))

        # 2. Answer submission validated strictly against server-side ActiveChallenge
        token = data.get('challenge_token') or session.get('current_challenge_token')
        submitted_answer = data.get('answer')
        if not token or not submitted_answer:
            return jsonify({'error': 'Missing data or session expired. Please refresh.'}), 400

        ch = game_logic.get_valid_challenge(token, user.id, game_type='quiz')
        if not ch:
            return jsonify({'error': 'Question already answered or expired. Please load the next question.'}), 400

        payload = dict(ch.payload_json or {})
        ch.answered = True
        active_mode = payload.get('mode', session.get('quiz_mode', 'practice'))
        if active_mode not in game_logic.QUIZ_MODES:
            active_mode = 'practice'
        active_cfg = game_logic.QUIZ_MODES[active_mode]

        # Compute elapsed time strictly server-side
        elapsed_ms = max(0, int((utcnow() - ch.issued_at).total_seconds() * 1000))
        hint_used = bool(payload.get('hint_used', False))

        session_state = {
            'lives': session.get('lives', active_cfg['lives']),
            'streak': session.get('streak', 0),
            'round_score': session.get('round_score', 0),
            'streak_no_hints': session.get('streak_no_hints', 0),
            'session_speed_bonuses': session.get('session_speed_bonuses', 0),
            'session_fast_answers': session.get('session_fast_answers', 0),
        }

        result = game_logic.check_answer_and_update_score(
            user=user,
            q_meta=payload,
            submitted_answer=submitted_answer,
            time_taken_ms=elapsed_ms,
            mode=active_mode,
            hint_used=hint_used,
            session_state=session_state,
        )

        # Save counters back into session
        session['lives'] = session_state['lives']
        session['streak'] = session_state['streak']
        session['round_score'] = session_state['round_score']
        session['streak_no_hints'] = session_state['streak_no_hints']
        session['session_speed_bonuses'] = session_state['session_speed_bonuses']
        session['session_fast_answers'] = session_state['session_fast_answers']
        session.pop('current_challenge_token', None)

        answered_count = session.get('questions_answered_in_mode', 0) + 1
        session['questions_answered_in_mode'] = answered_count
        q_limit = active_cfg['question_limit']
        round_complete = bool(q_limit and answered_count >= q_limit and not result['game_over'])
        if round_complete:
            user.games_played = (user.games_played or 0) + 1
            db.session.commit()

        if result['correct']:
            parts = [f'Great job! +{result["points_earned"]} XP']
            if result['speed_bonus']:
                parts.append(f'⚡ Speed +{result["speed_bonus"]}')
            if result['streak_bonus']:
                parts.append(f'🔥 Streak +{result["streak_bonus"]}')
            feedback = '  '.join(parts)
        else:
            feedback = f'Good try! The answer is {result["correct_answer_was"]}.'

        response_data = {
            'correct': result['correct'],
            'points': result['points_earned'],
            'base_points': result['base_points'],
            'speed_bonus': result['speed_bonus'],
            'streak_bonus': result['streak_bonus'],
            'streak': result['streak'],
            'round_score': result['round_score'],
            'total_score': result['total_score'],
            'xp': result['xp'],
            'correct_answer_was': result['correct_answer_was'],
            'feedback': feedback,
            'lives': result['lives'],
            'max_lives': active_cfg['lives'],
            'game_over': result['game_over'],
            'round_complete': round_complete,
            'questions_answered': answered_count,
            'question_limit': q_limit,
            'newly_unlocked': result['newly_unlocked'],
            'explanation': result['explanation'],
        }

        if result['game_over'] or round_complete:
            _reset_round_session()

        return jsonify(response_data)

    # GET — mode selector when no active mode in session
    requested_skill = request.args.get('skill', '').strip()
    if requested_skill in game_logic.TYPE_GEN_MAP:
        _reset_round_session()
        session['quiz_mode'] = mode
        session['lives'] = mode_cfg['lives']
        session['streak'] = 0
        session['round_score'] = 0
        session['streak_no_hints'] = 0
        session['session_speed_bonuses'] = 0
        session['session_fast_answers'] = 0
        session['questions_answered_in_mode'] = 0
        session['quiz_skill'] = requested_skill

    if 'quiz_mode' not in session:
        return render_template('quiz_login.html', modes=game_logic.QUIZ_MODES)

    active_mode = session.get('quiz_mode', 'practice')
    if active_mode not in game_logic.QUIZ_MODES:
        active_mode = 'practice'
    active_cfg = game_logic.QUIZ_MODES[active_mode]

    if active_cfg['lives'] is not None and (session.get('lives') or 0) <= 0:
        _reset_round_session()
        return render_template('quiz_login.html', modes=game_logic.QUIZ_MODES)

    q_limit = active_cfg['question_limit']
    if q_limit and session.get('questions_answered_in_mode', 0) >= q_limit:
        _reset_round_session()
        return render_template('quiz_login.html', modes=game_logic.QUIZ_MODES)

    reading_level = _active_reading_level(user)
    skill = session.get('quiz_skill')
    if active_mode == 'smart_review':
        question_data = game_logic.get_spaced_repetition_question(user.id, reading_level=reading_level)
    else:
        question_data = game_logic.get_quiz_question(skill=skill, reading_level=reading_level)

    if not question_data:
        return render_template(
            'quiz.html', question=None, error_message='Could not load a question. Please refresh!',
            mode=active_mode, mode_cfg=active_cfg, streak=0, round_score=0, lives=active_cfg['lives'],
        )

    payload = dict(question_data)
    payload['mode'] = active_mode
    payload['hint_used'] = False
    payload['clue_stage'] = 0
    payload['eliminated_options'] = []
    ch = game_logic.create_challenge(user.id, 'quiz', payload)
    session['current_challenge_token'] = ch.token

    question_for_template = {
        'challenge_token': ch.token,
        'question': question_data['question_text'],
        'image_url': question_data.get('image_url'),
        'image_alt': question_data.get('image_alt', 'Geography quiz visual clue'),
        'diagram_key': question_data.get('diagram_key'),
        'diagram_caption': question_data.get('diagram_caption'),
        'options': question_data['options'],
        'question_type': question_data.get('type', ''),
        'question_type_label': game_logic.QUESTION_TYPE_LABELS.get(question_data.get('type', ''), ''),
        'difficulty': question_data.get('difficulty', 1),
        'review_reason': question_data.get('review_reason'),
    }

    return render_template(
        'quiz.html',
        question=question_for_template,
        streak=session.get('streak', 0),
        round_score=session.get('round_score', 0),
        user_xp=user.xp or 0,
        lives=session.get('lives', active_cfg['lives']),
        max_lives=active_cfg['lives'],
        questions_answered=session.get('questions_answered_in_mode', 0),
        question_limit=q_limit,
        mode=active_mode,
        mode_cfg=active_cfg,
    )


@main_bp.route('/quiz/hint', methods=['POST'])
@login_required
def quiz_hint():
    """Free 2-step scaffolded clue system:
      Step 1: Reasoning clue (no score penalty).
      Step 2: Eliminate 2 wrong options (only on 4-option questions).
    """
    user = get_current_user()
    data = request.get_json(silent=True) or {}
    token = data.get('challenge_token') or session.get('current_challenge_token')
    ch = game_logic.get_valid_challenge(token, user.id, game_type='quiz')
    if not ch:
        return jsonify({'error': 'No active question.'}), 400

    payload = dict(ch.payload_json or {})
    stage = int(payload.get('clue_stage', 0))
    options = payload.get('options', [])
    correct = payload.get('correct_answer')

    if stage == 0:
        clue_text = game_logic.build_reasoning_clue(payload)
        payload['clue_stage'] = 1
        payload['hint_used'] = True
        ch.payload_json = payload
        db.session.commit()
        return jsonify({
            'stage': 1,
            'clue': clue_text,
            'can_eliminate': len(options) >= 4,
            'eliminate': [],
            'cost': 0,
        })

    if stage == 1:
        if len(options) < 4:
            return jsonify({'error': 'No 50/50 elimination available for 2-choice questions.'}), 400
        wrong = [o for o in options if o != correct]
        import random
        random.shuffle(wrong)
        eliminate = wrong[:2]
        payload['clue_stage'] = 2
        payload['hint_used'] = True
        payload['eliminated_options'] = eliminate
        ch.payload_json = payload
        db.session.commit()
        return jsonify({
            'stage': 2,
            'clue': None,
            'can_eliminate': False,
            'eliminate': eliminate,
            'cost': 0,
        })

    return jsonify({'error': 'All clues already used for this question.'}), 400


@main_bp.route('/leaderboard')
def leaderboard():
    top_users = game_logic.get_leaderboard()
    return render_template('leaderboard.html', users=top_users)


# ─────────────────────────────────────────────
# Daily Challenge (Deterministic + Single Attempt)
# ─────────────────────────────────────────────

@main_bp.route('/daily', methods=['GET', 'POST'])
@login_required
def daily_challenge():
    user = get_current_user()
    today = date.today()
    existing = DailyCompletion.query.filter_by(user_id=user.id, completed_date=today).first()
    already_done = existing is not None

    if request.method == 'POST':
        if already_done:
            return jsonify({'error': "Already completed today's challenge!"}), 400

        token = request.form.get('challenge_token')
        submitted_answer = request.form.get('answer')
        if not token or not submitted_answer:
            return jsonify({'error': 'Missing data. Please refresh.'}), 400

        ch = game_logic.get_valid_challenge(token, user.id, game_type='daily')
        if not ch:
            return jsonify({'error': 'Daily challenge expired or already submitted.'}), 400

        payload = ch.payload_json or {}
        ch.answered = True
        correct_answer = payload['correct_answer']
        is_correct = (submitted_answer == correct_answer)

        _, country_id = game_logic._extract_question_info(payload.get('id'))
        game_logic.record_learning_outcome(
            user=user,
            question_type=payload.get('type', 'daily'),
            question_text=payload.get('question_text', 'Daily Challenge'),
            submitted_answer=submitted_answer,
            correct_answer=correct_answer,
            is_correct=is_correct,
            country_id=country_id,
            quiz_mode='daily',
            xp_delta=0,
        )
        bonus_info = game_logic.complete_daily_challenge(user, is_correct=is_correct, target_date=today)
        explanation = game_logic.build_explanation(payload)

        return jsonify({
            'correct': is_correct,
            'correct_answer_was': correct_answer,
            'bonus': bonus_info.get('bonus', 0),
            'daily_streak': bonus_info.get('daily_streak', user.daily_streak or 0),
            'total_score': user.xp or 0,
            'xp': user.xp or 0,
            'level': user.level,
            'newly_unlocked': bonus_info.get('newly_unlocked', []),
            'explanation': explanation,
        })

    question = None
    challenge_token = None
    if not already_done:
        question = game_logic.get_daily_question(target_date=today)
        if question:
            ch = game_logic.create_challenge(user.id, 'daily', question)
            challenge_token = ch.token

    return render_template(
        'daily.html',
        question=question,
        challenge_token=challenge_token,
        already_done=already_done,
        daily_record=existing,
        daily_streak=user.daily_streak or 0,
    )


# ─────────────────────────────────────────────
# Collection, Regions, Progress, History, Mastery
# ─────────────────────────────────────────────

@main_bp.route('/collection')
@login_required
def collection():
    user = get_current_user()
    collected = CollectedCountry.query.filter_by(user_id=user.id).all()
    collected_ids = {c.country_id for c in collected}
    collected_countries = (
        Country.query.filter(Country.id.in_(collected_ids)).order_by(Country.name).all()
        if collected_ids else []
    )
    total_countries = Country.query.count()
    return render_template(
        'collection.html',
        collected=collected_countries,
        total=total_countries,
        count=len(collected_countries),
    )


@main_bp.route('/regions')
@login_required
def region_progress():
    user = get_current_user()
    all_continents = ['Africa', 'Antarctica', 'Asia', 'Europe', 'North America', 'Oceania', 'South America']
    continent_icons = {
        'Africa': '🌍', 'Antarctica': '🧊', 'Asia': '🏯', 'Europe': '🗼',
        'North America': '🗽', 'Oceania': '🦘', 'South America': '🌿',
    }
    progress_map = {rp.region_name: rp for rp in user.region_progress}
    regions = []
    for name in all_continents:
        rp = progress_map.get(name)
        correct = rp.correct_count if rp else 0
        unlocked = rp.unlocked if rp else False
        pct = min(100, round(correct / game_logic.REGION_UNLOCK_THRESHOLD * 100))
        regions.append({
            'name': name,
            'icon': continent_icons.get(name, '🗺️'),
            'correct': correct,
            'threshold': game_logic.REGION_UNLOCK_THRESHOLD,
            'unlocked': unlocked,
            'pct': pct,
        })
    return render_template(
        'region_progress.html',
        regions=regions,
        unlocked_count=sum(1 for r in regions if r['unlocked']),
        total_count=len(regions),
    )


@main_bp.route('/progress')
@login_required
def progress_report():
    user = get_current_user()
    report = game_logic.get_weekly_report(user.id)
    skill_stats = game_logic.get_skill_stats(user.id)
    mastery_summary = game_logic.get_mastery_summary(user.id)
    return render_template(
        'progress.html',
        user=user,
        report=report,
        skill_stats=skill_stats,
        mastery=mastery_summary,
    )


@main_bp.route('/history')
@login_required
def quiz_history():
    user = get_current_user()
    show_filter = request.args.get('filter', 'all')
    limit = min(200, max(1, request.args.get('limit', 50, type=int)))
    if show_filter == 'wrong':
        attempts = (
            QuizAttempt.query.filter_by(user_id=user.id, is_correct=False)
            .order_by(QuizAttempt.created_at.desc()).limit(limit).all()
        )
    elif show_filter == 'correct':
        attempts = (
            QuizAttempt.query.filter_by(user_id=user.id, is_correct=True)
            .order_by(QuizAttempt.created_at.desc()).limit(limit).all()
        )
    else:
        attempts = game_logic.get_quiz_history(user.id, limit=limit)
    return render_template('history.html', attempts=attempts, current_filter=show_filter)


@main_bp.route('/mastery')
@login_required
def mastery():
    user = get_current_user()
    mastery_data = game_logic.get_mastery_summary(user.id)
    by_stars = {i: [] for i in range(6)}
    for m in mastery_data['masteries']:
        country = db.session.get(Country, m.country_id)
        if country:
            by_stars[m.stars].append({'country': country, 'mastery': m})
    return render_template('mastery.html', mastery=mastery_data, by_stars=by_stars)


# ─────────────────────────────────────────────
# Mini-Games (Two Truths, Comparison, Fact Match, Map Quiz)
# ─────────────────────────────────────────────

@main_bp.route('/two-truths', methods=['GET', 'POST'])
@login_required
def two_truths():
    user = get_current_user()
    if request.method == 'POST':
        token = request.form.get('challenge_token')
        submitted_raw = request.form.get('answer_index')
        if not token or submitted_raw is None:
            return jsonify({'error': 'Missing data. Please refresh.'}), 400
        try:
            submitted_idx = int(submitted_raw)
        except (ValueError, TypeError):
            return jsonify({'error': 'Invalid choice.'}), 400

        ch = game_logic.get_valid_challenge(token, user.id, game_type='two_truths')
        if not ch:
            return jsonify({'error': 'Question already answered or expired.'}), 400

        payload = ch.payload_json or {}
        statements = payload.get('statements', [])
        if submitted_idx < 0 or submitted_idx >= len(statements):
            return jsonify({'error': 'Choice out of range.'}), 400

        ch.answered = True
        correct_idx = int(payload['correct_index'])
        is_correct = (submitted_idx == correct_idx)
        xp_earned = 15 if is_correct else 0

        game_logic.record_learning_outcome(
            user=user,
            question_type='two_truths',
            question_text=f'Two Truths and a Lie: {payload.get("country_name", "")}',
            submitted_answer=statements[submitted_idx],
            correct_answer=payload['lie'],
            is_correct=is_correct,
            country_id=payload.get('country_id'),
            quiz_mode='two_truths',
            xp_delta=xp_earned,
        )
        newly_unlocked = game_logic.evaluate_achievements(user=user, is_correct=is_correct)
        db.session.commit()

        return jsonify({
            'correct': is_correct,
            'correct_index': correct_idx,
            'lie_text': payload['lie'],
            'explanation': payload.get('explanation_text', ''),
            'xp_earned': xp_earned,
            'xp': user.xp or 0,
            'newly_unlocked': newly_unlocked,
        })

    question = game_logic.generate_two_truths_question()
    challenge_token = None
    if question:
        ch = game_logic.create_challenge(user.id, 'two_truths', question)
        challenge_token = ch.token
    return render_template('two_truths.html', question=question, challenge_token=challenge_token)


@main_bp.route('/comparison', methods=['GET', 'POST'])
@login_required
def comparison_quiz():
    user = get_current_user()
    if request.method == 'POST':
        token = request.form.get('challenge_token')
        submitted = request.form.get('answer')
        if not token or not submitted:
            return jsonify({'error': 'Missing data. Please refresh.'}), 400

        ch = game_logic.get_valid_challenge(token, user.id, game_type='comparison')
        if not ch:
            return jsonify({'error': 'Question already answered or expired.'}), 400

        payload = ch.payload_json or {}
        ch.answered = True
        correct = payload['correct_answer']
        is_correct = (submitted == correct)
        xp_earned = 12 if is_correct else 0

        game_logic.record_learning_outcome(
            user=user,
            question_type='comparison',
            question_text=payload.get('question_text', 'Comparison'),
            submitted_answer=submitted,
            correct_answer=correct,
            is_correct=is_correct,
            country_id=payload.get('country_id'),
            quiz_mode='comparison',
            xp_delta=xp_earned,
        )
        newly_unlocked = game_logic.evaluate_achievements(user=user, is_correct=is_correct)
        db.session.commit()

        return jsonify({
            'correct': is_correct,
            'correct_answer': correct,
            'explanation': payload.get('explanation_text', ''),
            'xp_earned': xp_earned,
            'xp': user.xp or 0,
            'newly_unlocked': newly_unlocked,
        })

    question = game_logic.generate_comparison_question()
    challenge_token = None
    if question:
        ch = game_logic.create_challenge(user.id, 'comparison', question)
        challenge_token = ch.token
    return render_template('comparison.html', question=question, challenge_token=challenge_token)


@main_bp.route('/fact-match')
@login_required
def fact_match():
    user = get_current_user()
    round_data = game_logic.generate_fact_match_round(6)
    challenge_token = None
    if round_data:
        ch = game_logic.create_challenge(user.id, 'fact_match', round_data)
        challenge_token = ch.token
    return render_template('fact_match.html', round_data=round_data, challenge_token=challenge_token)


@main_bp.route('/fact-match/complete', methods=['POST'])
@login_required
def fact_match_complete():
    user = get_current_user()
    data = request.get_json(silent=True) or {}
    token = data.get('challenge_token')
    submitted_matches = data.get('matches')

    ch = game_logic.get_valid_challenge(token, user.id, game_type='fact_match')
    if not ch:
        return jsonify({'error': 'Round expired or already submitted.'}), 400
    if not isinstance(submitted_matches, list):
        return jsonify({'error': 'Invalid matches payload.'}), 400

    payload = ch.payload_json or {}
    valid_pairs = {int(p['country_id']): str(p['fact']).strip().lower() for p in payload.get('pairs', [])}
    total = len(valid_pairs)
    ch.answered = True

    seen_countries = set()
    correct_count = 0
    for m in submitted_matches:
        if not isinstance(m, dict):
            continue
        try:
            cid = int(m.get('country_id'))
            fid = int(m.get('fact_id'))
        except (TypeError, ValueError):
            continue
        if cid in seen_countries or cid not in valid_pairs or fid not in valid_pairs:
            continue
        seen_countries.add(cid)
        if valid_pairs[cid] == valid_pairs[fid]:
            correct_count += 1

    # Mild penalty-free bonus: XP per matched country (1st-try accuracy bonus if provided)
    xp_earned = correct_count * 8
    game_logic.record_learning_outcome(
        user=user,
        question_type='fact_match',
        question_text=f'Fact Match ({payload.get("fact_label", "Facts")})',
        submitted_answer=f'{correct_count}/{total} matched',
        correct_answer=f'{total}/{total} matched',
        is_correct=(correct_count == total and total > 0),
        quiz_mode='fact_match',
        xp_delta=xp_earned,
    )
    newly_unlocked = game_logic.evaluate_achievements(user=user, is_correct=(correct_count > 0))
    db.session.commit()

    return jsonify({
        'correct': correct_count,
        'total': total,
        'xp_earned': xp_earned,
        'total_xp': user.xp or 0,
        'newly_unlocked': newly_unlocked,
    })


@main_bp.route('/map-quiz')
@login_required
def map_quiz():
    return render_template('map_quiz.html')


@main_bp.route('/api/map-quiz-question')
@login_required
def api_map_quiz_question():
    user = get_current_user()
    reading_level = _active_reading_level(user)
    tier_max = game_logic.READING_LEVEL_MAX_TIER.get(reading_level, 2)
    question = game_logic.generate_map_quiz_question(tier_max=tier_max)
    if not question:
        return jsonify({'error': 'Could not generate question'}), 500

    ch = game_logic.create_challenge(user.id, 'map_quiz', question)
    # Never leak target coordinates to the browser before the user guesses!
    return jsonify({
        'challenge_token': ch.token,
        'country_name': question['country_name'],
        'flag_url': question['flag_url'],
    })


@main_bp.route('/api/map-quiz-answer', methods=['POST'])
@login_required
def api_map_quiz_answer():
    user = get_current_user()
    data = request.get_json(silent=True) or {}
    token = data.get('challenge_token')
    lat = data.get('lat')
    lng = data.get('lng')

    try:
        lat = float(lat)
        lng = float(lng)
    except (TypeError, ValueError):
        return jsonify({'error': 'Valid numeric lat and lng are required.'}), 400
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
        return jsonify({'error': 'Coordinates out of valid range.'}), 400

    ch = game_logic.get_valid_challenge(token, user.id, game_type='map_quiz')
    if not ch:
        return jsonify({'error': 'Question expired or already answered.'}), 400

    payload = ch.payload_json or {}
    ch.answered = True

    eval_res = geo_shapes.evaluate_map_guess(
        cca3=payload.get('cca3'),
        guess_lat=lat,
        guess_lng=lng,
        fallback_lat=payload.get('target_lat'),
        fallback_lng=payload.get('target_lng'),
    )
    inside = eval_res['inside']
    distance_km = eval_res['distance_km']

    is_correct = inside or distance_km < 1000
    if inside:
        xp = 25
    elif distance_km < 500:
        xp = 20
    elif distance_km < 1500:
        xp = 12
    elif distance_km < 3000:
        xp = 5
    else:
        xp = 0

    country_name = payload.get('country_name', 'the country')
    continent = payload.get('continent')
    explanation = (
        f'{country_name} is located in {continent}.'
        if continent else f'{country_name} is highlighted on the map.'
    )

    game_logic.record_learning_outcome(
        user=user,
        question_type='map_quiz',
        question_text=f'Locate {country_name} on the world map',
        submitted_answer='Inside border' if inside else f'{distance_km} km away',
        correct_answer=country_name,
        is_correct=is_correct,
        country_id=payload.get('country_id'),
        quiz_mode='map_quiz',
        xp_delta=xp,
    )
    newly_unlocked = game_logic.evaluate_achievements(user=user, is_correct=is_correct)
    db.session.commit()

    return jsonify({
        'correct': is_correct,
        'inside': inside,
        'used_polygon': eval_res['used_polygon'],
        'distance_km': round(distance_km),
        'xp_earned': xp,
        'total_xp': user.xp or 0,
        'target_lat': payload.get('target_lat'),
        'target_lng': payload.get('target_lng'),
        'target_geojson': geo_shapes.get_country_geojson(payload.get('cca3')),
        'explanation': explanation,
        'newly_unlocked': newly_unlocked,
    })


# ─────────────────────────────────────────────
# Story Mode / Themed Learning Journeys
# ─────────────────────────────────────────────

@main_bp.route('/missions')
@login_required
def missions():
    user = get_current_user()
    mission_list = game_logic.get_mission_status(user.id)
    return render_template('missions.html', missions=mission_list)


@main_bp.route('/mission/<mission_id>', methods=['GET', 'POST'])
@login_required
def mission_play(mission_id):
    user = get_current_user()
    mission_cfg = game_logic.MISSIONS.get(mission_id)
    if not mission_cfg:
        return redirect(url_for('main.missions'))

    progress = MissionProgress.query.filter_by(user_id=user.id, mission_id=mission_id).first()
    if not progress:
        progress = MissionProgress(
            user_id=user.id, mission_id=mission_id,
            questions_completed=0, correct_count=0,
        )
        db.session.add(progress)
        db.session.commit()

    if request.method == 'POST':
        if progress.completed:
            return jsonify({'error': 'Mission already completed!'}), 400

        token = request.form.get('challenge_token')
        submitted = request.form.get('answer')
        if not token or not submitted:
            return jsonify({'error': 'Missing data.'}), 400

        ch = game_logic.get_valid_challenge(token, user.id, game_type='mission')
        if not ch or (ch.payload_json or {}).get('mission_id') != mission_id:
            return jsonify({'error': 'Question expired or already submitted.'}), 400

        payload = ch.payload_json or {}
        ch.answered = True
        correct = payload['correct_answer']
        is_correct = (submitted == correct)

        progress.questions_completed = (progress.questions_completed or 0) + 1
        xp_earned = 15 if is_correct else 0
        if is_correct:
            progress.correct_count = (progress.correct_count or 0) + 1

        game_logic.record_learning_outcome(
            user=user,
            question_type=payload.get('type', 'mission'),
            question_text=payload.get('question_text', mission_cfg['name']),
            submitted_answer=submitted,
            correct_answer=correct,
            is_correct=is_correct,
            country_id=payload.get('country_id'),
            quiz_mode=f'mission:{mission_id}',
            xp_delta=xp_earned,
        )

        mission_done = progress.questions_completed >= mission_cfg['question_count']
        min_correct = max(1, int(mission_cfg['question_count'] * game_logic.MISSION_PASS_RATIO))
        mission_passed = mission_done and progress.correct_count >= min_correct
        newly_unlocked = []

        if mission_passed and not progress.completed:
            progress.completed = True
            progress.completed_at = utcnow()
            badge_id = mission_cfg['badge_id']
            existing_badge = UserAchievement.query.filter_by(user_id=user.id, achievement_id=badge_id).first()
            if not existing_badge:
                db.session.add(UserAchievement(user_id=user.id, achievement_id=badge_id))
                game_logic._sync_xp(user, mission_cfg['xp_reward'])
                newly_unlocked.append({
                    'title': f'{mission_cfg["icon"]} {mission_cfg["name"]}',
                    'bonus': mission_cfg['xp_reward'],
                })

        db.session.commit()
        explanation = game_logic.build_explanation(payload)

        return jsonify({
            'correct': is_correct,
            'correct_answer': correct,
            'questions_completed': progress.questions_completed,
            'correct_count': progress.correct_count,
            'total_questions': mission_cfg['question_count'],
            'mission_complete': mission_done,
            'mission_passed': mission_passed,
            'min_correct': min_correct,
            'newly_unlocked': newly_unlocked,
            'explanation': explanation,
            'xp': user.xp or 0,
        })

    if progress.completed:
        return render_template('mission_complete.html', mission=mission_cfg, progress=progress)

    # Allow retrying if player finished the round without reaching the pass threshold
    if request.args.get('retry') == '1' or (progress.questions_completed or 0) >= mission_cfg['question_count']:
        progress.questions_completed = 0
        progress.correct_count = 0
        ActiveChallenge.query.filter_by(user_id=user.id, game_type='mission', answered=False).update({'answered': True})
        db.session.commit()

    # Reuse existing unanswered mission question so refreshing can't skip hard questions
    open_ch = (
        ActiveChallenge.query
        .filter_by(user_id=user.id, game_type='mission', answered=False)
        .order_by(ActiveChallenge.issued_at.desc())
        .all()
    )
    existing_ch = next((c for c in open_ch if (c.payload_json or {}).get('mission_id') == mission_id), None)
    if existing_ch:
        question = existing_ch.payload_json
        challenge_token = existing_ch.token
    else:
        question = game_logic.get_mission_question(mission_id)
        challenge_token = None
        if question:
            payload = dict(question)
            payload['mission_id'] = mission_id
            ch = game_logic.create_challenge(user.id, 'mission', payload)
            challenge_token = ch.token

    return render_template(
        'mission_play.html',
        mission=mission_cfg,
        mission_id=mission_id,
        question=question,
        challenge_token=challenge_token,
        progress=progress,
    )


# ─────────────────────────────────────────────
# JSON APIs & Error Handlers
# ─────────────────────────────────────────────

@main_bp.route('/api/countries')
def api_countries():
    countries = Country.query.filter(
        Country.latitude.isnot(None),
        Country.longitude.isnot(None),
    ).all()
    return jsonify([
        {
            'name': c.name,
            'cca3': c.cca3 or '',
            'capital': c.capital or '',
            'population': c.population or 0,
            'area': c.area or 0,
            'continent': c.continent_name or 'Unknown',
            'flag_svg': c.flag_url_svg or c.flag_url_png or '',
            'lat': c.latitude,
            'lng': c.longitude,
            'url': url_for('main.country_detail', name=c.name),
        }
        for c in countries
    ])


@main_bp.route('/api/country-geojson/<cca3>')
def api_country_geojson(cca3):
    feat = geo_shapes.get_country_geojson(cca3)
    if not feat:
        return jsonify({'error': 'Polygon not found'}), 404
    return jsonify(feat)


@main_bp.route('/api/features')
def api_features():
    """Return verified physical features and landforms as a GeoJSON FeatureCollection."""
    raw_types = request.args.get('type', '').strip().lower()
    requested = {t.strip() for t in raw_types.split(',') if t.strip()} if raw_types else None

    def _want(key):
        return requested is None or key in requested

    features = []

    def _add(rows, category, metric_fn=None, subtitle_fn=None, diagram_key=None):
        for r in rows:
            if r.latitude is None or r.longitude is None:
                continue
            features.append({
                'type': 'Feature',
                'geometry': {
                    'type': 'Point',
                    'coordinates': [float(r.longitude), float(r.latitude)],
                },
                'properties': {
                    'name': r.name,
                    'category': category,
                    'subtitle': subtitle_fn(r) if subtitle_fn else getattr(r, 'location', '') or '',
                    'metric': metric_fn(r) if metric_fn else '',
                    'description': getattr(r, 'formation_summary', None) or getattr(r, 'description', '') or '',
                    'source': getattr(r, 'data_source', '') or '',
                    'as_of': getattr(r, 'as_of', '') or '',
                    'diagram_key': diagram_key or getattr(r, 'diagram_key', '') or '',
                },
            })

    if _want('oceans'):
        _add(Ocean.query.all(), 'oceans', lambda o: f'Avg {o.avg_depth_m:,} m deep' if o.avg_depth_m else '')
    if _want('mountains'):
        _add(Mountain.query.all(), 'mountains', lambda m: f'{m.elevation_m:,} m' if m.elevation_m else '')
    if _want('rivers'):
        _add(River.query.all(), 'rivers', lambda rv: f'{rv.length_km:,} km' if rv.length_km else '')
    if _want('deserts'):
        _add(Desert.query.all(), 'deserts', lambda d: f'{d.area_sq_km:,.0f} km²' if d.area_sq_km else '')
    if _want('forests'):
        _add(Forest.query.all(), 'forests', lambda f: f'{f.area_sq_km:,.0f} km²' if f.area_sq_km else '')
    if _want('volcanoes'):
        _add(Volcano.query.all(), 'volcanoes', lambda v: f'{v.elevation_m:,} m · {v.status or ""}'.strip(' ·') if v.elevation_m else (v.status or ''))
    if _want('wonders'):
        _add(Wonder.query.all(), 'wonders', lambda w: w.year_built or '')

    landform_filters = {'islands': 'island', 'lagoons': 'lagoon', 'straits': 'strait', 'deltas': 'delta', 'fjords': 'fjord', 'plateaus': 'plateau_canyon'}
    if _want('landforms'):
        _add(
            Landform.query.all(),
            'landforms',
            lambda lf: f'{lf.metric_label}: {lf.metric_value:,.0f} {lf.metric_unit or ""}'.strip() if lf.metric_value else '',
        )
    else:
        for req_key, db_cat in landform_filters.items():
            if _want(req_key):
                _add(
                    Landform.query.filter_by(category=db_cat).all(),
                    req_key,
                    lambda lf: f'{lf.metric_label}: {lf.metric_value:,.0f} {lf.metric_unit or ""}'.strip() if lf.metric_value else '',
                )

    return jsonify({'type': 'FeatureCollection', 'features': features})


@main_bp.app_errorhandler(404)
def page_not_found(e):
    return render_template('404.html'), 404


@main_bp.app_errorhandler(500)
def internal_server_error(e):
    current_app.logger.error('Server Error: %s', e, exc_info=True)
    return render_template('500.html'), 500
