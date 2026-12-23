import base64
import json
import os
import unittest

from app import create_app, db
from app.models import ActiveChallenge, Continent, Country, QuizAttempt, User
from config import ProductionConfig, TestConfig


class CSRFTestConfig(TestConfig):
    WTF_CSRF_ENABLED = True


def _decode_session_cookie(client):
    c = client.get_cookie('session')
    if not c:
        return ''
    part = c.value.split('.')[0]
    pad = '=' * (-len(part) % 4)
    return base64.urlsafe_b64decode(part + pad).decode('utf-8', errors='ignore')


class SecurityAuthTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()
        with self.app.app_context():
            db.session.add(Continent(name='Europe'))
            db.session.add(Country(
                name='France', cca3='FRA', capital='Paris', continent_name='Europe',
                latitude=46.6, longitude=2.2, population=68000000, area=551695,
                flag_url_svg='https://example.com/fr.svg', landlocked=False,
                languages={'fra': 'French'}, borders=['ESP', 'DEU'],
            ))
            db.session.add(Country(
                name='Germany', cca3='DEU', capital='Berlin', continent_name='Europe',
                latitude=51.1, longitude=10.4, population=84000000, area=357022,
                flag_url_svg='https://example.com/de.svg', landlocked=False,
                languages={'deu': 'German'}, borders=['FRA'],
            ))
            victim = User(username='victim', display_name='SunnyOwl101', xp=500, score=500)
            victim.set_password('StrongPass123!')
            other = User(username='alice', display_name='BraveFox202', xp=100, score=100, show_on_leaderboard=True)
            other.set_password('AlicePass123!')
            db.session.add_all([victim, other])
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def _login(self, username='alice', password='AlicePass123!'):
        return self.client.post('/login', data={'username': username, 'password': password})

    def test_production_config_rejects_missing_secret(self):
        old_env = os.environ.pop('SECRET_KEY', None)
        old_cls = ProductionConfig.SECRET_KEY
        try:
            ProductionConfig.SECRET_KEY = ''
            with self.assertRaises(RuntimeError):
                ProductionConfig.validate()
            ProductionConfig.SECRET_KEY = 'a_very_secret_key_for_dev'
            with self.assertRaises(RuntimeError):
                ProductionConfig.validate()
        finally:
            ProductionConfig.SECRET_KEY = old_cls
            if old_env is not None:
                os.environ['SECRET_KEY'] = old_env

    def test_unauthenticated_quiz_start_cannot_hijack_account(self):
        res = self.client.post('/quiz', data={'start_quiz': '1', 'username': 'victim', 'mode': 'classic'})
        self.assertEqual(res.status_code, 302)
        self.assertIn('/login', res.headers.get('Location', ''))
        # Still cannot view private victim profile
        prof = self.client.get('/profile/victim')
        self.assertEqual(prof.status_code, 403)

    def test_answers_never_stored_in_session_cookie(self):
        self._login()
        self.client.post('/quiz/practice', data={'start_quiz': '1', 'mode': 'practice'})
        self.client.get('/quiz/practice')
        cookie_text = _decode_session_cookie(self.client)
        self.assertNotIn('correct_answer', cookie_text)
        self.assertNotIn('Paris', cookie_text)
        self.assertNotIn('Berlin', cookie_text)

    def test_map_quiz_requires_login_and_hides_target_coords(self):
        anon = self.client.get('/api/map-quiz-question')
        self.assertEqual(anon.status_code, 401)
        self._login()
        res = self.client.get('/api/map-quiz-question')
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn('challenge_token', data)
        self.assertNotIn('target_lat', data)
        self.assertNotIn('target_lng', data)

    def test_map_quiz_rejects_forged_distance_and_invalid_coords(self):
        self._login()
        q = self.client.get('/api/map-quiz-question').get_json()
        # Missing lat/lng (old forged distance_km payload) must be rejected
        bad = self.client.post('/api/map-quiz-answer', json={'distance_km': 0})
        self.assertEqual(bad.status_code, 400)
        oob = self.client.post('/api/map-quiz-answer', json={
            'challenge_token': q['challenge_token'], 'lat': 999, 'lng': 0,
        })
        self.assertEqual(oob.status_code, 400)

    def test_fact_match_validates_server_side_and_blocks_replay(self):
        self._login()
        with self.app.app_context():
            c3 = Country(
                name='Spain', cca3='ESP', capital='Madrid', continent_name='Europe',
                flag_url_svg='https://example.com/es.svg', languages={'spa': 'Spanish'},
            )
            db.session.add(c3)
            db.session.commit()
        self.client.get('/fact-match')
        with self.app.app_context():
            ch = ActiveChallenge.query.filter_by(game_type='fact_match').first()
            token = ch.token
            pairs = ch.payload_json['pairs']
        # Forged correct/total payload without matches is rejected
        bad = self.client.post('/fact-match/complete', json={'correct': 999, 'total': 999})
        self.assertEqual(bad.status_code, 400)
        # Valid matches succeed once
        good = self.client.post('/fact-match/complete', json={
            'challenge_token': token,
            'matches': [{'country_id': p['country_id'], 'fact_id': p['country_id']} for p in pairs],
        })
        self.assertEqual(good.status_code, 200)
        self.assertEqual(good.get_json()['correct'], len(pairs))
        # Replay blocked
        replay = self.client.post('/fact-match/complete', json={
            'challenge_token': token,
            'matches': [{'country_id': p['country_id'], 'fact_id': p['country_id']} for p in pairs],
        })
        self.assertEqual(replay.status_code, 400)

    def test_leaderboard_opt_in_and_uses_display_name(self):
        res = self.client.get('/leaderboard')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'BraveFox202', res.data)
        self.assertNotIn(b'alice', res.data)
        self.assertNotIn(b'SunnyOwl101', res.data)
        self.assertNotIn(b'victim', res.data)

    def test_private_profile_and_account_deletion(self):
        self._login('alice', 'AlicePass123!')
        self.assertEqual(self.client.get('/profile/victim').status_code, 403)
        self.assertEqual(self.client.get('/profile/alice').status_code, 200)
        # Wrong password refuses deletion
        bad_del = self.client.post('/account/delete', data={'confirm_password': 'wrong'})
        self.assertEqual(bad_del.status_code, 400)
        # Correct password deletes account & cascades
        ok_del = self.client.post('/account/delete', data={'confirm_password': 'AlicePass123!'})
        self.assertEqual(ok_del.status_code, 302)
        with self.app.app_context():
            self.assertIsNone(User.query.filter_by(username='alice').first())

    def test_logout_rejects_get_and_accepts_post(self):
        self._login()
        self.assertEqual(self.client.get('/logout').status_code, 405)
        self.assertEqual(self.client.post('/logout').status_code, 302)

    def test_csrf_enforced_when_enabled(self):
        csrf_app = create_app(CSRFTestConfig)
        client = csrf_app.test_client()
        res = client.post('/login', data={'username': 'x', 'password': 'y'})
        self.assertEqual(res.status_code, 400)


if __name__ == '__main__':
    unittest.main()
