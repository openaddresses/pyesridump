import importlib.util
import sys
import unittest
from unittest import mock

import responses

from esridump.dumper import EsriDumper
from esridump.errors import EsriDownloadError
from esridump.reproject import make_transformer, reproject_geometry

LAYER_URL = 'http://example.com/arcgis/rest/services/Utilities/MapServer/1'
FEATURE_URL = LAYER_URL + '/117'

WEB_MERCATOR_LINE = {
    'paths': [[[-10811255.6415, 5049348.4818], [-10811200.0, 5049400.0]]],
}


class TestSingleFeature(unittest.TestCase):
    def setUp(self):
        self.responses = responses.RequestsMock()
        self.responses.start()

    def tearDown(self):
        self.responses.stop(allow_assert=False)
        self.responses.reset()

    def _add_feature(self, geometry, spatial_reference=None):
        self.responses.add(
            'GET',
            FEATURE_URL + '?f=json',
            json={'feature': {'attributes': {'OBJECTID': 117, 'Phase': 'ABC'}, 'geometry': geometry}},
        )
        self.responses.add(
            'GET',
            LAYER_URL + '?f=json',
            json={'id': 1, 'name': 'Electric Lines', 'extent': {'spatialReference': spatial_reference}},
        )

    def test_feature_url_is_converted_to_wgs84(self):
        self._add_feature(WEB_MERCATOR_LINE, {'wkid': 102100, 'latestWkid': 3857})

        features = list(EsriDumper(FEATURE_URL))

        self.assertEqual(1, len(features))
        self.assertEqual({'OBJECTID': 117, 'Phase': 'ABC'}, features[0]['properties'])
        self.assertEqual('LineString', features[0]['geometry']['type'])
        lon, lat = features[0]['geometry']['coordinates'][0]
        self.assertAlmostEqual(-97.119162, lon, places=5)
        self.assertAlmostEqual(41.250416, lat, places=5)

    def test_feature_url_already_in_out_sr(self):
        self._add_feature({'x': -97.1, 'y': 41.2}, {'wkid': 4326})

        features = list(EsriDumper(FEATURE_URL))

        self.assertEqual([-97.1, 41.2], features[0]['geometry']['coordinates'])

    def test_feature_url_with_fields_and_no_geometry(self):
        self.responses.add(
            'GET',
            FEATURE_URL + '?f=json',
            json={'feature': {'attributes': {'OBJECTID': 117, 'Phase': 'ABC'}, 'geometry': WEB_MERCATOR_LINE}},
        )

        features = list(EsriDumper(FEATURE_URL, fields=['Phase'], request_geometry=False))

        self.assertEqual({'Phase': 'ABC'}, features[0]['properties'])
        self.assertIsNone(features[0]['geometry'])

    def test_feature_url_esrijson_output(self):
        self._add_feature(WEB_MERCATOR_LINE, {'wkid': 102100})

        features = list(EsriDumper(FEATURE_URL, output_format='esrijson'))

        lon, lat = features[0]['geometry']['paths'][0][0]
        self.assertAlmostEqual(-97.119162, lon, places=5)
        self.assertAlmostEqual(41.250416, lat, places=5)
        self.assertEqual(117, features[0]['attributes']['OBJECTID'])

    def test_feature_url_without_spatial_reference(self):
        self._add_feature(WEB_MERCATOR_LINE, None)

        with self.assertRaises(EsriDownloadError):
            list(EsriDumper(FEATURE_URL))


class TestReproject(unittest.TestCase):
    def test_web_mercator_origin(self):
        transform = make_transformer({'wkid': 102100}, 4326)
        self.assertEqual((0.0, 0.0), transform(0, 0))

    def test_reproject_keeps_z_and_handles_every_geometry_type(self):
        def shift(x, y):
            return x + 1, y + 2

        self.assertEqual({'x': 1, 'y': 2}, reproject_geometry({'x': 0, 'y': 0}, shift))
        self.assertEqual({'points': [[1, 2, 9]]}, reproject_geometry({'points': [[0, 0, 9]]}, shift))
        self.assertEqual(
            {'rings': [[[1, 2], [2, 2], [1, 3], [1, 2]]]},
            reproject_geometry({'rings': [[[0, 0], [1, 0], [0, 1], [0, 0]]], 'spatialReference': {'wkid': 1}}, shift),
        )

    def test_other_spatial_reference_without_pyproj(self):
        with mock.patch.dict(sys.modules, {'pyproj': None}), self.assertRaises(EsriDownloadError) as e:
            make_transformer({'wkid': 2264}, 4326)

        self.assertIn('esridump[proj]', str(e.exception))

    @unittest.skipUnless(importlib.util.find_spec('pyproj'), 'pyproj is not installed')
    def test_other_spatial_reference_with_pyproj(self):
        lon, lat = make_transformer({'wkid': 2264}, 4326)(2000000, 700000)

        self.assertAlmostEqual(-79.0, lon, places=6)
        self.assertAlmostEqual(35.673357, lat, places=5)
