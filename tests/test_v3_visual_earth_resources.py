import os
import random
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from flask_migrate import upgrade

from app import create_app, db, game_logic
from app.data_updater import (
    fetch_world_bank_indicators,
    seed_cia_governments,
    seed_verified_curated_facts,
    seed_verified_features,
    validate_no_fabricated_data,
)
from app.models import ActiveChallenge, Continent, Country, Landform, User
from config import TestConfig


class GeoQuestV3TestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()
        with self.app.app_context():
            db.session.add_all([
                Continent(name='Asia', description='Largest continent', area_sq_km=44579000, population=4800000000, latitude=34.0, longitude=100.6),
                Continent(name='Europe', description='Northern hemisphere continent', area_sq_km=10180000, population=745000000, latitude=54.5, longitude=15.2),
                Continent(name='South America', description='Western hemisphere continent', area_sq_km=17840000, population=436000000, latitude=-8.8, longitude=-55.5),
                Continent(name='Oceania', description='Pacific region', area_sq_km=8526000, population=46000000, latitude=-22.7, longitude=140.0),
            ])
            db.session.add_all([
                Country(
                    name='Japan', cca3='JPN', capital='Tokyo', continent_name='Asia', subregion='East Asia',
                    latitude=36.2, longitude=138.25, population=124000000, area=377975, landlocked=False,
                    flag_url_svg='https://flagcdn.com/jp.svg',
                    gdp_billion_usd=4435.16, gdp_ppp_billion_usd=6837.22,
                    gdp_per_capita_usd=35951, gdp_per_capita_ppp_usd=55422, gdp_year=2025,
                    currencies={'JPY': {'name': 'Japanese yen', 'symbol': '¥'}},
                    government_type='Parliamentary constitutional monarchy',
                    legal_system='Civil law system based on German model.',
                    gdp_agri_pct=1.0, gdp_industry_pct=29.0, gdp_services_pct=70.0,
                    arable_land_pct=11.7, renewable_energy_pct=8.5, natural_resource_rent_pct=0.1,
                    economy_data_year=2024,
                    natural_resources='Marine fisheries, forests, geothermal energy',
                    agricultural_products='Rice, green tea, seafood',
                    economic_highlights='Technology and robotics economy.',
                    unique_geographic_features='Volcanic island arc along four tectonic plates.',
                ),
                Country(
                    name='Chile', cca3='CHL', capital='Santiago', continent_name='South America', subregion='South America',
                    latitude=-35.67, longitude=-71.54, population=19600000, area=756102, landlocked=False,
                    flag_url_svg='https://flagcdn.com/cl.svg',
                    natural_resources='Copper, lithium, iron ore',
                ),
                Country(
                    name='Australia', cca3='AUS', capital='Canberra', continent_name='Oceania',
                    latitude=-25.27, longitude=133.77, population=26600000, area=7692024, landlocked=False,
                    flag_url_svg='https://flagcdn.com/au.svg',
                    natural_resources='Iron ore, bauxite, lithium, coal',
                ),
                Country(
                    name='Brazil', cca3='BRA', capital='Brasília', continent_name='South America',
                    latitude=-14.23, longitude=-51.92, population=216000000, area=8515767, landlocked=False,
                    flag_url_svg='https://flagcdn.com/br.svg',
                    natural_resources='Bauxite, iron ore, hydropower, timber',
                ),
                Country(
                    name='Fictionalia', cca3='FIC', capital='Nowhere', continent_name='Europe',
                    latitude=48.0, longitude=12.0, population=500000, area=10000, landlocked=True,
                ),
            ])
            user = User(username='ms_student', display_name='AtlasExplorer1', xp=0, score=0)
            user.set_password('MiddleSchool123!')
            db.session.add(user)
            db.session.commit()
            seed_verified_features()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def _login(self):
        self.client.post('/login', data={'username': 'ms_student', 'password': 'MiddleSchool123!'})

    def test_earth_and_landforms_and_explore_routes(self):
        for path in (
            '/earth', '/landforms',
            '/explore/islands', '/explore/lagoons', '/explore/straits',
            '/explore/deltas', '/explore/fjords',
            '/learn/earth-core-atmosphere', '/learn/resources-global-economy',
        ):
            res = self.client.get(path)
            self.assertEqual(res.status_code, 200, f'Failed route: {path}')

        earth_html = self.client.get('/earth').data.decode('utf-8')
        self.assertIn('Outer Core', earth_html)
        self.assertIn('Inner Core', earth_html)
        self.assertIn('geodynamo', earth_html.lower())
        self.assertIn('78.08', earth_html)

        lf_html = self.client.get('/landforms').data.decode('utf-8')
        self.assertIn('Venetian Lagoon', lf_html)
        self.assertIn('Bora Bora Lagoon', lf_html)
        self.assertIn('Maldives Coral Atolls', lf_html)

    def test_api_features_geojson_and_filtering(self):
        res = self.client.get('/api/features')
        self.assertEqual(res.status_code, 200)
        fc = res.get_json()
        self.assertEqual(fc['type'], 'FeatureCollection')
        self.assertGreater(len(fc['features']), 40)

        res_lag = self.client.get('/api/features?type=lagoons')
        self.assertEqual(res_lag.status_code, 200)
        lag_fc = res_lag.get_json()
        self.assertGreaterEqual(len(lag_fc['features']), 4)
        for feat in lag_fc['features']:
            self.assertEqual(feat['type'], 'Feature')
            self.assertEqual(feat['geometry']['type'], 'Point')
            self.assertEqual(feat['properties']['category'], 'lagoons')

    def test_country_detail_modern_atlas_layout_and_regional_context(self):
        res = self.client.get('/country/Japan')
        self.assertEqual(res.status_code, 200)
        html = res.data.decode('utf-8')
        # Rectangular flag frame, no circular crop or hover tooltip
        self.assertIn('hero-flag-rect', html)
        self.assertNotIn('border-radius: 50%', html)
        self.assertNotIn('flag-tooltip', html)
        # Latitude ruler, World Bank GDP quad + sector bar, curated resources, government/legal & Regional Context
        self.assertIn('Latitude Band Position', html)
        self.assertIn('GDP (Nominal)', html)
        self.assertIn('GDP (PPP)', html)
        self.assertIn('GDP per Capita (Nominal)', html)
        self.assertIn('GDP per Capita (PPP)', html)
        self.assertIn('Official Currencies', html)
        self.assertIn('Government &amp; Legal Structure', html)
        self.assertIn('Parliamentary constitutional monarchy', html)
        self.assertIn('GDP Sector Breakdown', html)
        self.assertIn('Core Natural Resources', html)
        self.assertIn('Regional Context (East Asia)', html)
        self.assertIn('Volcanic island arc', html)

    def test_world_bank_v3_six_new_indicators(self):
        def fake_get(url, timeout=30):
            resp = MagicMock()
            resp.raise_for_status.return_value = None
            mapping = {
                'NV.AGR.TOTL.ZS': 1.2,
                'NV.IND.TOTL.ZS': 28.4,
                'NV.SRV.TOTL.ZS': 70.4,
                'AG.LND.ARBL.ZS': 11.7,
                'EG.FEC.RNEW.ZS': 8.5,
                'NY.GDP.TOTL.RT.ZS': 0.1,
                'NY.GDP.PCAP.PP.CD': 55422.4,
            }
            rows = []
            for code, val in mapping.items():
                if code in url:
                    rows = [{'countryiso3code': 'JPN', 'date': '2024', 'value': val}]
            resp.json.return_value = [{'page': 1}, rows]
            return resp

        with self.app.app_context():
            with patch('app.data_updater.requests.get', side_effect=fake_get):
                ok = fetch_world_bank_indicators()
            self.assertTrue(ok)
            jp = Country.query.filter_by(cca3='JPN').first()
            self.assertAlmostEqual(jp.gdp_agri_pct, 1.2, places=1)
            self.assertAlmostEqual(jp.gdp_industry_pct, 28.4, places=1)
            self.assertAlmostEqual(jp.gdp_services_pct, 70.4, places=1)
            self.assertAlmostEqual(jp.arable_land_pct, 11.7, places=1)
            self.assertAlmostEqual(jp.renewable_energy_pct, 8.5, places=1)
            self.assertAlmostEqual(jp.natural_resource_rent_pct, 0.1, places=1)
            self.assertEqual(jp.gdp_per_capita_ppp_usd, 55422)
            self.assertEqual(jp.economy_data_year, 2024)

    def test_seed_cia_governments_real_codes_only(self):
        with self.app.app_context():
            ok = seed_cia_governments()
            self.assertTrue(ok)
            for code in ('JPN', 'AUS', 'BRA', 'CHL'):
                c = Country.query.filter_by(cca3=code).first()
                self.assertIsNotNone(c.government_type, f'Missing government_type for {code}')
                self.assertIsNotNone(c.legal_system, f'Missing legal_system for {code}')
            fic = Country.query.filter_by(cca3='FIC').first()
            self.assertIsNone(fic.government_type)
            self.assertIsNone(fic.legal_system)

    def test_zero_fabrication_on_v3_curated_fields(self):
        with self.app.app_context():
            seed_verified_curated_facts()
            fic = Country.query.filter_by(cca3='FIC').first()
            self.assertFalse(fic.is_curated)
            self.assertIsNone(fic.natural_resources)
            self.assertIsNone(fic.agricultural_products)
            self.assertIsNone(fic.economic_highlights)
            self.assertIsNone(fic.unique_geographic_features)
            jp = Country.query.filter_by(cca3='JPN').first()
            self.assertTrue(jp.is_curated)
            self.assertIsNotNone(jp.natural_resources)
            self.assertEqual(validate_no_fabricated_data(), [])

    def test_new_v3_quiz_generators_and_svg_quiz_render(self):
        self._login()
        rng = random.Random(42)
        with self.app.app_context():
            q_land = game_logic.generate_landform_visual_quiz_question(rng=rng)
            q_earth = game_logic.generate_earth_systems_quiz_question(rng=rng)
            q_econ = game_logic.generate_resources_economy_quiz_question(rng=rng)
            for q in (q_land, q_earth, q_econ):
                self.assertIsNotNone(q)
                self.assertIn(q['correct_answer'], q['options'])
                self.assertTrue(game_logic.build_reasoning_clue(q))
                self.assertTrue(game_logic.build_explanation(q)['text'])

        # Render /quiz with earth_systems skill and verify SVG 2-panel diagram renders
        res = self.client.get('/quiz/practice?skill=earth_systems')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'gq-diagram', res.data)

    def test_alembic_upgrade_from_v2_to_head(self):
        fd, db_path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        try:
            class MigCfg(TestConfig):
                SQLALCHEMY_DATABASE_URI = f'sqlite:///{db_path}'
                TESTING = True
            mig_app = create_app(MigCfg)
            migrations_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'migrations'))
            with mig_app.app_context():
                db.drop_all()
                upgrade(directory=migrations_dir, revision='939e20e6f294')
                upgrade(directory=migrations_dir, revision='head')
                self.assertEqual(Landform.query.count(), 0)
                db.session.remove()
                db.engine.dispose()
        finally:
            if os.path.exists(db_path):
                os.remove(db_path)


if __name__ == '__main__':
    unittest.main()
