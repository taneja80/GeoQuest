import random
import unittest
from datetime import date, timedelta

from app import create_app, db
from app.game_logic import (
    LEITNER_INTERVALS,
    check_answer_and_update_score,
    complete_daily_challenge,
    generate_border_hop_quiz_question,
    generate_climate_hemisphere_quiz_question,
    generate_comparison_question,
    generate_density_scale_quiz_question,
    generate_fact_match_round,
    generate_timezone_quiz_question,
    generate_two_truths_question,
    get_daily_question,
    get_mission_question,
    get_spaced_repetition_question,
    get_weekly_report,
)
from app.models import (
    Continent,
    Country,
    CountryMastery,
    DailyCompletion,
    QuizAttempt,
    User,
    UserAchievement,
    utcnow,
)
from config import TestConfig


class GameLogicTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.session.add_all([Continent(name='Europe'), Continent(name='Oceania'), Continent(name='Asia')])
        self.france = Country(
            name='France', cca3='FRA', capital='Paris', continent_name='Europe',
            population=68000000, population_year=2024, area=551695,
            latitude=46.6, longitude=2.2, landlocked=False,
            languages={'fra': 'French'}, timezones=['UTC+01:00'],
            borders=['ESP'], flag_url_svg='https://example.com/fr.svg', difficulty_tier=1,
        )
        self.spain = Country(
            name='Spain', cca3='ESP', capital='Madrid', continent_name='Europe',
            population=48000000, population_year=2024, area=505990,
            latitude=40.4, longitude=-3.7, landlocked=False,
            languages={'spa': 'Spanish'}, timezones=['UTC+01:00'],
            borders=['FRA', 'PRT'], flag_url_svg='https://example.com/es.svg', difficulty_tier=1,
        )
        self.portugal = Country(
            name='Portugal', cca3='PRT', capital='Lisbon', continent_name='Europe',
            population=10500000, population_year=2024, area=92212,
            latitude=39.4, longitude=-8.2, landlocked=False,
            languages={'por': 'Portuguese'}, timezones=['UTC+00:00'],
            borders=['ESP'], flag_url_svg='https://example.com/pt.svg', difficulty_tier=1,
        )
        self.japan = Country(
            name='Japan', cca3='JPN', capital='Tokyo', continent_name='Asia',
            population=124000000, population_year=2024, area=377975,
            latitude=36.2, longitude=138.2, landlocked=False,
            languages={'jpn': 'Japanese'}, timezones=['UTC+09:00'],
            borders=[], flag_url_svg='https://example.com/jp.svg', difficulty_tier=1,
            forest_area_pct=68.4,
        )
        self.australia = Country(
            name='Australia', cca3='AUS', capital='Canberra', continent_name='Oceania',
            population=26600000, population_year=2024, area=7692024,
            latitude=-25.27, longitude=133.77, landlocked=False,
            languages={'eng': 'English'}, timezones=['UTC+10:00'],
            borders=[], flag_url_svg='https://example.com/au.svg', difficulty_tier=1,
            forest_area_pct=17.4,
        )
        self.brazil = Country(
            name='Brazil', cca3='BRA', capital='Brasília', continent_name='South America',
            population=216000000, population_year=2024, area=8515767,
            latitude=-14.23, longitude=-51.92, landlocked=False,
            languages={'por': 'Portuguese'}, timezones=['UTC-03:00'],
            borders=[], flag_url_svg='https://example.com/br.svg', difficulty_tier=1,
            forest_area_pct=59.4,
        )
        self.user = User(username='learner', display_name='CleverOtter99', xp=0, score=0)
        self.user.set_password('SafePass123!')
        db.session.add_all([Continent(name='South America'), self.france, self.spain, self.portugal, self.japan, self.australia, self.brazil, self.user])
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def test_daily_question_is_deterministic_same_day(self):
        d = date(2026, 6, 15)
        q1 = get_daily_question(target_date=d)
        q2 = get_daily_question(target_date=d)
        self.assertEqual(q1['id'], q2['id'])
        self.assertEqual(q1['options'], q2['options'])
        self.assertEqual(q1['correct_answer'], q2['correct_answer'])

    def test_daily_wrong_answer_locks_retry(self):
        d = date(2026, 6, 16)
        r1 = complete_daily_challenge(self.user, is_correct=False, target_date=d)
        self.assertFalse(r1['already_done'])
        self.assertEqual(r1['bonus'], 0)
        r2 = complete_daily_challenge(self.user, is_correct=True, target_date=d)
        self.assertTrue(r2['already_done'])
        rec = DailyCompletion.query.filter_by(user_id=self.user.id, completed_date=d).first()
        self.assertIsNotNone(rec)
        self.assertFalse(rec.is_correct)

    def test_hint_resets_no_hint_streak(self):
        state = {'lives': 3, 'streak': 0, 'round_score': 0, 'streak_no_hints': 4}
        q_meta = {
            'id': f'capital_{self.france.id}',
            'country_id': self.france.id,
            'type': 'capital',
            'question_text': 'What is the capital of France?',
            'correct_answer': 'Paris',
        }
        check_answer_and_update_score(
            self.user, q_meta, 'Paris', mode='classic', hint_used=True, session_state=state,
        )
        self.assertEqual(state['streak_no_hints'], 0)
        unlocked = {a.achievement_id for a in self.user.achievements}
        self.assertNotIn('no_hint_hero', unlocked)

    def test_marathon_unlimited_lives_never_decrement(self):
        state = {'lives': None, 'streak': 2, 'round_score': 20}
        q_meta = {
            'id': f'capital_{self.france.id}',
            'country_id': self.france.id,
            'type': 'capital',
            'question_text': 'Capital of France?',
            'correct_answer': 'Paris',
        }
        res = check_answer_and_update_score(
            self.user, q_meta, 'WrongCity', mode='marathon', session_state=state,
        )
        self.assertIsNone(res['lives'])
        self.assertFalse(res['game_over'])

    def test_fact_match_unique_facts(self):
        for _ in range(10):
            rd = generate_fact_match_round(4, rng=random.Random(42))
            self.assertIsNotNone(rd)
            fact_vals = [p['fact'].strip().lower() for p in rd['pairs']]
            self.assertEqual(len(fact_vals), len(set(fact_vals)))

    def test_conceptual_generators(self):
        rng = random.Random(7)
        bh = generate_border_hop_quiz_question(rng=rng)
        self.assertIsNotNone(bh)
        self.assertEqual(bh['correct_answer'], 'Spain')

        cl = generate_climate_hemisphere_quiz_question(rng=rng, target_country=self.australia)
        self.assertIsNotNone(cl)
        self.assertIn('explanation_text', cl)

        tz = generate_timezone_quiz_question(rng=rng, target_country=self.portugal)
        self.assertIsNotNone(tz)
        self.assertIn('UTC', tz['question_text'])

        dn = generate_density_scale_quiz_question(rng=rng)
        self.assertIsNotNone(dn)
        self.assertIn('explanation_text', dn)

    def test_two_truths_no_same_category_contradiction(self):
        for seed in range(15):
            q = generate_two_truths_question(rng=random.Random(seed))
            self.assertIsNotNone(q)
            self.assertEqual(len(q['statements']), 3)
            # If lie mentions continent, no other statement should say "It is located in"
            if 'It is located in' in q['lie']:
                other = [s for s in q['statements'] if s != q['lie']]
                for s in other:
                    self.assertNotIn('It is located in', s)

    def test_comparison_includes_explanation_values(self):
        q = generate_comparison_question(rng=random.Random(3))
        self.assertIsNotNone(q)
        self.assertIn('vs.', q['explanation_text'])

    def test_mission_sql_filter_stays_in_continent(self):
        for seed in range(10):
            q = get_mission_question('oceania_quest', rng=random.Random(seed))
            self.assertIsNotNone(q)
            cid = q.get('country_id')
            if cid:
                c = db.session.get(Country, cid)
                self.assertEqual(c.continent_name, 'Oceania')

    def test_weekly_report_uses_mastered_at_not_last_answered(self):
        old_mastered = utcnow() - timedelta(days=20)
        m = CountryMastery(
            user_id=self.user.id,
            country_id=self.france.id,
            stars=5,
            categories_correct=['capital', 'flag', 'continent', 'landlocked', 'language'],
            total_correct=5,
            total_attempts=5,
            mastered_at=old_mastered,
            last_answered=utcnow(),  # answered recently!
        )
        db.session.add(m)
        db.session.commit()
        report = get_weekly_report(self.user.id)
        self.assertEqual(report['new_countries_mastered'], 0)

    def test_leitner_spaced_repetition_and_target(self):
        q_meta = {
            'id': f'capital_{self.japan.id}',
            'country_id': self.japan.id,
            'type': 'capital',
            'question_text': 'Capital of Japan?',
            'correct_answer': 'Tokyo',
        }
        state = {'lives': None, 'streak': 0, 'round_score': 0}
        check_answer_and_update_score(self.user, q_meta, 'Tokyo', mode='practice', session_state=state)
        m = CountryMastery.query.filter_by(user_id=self.user.id, country_id=self.japan.id).first()
        self.assertEqual(m.consecutive_correct, 1)
        self.assertEqual(m.interval_days, LEITNER_INTERVALS[0])

        # Mark due now and confirm Smart Review targets Japan
        m.next_review_at = utcnow() - timedelta(hours=1)
        db.session.commit()
        q = get_spaced_repetition_question(self.user.id, rng=random.Random(1))
        self.assertEqual(q.get('country_id'), self.japan.id)

    def test_perfect_game_uses_round_score_not_lifetime_xp(self):
        self.user.xp = 500
        self.user.score = 500
        db.session.commit()
        state = {'lives': 3, 'streak': 0, 'round_score': 0}
        q_meta = {
            'id': f'capital_{self.france.id}',
            'country_id': self.france.id,
            'type': 'capital',
            'question_text': 'Capital of France?',
            'correct_answer': 'Paris',
        }
        check_answer_and_update_score(self.user, q_meta, 'Paris', mode='classic', session_state=state)
        unlocked = {a.achievement_id for a in UserAchievement.query.filter_by(user_id=self.user.id).all()}
        self.assertNotIn('perfect_game', unlocked)

    def test_category_achievement_off_by_one_fixed(self):
        # Insert 49 correct capital attempts; 50th should unlock capital_master immediately
        for _ in range(49):
            db.session.add(QuizAttempt(
                user_id=self.user.id, country_id=self.france.id,
                question_type='capital', question_text='Q', submitted_answer='Paris',
                correct_answer='Paris', is_correct=True, quiz_mode='practice',
            ))
        db.session.commit()
        state = {'lives': None, 'streak': 0, 'round_score': 0}
        q_meta = {
            'id': f'capital_{self.france.id}',
            'country_id': self.france.id,
            'type': 'capital',
            'question_text': 'Capital of France?',
            'correct_answer': 'Paris',
        }
        res = check_answer_and_update_score(self.user, q_meta, 'Paris', mode='practice', session_state=state)
        ids = {a['id'] for a in res['newly_unlocked']}
        self.assertIn('capital_master', ids)


if __name__ == '__main__':
    unittest.main()
