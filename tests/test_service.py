import json
import os
import re
import tempfile
import unittest
from unittest import mock

import responses

import esridump.cli
from esridump.service import is_service_url, layer_filename, service_layers

SERVICE_URL = 'http://example.com/arcgis/rest/services/City/MapServer'

SERVICE_METADATA = {
    'layers': [
        {'id': 0, 'name': 'Utilities', 'subLayerIds': [1, 2]},
        {'id': 1, 'name': 'Electric Lines', 'parentLayerId': 0, 'subLayerIds': None},
        {'id': 2, 'name': 'Water Mains (2024)', 'parentLayerId': 0, 'subLayerIds': None},
        {'id': 3, 'name': 'Parcels', 'parentLayerId': -1, 'subLayerIds': None},
    ],
    'tables': [{'id': 4, 'name': 'Owners'}],
}


class TestServiceHelpers(unittest.TestCase):
    def test_is_service_url(self):
        self.assertTrue(is_service_url(SERVICE_URL))
        self.assertTrue(is_service_url(SERVICE_URL + '/'))
        self.assertTrue(is_service_url('http://example.com/arcgis/rest/services/City/FeatureServer?token=abc'))
        self.assertFalse(is_service_url(SERVICE_URL + '/1'))
        self.assertFalse(is_service_url(SERVICE_URL + '/1/117'))

    def test_service_layers_skips_group_layers_and_tables(self):
        layers = service_layers(SERVICE_METADATA, SERVICE_URL + '/')

        self.assertEqual([1, 2, 3], [layer['id'] for layer in layers])
        self.assertEqual(SERVICE_URL + '/2', layers[1]['url'])

    def test_service_layers_with_tables(self):
        layers = service_layers(SERVICE_METADATA, SERVICE_URL, include_tables=True)

        self.assertEqual([1, 2, 3, 4], [layer['id'] for layer in layers])

    def test_layer_filename(self):
        self.assertEqual('2_water-mains-2024.geojson', layer_filename({'id': 2, 'name': 'Water Mains (2024)'}, '.geojson'))
        self.assertEqual('7.geojsonl', layer_filename({'id': 7, 'name': '???'}, '.geojsonl'))


class TestServiceCommandline(unittest.TestCase):
    def setUp(self):
        self.responses = responses.RequestsMock(assert_all_requests_are_fired=False)
        self.responses.start()
        self.outdir = tempfile.mkdtemp()

        self.responses.add('GET', re.compile(r'.*/MapServer\?f=json'), json=SERVICE_METADATA)
        for layer_id, name in ((1, 'Electric Lines'), (3, 'Parcels'), (4, 'Owners')):
            self._add_layer(layer_id, name)

    def tearDown(self):
        self.responses.stop()
        self.responses.reset()

    def _add_layer(self, layer_id, name):
        layer_url = f'{SERVICE_URL}/{layer_id}'
        self.responses.add(
            'GET',
            re.compile(rf'{re.escape(layer_url)}\?f=json'),
            json={'name': name, 'maxRecordCount': 1000, 'objectIdField': 'OBJECTID', 'fields': []},
        )
        self.responses.add('GET', re.compile(rf'{re.escape(layer_url)}/query\?.*returnCountOnly'), json={'count': 1})
        self.responses.add(
            'GET',
            re.compile(rf'{re.escape(layer_url)}/query\?.*returnIdsOnly'),
            json={'objectIdFieldName': 'OBJECTID', 'objectIds': [layer_id]},
        )
        self.responses.add(
            'POST',
            f'{layer_url}/query',
            json={'features': [{'attributes': {'OBJECTID': layer_id, 'NAME': name}, 'geometry': {'x': 1, 'y': 2}}]},
        )

    def _run(self, *args):
        with mock.patch('sys.argv', ['esri2geojson', *args, '--pause-seconds', '0', '-q']):
            esridump.cli.main()

    def test_dumps_one_file_per_layer(self):
        self.responses.add('GET', re.compile(rf'{re.escape(SERVICE_URL)}/2\?f=json'), status=500)

        with self.assertRaises(SystemExit) as e:
            self._run(SERVICE_URL, self.outdir)

        self.assertIn('Could not dump 1 of 3 layers: 2 (Water Mains (2024))', str(e.exception.code))
        self.assertEqual(
            ['1_electric-lines.geojson', '2_water-mains-2024.geojson', '3_parcels.geojson'], sorted(os.listdir(self.outdir))
        )
        with open(os.path.join(self.outdir, '3_parcels.geojson')) as f:
            parcels = json.load(f)
        self.assertEqual('Parcels', parcels['features'][0]['properties']['NAME'])

    def test_include_tables(self):
        self._add_layer(2, 'Water Mains (2024)')

        self._run(SERVICE_URL, self.outdir, '--include-tables', '--jsonlines')

        self.assertEqual(
            ['1_electric-lines.geojsonl', '2_water-mains-2024.geojsonl', '3_parcels.geojsonl', '4_owners.geojsonl'],
            sorted(os.listdir(self.outdir)),
        )

    def test_service_url_needs_a_directory(self):
        for outfile in ('-', os.path.join(self.outdir, 'all.geojson')):
            with self.assertRaises(SystemExit) as e:
                self._run(SERVICE_URL, outfile)
            self.assertIn('is a service, so give a directory', str(e.exception.code))
