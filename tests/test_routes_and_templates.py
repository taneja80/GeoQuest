import unittest

from app import create_app, db
from app.models import ActiveChallenge, Continent, Country, User
from config import TestConfig


class RoutesAndTemplatesTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()
        with self.app.app_context():
            db.session.add(Continent(name='Europe', description='Europe continent'))
            db.session.add(Continent(name='Oceania', description='Oceania continent'))
            db.session.add(Country(
                name="Côte d'Ivoire", cca3='CIV', capital="Yamoussoukro",
                continent_name=None,  # Tests None continent guard
                latitude=-25.2744, longitude=133.7751,  # Southern hemisphere lat test
                population=28000000, area=322463, landlocked=False,
                flag_url_svg='https://example.com/ci.svg',
            ))
            db.session.add(Country(
                name='Australia', cca3='AUS', capital='Canberra',
                continent_name='Oceania', latitude=-25.2744, longitude=133.7751,
                population=26600000, area=7692024, landlocked=False,
                flag_url_svg='https://example.com/au.svg',
            ))
            user = User(username='kid1', display_name='HappyPanda12', xp=0, score=0)
            user.set_password('KidSafe123!')
            db.session.add(user)
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def _login(self):
        self.client.post('/login', data={'username': 'kid1', 'password': 'KidSafe123!'})

    def test_public_pages_render(self):
        for path in ('/', '/countries', '/continents', '/map', '/learn', '/learn/latitude-seasons', '/about', '/parents', '/leaderboard'):
            res = self.client.get(path)
            self.assertEqual(res.status_code, 200, f'Failed route: {path}')

    def test_country_detail_handles_none_continent_and_southern_lat(self):
        res = self.client.get("/country/C%C3%B4te%20d%27Ivoire")
        self.assertEqual(res.status_code, 200)
        # Must NOT display double-negative "-25.2744° S"
        self.assertNotIn(b'-25.2744\xc2\xb0 S', res.data)
        self.assertIn(b'25.2744\xc2\xb0 S', res.data)
        self.assertIn(b'Flashcard Mode', res.data)
        # Empty cards should be hidden when fields are None
        self.assertNotIn(b'Geography & Natural Wonders', res.data)
        self.assertNotIn(b'Economy & Money', res.data)

    def test_map_sri_hash_matches_country_detail(self):
        m = self.client.get('/map').data.decode('utf-8')
        cd = self.client.get('/country/Australia').data.decode('utf-8')
        self.assertIn('sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=', m)
        self.assertIn('sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=', cd)

    def test_mission_completion_no_nameerror(self):
        self._login()
        for _ in range(5):
            self.client.get('/mission/capitals_101')
            with self.app.app_context():
                ch = ActiveChallenge.query.filter_by(game_type='mission', answered=False).first()
                token = ch.token
                ans = ch.payload_json['correct_answer']
            res = self.client.post('/mission/capitals_101', data={
                'challenge_token': token, 'answer': ans,
            })
            self.assertEqual(res.status_code, 200)
            payload = res.get_json()
            self.assertTrue(payload['correct'])
        self.assertTrue(payload['mission_complete'])
        self.assertTrue(payload['mission_passed'])

    def test_quiz_two_step_clue_flow(self):
        self._login()
        self.client.post('/quiz/practice', data={'start_quiz': '1', 'mode': 'practice'})
        page = self.client.get('/quiz/practice')
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'aria-live="polite"', page.data)
        with self.app.app_context():
            ch = ActiveChallenge.query.filter_by(game_type='quiz', answered=False).first()
            token = ch.token
            opt_count = len(ch.payload_json['options'])
        step1 = self.client.post('/quiz/hint', json={'challenge_token': token})
        self.assertEqual(step1.status_code, 200)
        self.assertEqual(step1.get_json()['stage'], 1)
        if opt_count >= 4:
            step2 = self.client.post('/quiz/hint', json={'challenge_token': token})
            self.assertEqual(step2.status_code, 200)
            self.assertEqual(len(step2.get_json()['eliminate']), 2)
            step3 = self.client.post('/quiz/hint', json={'challenge_token': token})
            self.assertEqual(step3.status_code, 400)


if __name__ == '__main__':
    unittest.main()
