import copy
import unittest
from tools.validate import ROOT, validate_resource, validate_directory, validate_catalog


def sample():
    return {
        'schema_version': '1.0', 'id': 'water', 'name': {'zh': '水', 'en': 'Water'},
        'category': 'substance', 'description': '常见液体',
        'composition': {'formula': 'H2O', 'source_ids': ['nist']},
        'appearance': {'phase': 'liquid', 'description': '无色透明，条件约 20°C、常压'},
        'properties': [], 'formation': '液态水可由冷凝等过程形成',
        'storage': '使用合适的密闭容器，避免污染', 'applications': ['溶剂'],
        'acquisition': [{'kind': 'direct_collection', 'operation': 'collect',
                         'description': '从液态水体收集', 'conditions': ['存在液态水'],
                         'inputs': [], 'equipment': ['容器'], 'source_ids': ['nist']}],
        'sources': [{'id': 'nist', 'url': 'https://webbook.nist.gov/cgi/cbook.cgi?ID=C7732185',
                     'title': 'NIST Water', 'locator': 'Formula', 'accessed': '2026-10-27'}],
        'review': {'status': 'unreviewed'},
        'provenance': {'license': 'CC0-1.0', 'contributor': 'Example author'},
    }


class RegistryTests(unittest.TestCase):
    def test_valid_resource_and_mixture(self):
        self.assertEqual(validate_resource(sample()), [])
        d = sample(); d['category'] = 'mixture'
        d['composition'] = {'components': [{'name': '水', 'fraction_min': 0.9, 'fraction_max': 1.0}], 'source_ids': ['nist']}
        self.assertEqual(validate_resource(d), [])

    def test_unknown_composition_and_observation(self):
        d = sample()
        del d['composition']
        observe = d['acquisition'][0]
        observe.update(kind='observation', operation='other', inputs=[], equipment=[])
        for category in ('biological', 'mixture'):
            d['category'] = category
            self.assertEqual(validate_resource(d), [])
        for category in ('substance', 'mineral'):
            d['category'] = category
            self.assertTrue(validate_resource(d))
        d['category'] = 'biological'
        observe['operation'] = 'collect'
        self.assertTrue(validate_resource(d))
        observe['operation'] = 'other'
        observe['inputs'] = [{'resource_id': 'water', 'description': 'wrong input'}]
        self.assertTrue(validate_resource(d))

    def test_mobile_v1_text_preflight_is_stricter_than_contributor_checks(self):
        import json, tempfile
        from pathlib import Path
        d = sample()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'water.json'
            path.write_text(json.dumps(d))
            self.assertEqual(validate_directory(folder), [])
            self.assertTrue(validate_directory(folder, mobile_v1=True))
            d['name'].update(fr='Eau', es='Agua', ja='水', ko='물')
            d['descriptions'] = {'en': 'Liquid water', 'fr': 'Eau liquide', 'es': 'Agua líquida', 'ja': '液体の水', 'ko': '액체 상태의 물'}
            path.write_text(json.dumps(d))
            self.assertEqual(validate_directory(folder, mobile_v1=True), [])
            d['descriptions']['es'] = '\u3000\u200b'
            path.write_text(json.dumps(d))
            self.assertTrue(validate_directory(folder, mobile_v1=True))

    def test_acquisition_is_required(self):
        d = sample(); del d['acquisition']
        self.assertTrue(validate_resource(d))

    def test_processing_requires_inputs_and_equipment(self):
        d = sample(); a = d['acquisition'][0]; a.update(kind='processing', operation='distill')
        self.assertTrue(validate_resource(d))

    def test_unreferenced_claim_is_rejected(self):
        d = sample(); d['composition']['source_ids'] = ['invented']
        self.assertTrue(validate_resource(d))

    def test_unknown_unit_and_nonfinite_value_rejected(self):
        for value, unit in [(1, 'banana'), (float('nan'), 'kg/m3')]:
            d = sample(); d['properties'] = [{'name': 'density', 'value': value, 'unit': unit, 'conditions': '20°C, 1 atm', 'source_ids': ['nist']}]
            self.assertTrue(validate_resource(d))

    def test_empty_conditions_and_unknown_fields_rejected(self):
        for field in ['conditions', 'description']:
            d = sample(); d['acquisition'][0][field] = [] if field == 'conditions' else ''
            self.assertTrue(validate_resource(d))
        d = sample(); d['script'] = 'run arbitrary code'
        self.assertTrue(validate_resource(d))

    def test_inverted_mixture_range_rejected(self):
        d = sample(); d['category'] = 'mixture'
        d['composition'] = {'components': [{'name': 'water', 'fraction_min': 0.9, 'fraction_max': 0.1}], 'source_ids': ['nist']}
        self.assertTrue(validate_resource(d))

    def test_directory_duplicate_ids_rejected(self):
        import tempfile, json
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            for name in ['a', 'b']:
                Path(folder, name + '.json').write_text(json.dumps(sample()))
            self.assertTrue(validate_directory(Path(folder)))

    def test_public_catalog_indexes_every_resource_once(self):
        self.assertEqual(validate_catalog(ROOT), [])

    def test_catalog_rejects_unknown_ecosystem_and_unindexed_resource(self):
        import json, shutil, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shutil.copytree(ROOT / 'catalog', root / 'catalog')
            shutil.copytree(ROOT / 'resources', root / 'resources')
            index_file = root / 'catalog/resource-index.json'
            index = json.loads(index_file.read_text())
            index['resources'][0]['ecosystems'] = ['invented_biome']
            index_file.write_text(json.dumps(index))
            (root / 'resources/extra.json').write_text(json.dumps(sample() | {'id': 'extra'}))
            errors = validate_catalog(root)
            self.assertTrue(any('Unknown or missing ecosystem' in error for error in errors))
            self.assertTrue(any('Unindexed resource' in error for error in errors))

    def test_catalog_rejects_roles_for_nonliving_resources(self):
        import json, shutil, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shutil.copytree(ROOT / 'catalog', root / 'catalog')
            shutil.copytree(ROOT / 'resources', root / 'resources')
            path = root / 'catalog/resource-index.json'
            index = json.loads(path.read_text())
            water = next(item for item in index['resources'] if item['id'] == 'seawater')
            water['ecological_roles'] = ['producer']
            path.write_text(json.dumps(index))
            self.assertIn('Invalid ecological roles for: seawater', validate_catalog(root))

    def test_catalog_rejects_duplicate_id_and_path_escape(self):
        import json, shutil, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shutil.copytree(ROOT / 'catalog', root / 'catalog')
            shutil.copytree(ROOT / 'resources', root / 'resources')
            index_file = root / 'catalog/resource-index.json'
            index = json.loads(index_file.read_text())
            index['resources'].append(dict(index['resources'][0], path='../outside.json'))
            index_file.write_text(json.dumps(index))
            errors = validate_catalog(root)
            self.assertTrue(any('Duplicate indexed resource ID' in error for error in errors))
            self.assertTrue(any('Invalid or missing indexed resource path' in error for error in errors))

    def test_catalog_tier_requires_traceable_identity_and_names(self):
        d = catalog_sample()
        self.assertEqual(validate_resource(d), [])
        missing = catalog_sample(); del missing['review']['catalog']
        self.assertTrue(validate_resource(missing))
        unsourced = catalog_sample(); unsourced['review']['catalog']['names']['ja']['source_ids'] = []
        self.assertTrue(validate_resource(unsourced))
        invented = catalog_sample(); invented['review']['catalog']['names']['zh']['source_ids'] = ['invented']
        self.assertTrue(validate_resource(invented))
        latin = catalog_sample(); latin['name']['ko'] = '가짜 이름 (Abies alba)'
        latin['review']['catalog']['names']['ko'] = {'basis': 'scientific_name', 'source_ids': [], 'locator': 'none'}
        self.assertTrue(validate_resource(latin))
        latin['name']['ko'] = 'Abies alba'
        self.assertEqual(validate_resource(latin), [])
        dropped = catalog_sample(); dropped['name']['en'] = 'Silver fir'
        self.assertTrue(validate_resource(dropped))
        term = catalog_sample(); term['review']['catalog']['names']['fr']['basis'] = 'descriptive_term'
        self.assertTrue(validate_resource(term))

    def test_catalog_tier_directory_gate(self):
        import json, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'abies_alba.json'
            unreviewed = catalog_sample(); unreviewed['review'] = {'status': 'unreviewed'}
            path.write_text(json.dumps(unreviewed))
            self.assertEqual(validate_directory(folder), [])
            self.assertTrue(validate_directory(folder, catalog_tier=True))
            path.write_text(json.dumps(catalog_sample()))
            self.assertEqual(validate_directory(folder, catalog_tier=True), [])


def catalog_sample():
    d = sample()
    del d['composition']
    d['acquisition'][0].update(kind='observation', operation='other', inputs=[], equipment=[])
    d.update(id='abies_alba', category='biological', name={
        'zh': '银冷杉（Abies alba）', 'en': 'European silver fir (Abies alba)', 'fr': 'Sapin blanc (Abies alba)',
        'es': 'Abeto blanco (Abies alba)', 'ja': 'ヨーロッパモミ（Abies alba）', 'ko': 'Abies alba'})
    d['sources'] = [
        {'id': 'gbif', 'url': 'https://www.gbif.org/species/2685484', 'title': 'GBIF Abies alba',
         'locator': 'Taxon key 2685484', 'accessed': '2026-12-08'},
        {'id': 'wikidata', 'url': 'https://www.wikidata.org/wiki/Q146992', 'title': 'Wikidata Abies alba',
         'locator': 'Q146992 labels', 'accessed': '2026-12-08'}]
    d['acquisition'][0]['source_ids'] = ['gbif']
    label = {'basis': 'source_label', 'source_ids': ['wikidata'], 'locator': 'Q146992 label'}
    d['review'] = {'status': 'catalog_checked', 'catalog': {
        'checked': '2026-12-08', 'method': 'GBIF accepted name and Wikidata labels',
        'identity': {'source_ids': ['gbif'], 'accepted_name': 'Abies alba', 'locator': 'GBIF 2685484 ACCEPTED'},
        'names': {'zh': label, 'en': label, 'fr': label, 'es': label, 'ja': label,
                  'ko': {'basis': 'scientific_name', 'source_ids': [], 'locator': 'no sourced Korean name'}}}}
    return d


if __name__ == '__main__':
    unittest.main()
