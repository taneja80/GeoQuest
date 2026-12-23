import os
import unittest
from unittest.mock import MagicMock, patch

from app import _auto_update_if_stale, create_app, db
from app.data_updater import (
    fetch_and_update_countries,
    fetch_world_bank_indicators,
    seed_undp_hdi,
    seed_verified_curated_facts,
    validate_no_fabricated_data,
)
from app.models import Continent, Country, DataSourceMeta
from config import TestConfig


class DataUpdaterTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.session.add(Continent(name='Europe'))
        db.session.add(Continent(name='Asia'))
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def test_auto_update_skips_in_testing(self):
        with patch('app.data_updater.update_all_data') as mock_upd:
            _auto_update_if_stale(self.app)
            mock_upd.assert_not_called()

    def test_validation_gate_rejects_partial_rest_countries(self):
        fake_resp = MagicMock()
        fake_resp.raise_for_status.return_value = None
        fake_resp.json.return_value = [
            {'cca3': 'FRA', 'name': {'common': 'France'}, 'continents': ['Europe'], 'latlng': [46.0, 2.0]},
        ]
        with patch('app.data_updater.requests.get', return_value=fake_resp):
            ok = fetch_and_update_countries(min_countries=10)
        self.assertFalse(ok)
        self.assertEqual(Country.query.count(), 0)
        meta = DataSourceMeta.query.filter_by(source_key='countries_dataset').first()
        self.assertEqual(meta.status, 'failed')

    def test_mledoze_region_mapping_and_flagcdn_urls(self):
        sample = [
            {
                'cca2': 'FR', 'cca3': 'FRA', 'independent': True,
                'name': {'common': 'France', 'official': 'French Republic'},
                'capital': ['Paris'], 'region': 'Europe', 'subregion': 'Western Europe',
                'area': 551695, 'latlng': [46, 2], 'landlocked': False,
                'borders': ['ESP'], 'languages': {'fra': 'French'},
            },
            {
                'cca2': 'BR', 'cca3': 'BRA', 'independent': True,
                'name': {'common': 'Brazil', 'official': 'Federative Republic of Brazil'},
                'capital': ['Brasília'], 'region': 'Americas', 'subregion': 'South America',
                'area': 8515767, 'latlng': [-10, -55], 'landlocked': False,
                'borders': [], 'languages': {'por': 'Portuguese'},
            },
            {
                'cca2': 'CA', 'cca3': 'CAN', 'independent': True,
                'name': {'common': 'Canada', 'official': 'Canada'},
                'capital': ['Ottawa'], 'region': 'Americas', 'subregion': 'North America',
                'area': 9984670, 'latlng': [60, -95], 'landlocked': False,
                'borders': ['USA'], 'languages': {'eng': 'English'},
            },
            {
                'cca2': 'XX', 'cca3': 'XXX', 'independent': False,
                'name': {'common': 'SomeTerritory'}, 'region': 'Oceania',
            },
        ]
        db.session.add_all([Continent(name='South America'), Continent(name='North America')])
        db.session.commit()
        fake_resp = MagicMock()
        fake_resp.raise_for_status.return_value = None
        fake_resp.json.return_value = sample
        with patch('app.data_updater.requests.get', return_value=fake_resp):
            ok = fetch_and_update_countries(min_countries=3)
        self.assertTrue(ok)
        self.assertIsNone(Country.query.filter_by(cca3='XXX').first())
        br = Country.query.filter_by(cca3='BRA').first()
        ca = Country.query.filter_by(cca3='CAN').first()
        fr = Country.query.filter_by(cca3='FRA').first()
        self.assertEqual(br.continent_name, 'South America')
        self.assertEqual(ca.continent_name, 'North America')
        self.assertEqual(fr.flag_url_svg, 'https://flagcdn.com/fr.svg')

    def test_world_bank_indicator_parsing_with_reference_year(self):
        db.session.add(Country(name='Japan', cca3='JPN', continent_name='Asia', area=377975))
        db.session.commit()

        def fake_get(url, timeout=30):
            resp = MagicMock()
            resp.raise_for_status.return_value = None
            if 'SP.POP.TOTL' in url:
                resp.json.return_value = [{'page': 1}, [{'countryiso3code': 'JPN', 'date': '2024', 'value': 123975371}]]
            elif 'NY.GDP.MKTP.CD' in url:
                resp.json.return_value = [{'page': 1}, [{'countryiso3code': 'JPN', 'date': '2024', 'value': 4026210000000}]]
            elif 'AG.LND.FRST.ZS' in url:
                resp.json.return_value = [{'page': 1}, [{'countryiso3code': 'JPN', 'date': '2022', 'value': 68.4}]]
            else:
                resp.json.return_value = [{'page': 1}, []]
            return resp

        with patch('app.data_updater.requests.get', side_effect=fake_get):
            ok = fetch_world_bank_indicators()
        self.assertTrue(ok)
        jp = Country.query.filter_by(cca3='JPN').first()
        self.assertEqual(jp.population, 123975371)
        self.assertEqual(jp.population_year, 2024)
        self.assertAlmostEqual(jp.gdp_billion_usd, 4026.21, places=2)
        self.assertEqual(jp.gdp_year, 2024)
        self.assertAlmostEqual(jp.forest_area_pct, 68.4, places=1)

    def test_undp_hdi_loads_real_values_only(self):
        db.session.add(Country(name='Switzerland', cca3='CHE', continent_name='Europe'))
        db.session.add(Country(name='Nowhere', cca3='ZZZ', continent_name='Europe'))
        db.session.commit()
        ok = seed_undp_hdi()
        self.assertTrue(ok)
        che = Country.query.filter_by(cca3='CHE').first()
        nowhere = Country.query.filter_by(cca3='ZZZ').first()
        self.assertIsNotNone(che.undp_hdi)
        self.assertIsNotNone(che.hdi_year)
        self.assertEqual(che.hdi_ranking, 1)
        self.assertIsNone(nowhere.undp_hdi)
        self.assertIsNone(nowhere.hdi_ranking)

    def test_no_fabricated_data_for_uncurated_countries(self):
        db.session.add(Country(name='Fictionalia', cca3='FIC', continent_name='Europe'))
        db.session.add(Country(name='China', cca3='CHN', continent_name='Asia'))
        db.session.commit()
        seed_verified_curated_facts()
        fic = Country.query.filter_by(cca3='FIC').first()
        chn = Country.query.filter_by(cca3='CHN').first()
        self.assertFalse(fic.is_curated)
        self.assertIsNone(fic.major_rivers)
        self.assertIsNone(fic.major_mountains)
        self.assertIsNone(fic.national_animal)
        self.assertTrue(chn.is_curated)
        self.assertNotIn("world's largest population", chn.fun_facts.lower())
        self.assertEqual(validate_no_fabricated_data(), [])

    def test_auto_update_does_not_stamp_on_failure(self):
        stamp = os.path.join(self.app.instance_path, '.last_data_update')
        if os.path.exists(stamp):
            os.remove(stamp)
        self.app.config['TESTING'] = False
        self.app.config['AUTO_UPDATE_DATA'] = True
        with patch('app.data_updater.update_all_data', return_value=False):
            _auto_update_if_stale(self.app)
        self.assertFalse(os.path.exists(stamp))


if __name__ == '__main__':
    unittest.main()
