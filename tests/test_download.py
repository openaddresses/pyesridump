import os
import responses
import unittest
import re

from esridump.dumper import EsriDumper
from esridump.errors import EsriDownloadError


class TestEsriDownload(unittest.TestCase):
    def setUp(self):
        self.responses = responses.RequestsMock()
        self.responses.start()

        self.fake_url = 'http://example.com'

    def tearDown(self):
        self.responses.stop()
        self.responses.reset()

    def add_fixture_response(self, url_re, file, method='POST', **kwargs):
        with open(os.path.join('tests/fixtures', file), 'rb') as f:
            self.responses.add(
                method=method,
                url=re.compile(url_re),
                body=f.read(),
                match_querystring=True,
                **kwargs
            )

    def test_object_id_enumeration(self):
        self.add_fixture_response(
            r'.*/\?f=json.*',
            'us-ca-carson/us-ca-carson-metadata.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnCountOnly=true.*',
            'us-ca-carson/us-ca-carson-count-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnIdsOnly=true.*',
            'us-ca-carson/us-ca-carson-ids-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*query.*',
            'us-ca-carson/us-ca-carson-0.json',
            method='POST',
        )

        dump = EsriDumper(self.fake_url)
        data = list(dump)

        self.assertEqual(6, len(data))

    def test_statistics_pagination(self):
        self.add_fixture_response(
            r'.*/\?f=json.*',
            'us-ms-madison/us-ms-madison-metadata.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnCountOnly=true.*',
            'us-ms-madison/us-ms-madison-count-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*outStatistics=.*',
            'us-ms-madison/us-ms-madison-outStatistics.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnIdsOnly=true.*',
            'us-ms-madison/us-ms-madison-ids-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnIdsOnly=true.*',
            'us-ms-madison/us-ms-madison-ids-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*query.*',
            'us-ms-madison/us-ms-madison-0.json',
            method='POST',
        )

        dump = EsriDumper(self.fake_url)
        data = list(dump)

        self.assertEqual(1, len(data))

    def test_advanced_query_pagination(self):
        self.add_fixture_response(
            r'.*/\?f=json.*',
            'us-esri-test/us-esri-test-metadata.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnCountOnly=true.*',
            'us-esri-test/us-esri-test-count-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*query.*',
            'us-esri-test/us-esri-test-0.json',
            method='POST',
        )

        dump = EsriDumper(self.fake_url)
        data = list(dump)

        self.assertEqual(1000, len(data))

    def test_advanced_query_pagination_incorrect_outfield_name(self):
        self.add_fixture_response(
            r'.*/\?f=json.*',
            'us-ca-tuolumne/us-ca-tuolumne-metadata.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnCountOnly=true.*',
            'us-ca-tuolumne/us-ca-tuolumne-count-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*outStatistics=.*',
            'us-ca-tuolumne/us-ca-tuolumne-statistics.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnIdsOnly=true.*',
            'us-ca-tuolumne/us-ca-tuolumne-ids-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnIdsOnly=true.*',
            'us-ca-tuolumne/us-ca-tuolumne-ids-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*query.*',
            'us-ca-tuolumne/us-ca-tuolumne-0.json',
            method='POST',
        )

        dump = EsriDumper(self.fake_url)
        data = list(dump)

        self.assertEqual(15, len(data))

    def test_oid_enumeration_when_wrong_min_max_is_given(self):
        self.add_fixture_response(
            r'.*/\?f=json.*',
            'us-fl-polk/us-fl-polk-metadata.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnCountOnly=true.*',
            'us-fl-polk/us-fl-polk-count-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*outStatistics=.*',
            'us-fl-polk/us-fl-polk-statistics.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnIdsOnly=true.*',
            'us-fl-polk/us-fl-polk-ids-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnIdsOnly=true.*',
            'us-fl-polk/us-fl-polk-ids-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*query.*',
            'us-fl-polk/us-fl-polk-0.json',
            method='POST',
        )

        dump = EsriDumper(self.fake_url)
        data = list(dump)

        self.assertEqual(10, len(data))

    def test_oid_enumeration_when_statistics_doesnt_work(self):
        self.add_fixture_response(
            r'.*/\?f=json.*',
            'us-mi-kent/us-mi-kent-metadata.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnCountOnly=true.*',
            'us-mi-kent/us-mi-kent-count-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*outStatistics=.*',
            'us-mi-kent/us-mi-kent-statistics.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnIdsOnly=true.*',
            'us-mi-kent/us-mi-kent-ids-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*query.*',
            'us-mi-kent/us-mi-kent-0.json',
            method='POST',
        )

        dump = EsriDumper(self.fake_url)
        data = list(dump)

        self.assertEqual(15, len(data))

    def test_coerces_floats_to_integer(self):
        self.add_fixture_response(
            r'.*/\?f=json.*',
            'us-mo-columbia/us-mo-columbia-metadata.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnCountOnly=true.*',
            'us-mo-columbia/us-mo-columbia-count-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnIdsOnly=true.*',
            'us-mo-columbia/us-mo-columbia-ids-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*query.*',
            'us-mo-columbia/us-mo-columbia-0.json',
            method='POST',
        )

        dump = EsriDumper(self.fake_url)
        data = list(dump)

        self.assertEqual(43, len(data))

    def test_proxy_requests(self):
        self.add_fixture_response(
            r'http://proxy/\?http://example\.com\?f=json',
            'us-mo-columbia/us-mo-columbia-metadata.json',
            method='GET',
        )
        self.add_fixture_response(
            r'http://proxy/\?http://example\.com/.*returnCountOnly=true.*',
            'us-mo-columbia/us-mo-columbia-count-only.json',
            method='GET',
        )
        self.add_fixture_response(
            r'http://proxy/\?http://example\.com/.*returnIdsOnly=true.*',
            'us-mo-columbia/us-mo-columbia-ids-only.json',
            method='GET',
        )
        self.add_fixture_response(
            r'http://proxy/\?http://example\.com/.*query.*',
            'us-mo-columbia/us-mo-columbia-0.json',
            method='POST',
        )

        dump = EsriDumper(self.fake_url, proxy='http://proxy?')
        data = list(dump)

        self.assertEqual(43, len(data))

    def test_handles_timeout_error(self):
        self.add_fixture_response(
            r'.*/\?f=json.*',
            'us-mo-columbia/us-mo-columbia-metadata.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnCountOnly=true.*',
            'us-mo-columbia/us-mo-columbia-count-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnIdsOnly=true.*',
            'us-mo-columbia/us-mo-columbia-ids-only.json',
            method='GET',
        )
        import socket
        self.responses.add(
            method='POST',
            url=re.compile('.*query.*'),
            body=socket.timeout(),
        )

        dump = EsriDumper(self.fake_url)
        with self.assertRaisesRegex(EsriDownloadError, "Timeout when connecting to URL"):
            list(dump)

    def test_handles_value_error(self):
        self.add_fixture_response(
            r'.*/\?f=json.*',
            'us-mo-columbia/us-mo-columbia-metadata.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnCountOnly=true.*',
            'us-mo-columbia/us-mo-columbia-count-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnIdsOnly=true.*',
            'us-mo-columbia/us-mo-columbia-ids-only.json',
            method='GET',
        )
        self.responses.add(
            method='POST',
            url=re.compile('.*query.*'),
            body=ValueError(),
        )

        dump = EsriDumper(self.fake_url)
        with self.assertRaisesRegex(EsriDownloadError, "Could not parse JSON"):
            list(dump)

    def test_handles_exception(self):
        self.add_fixture_response(
            r'.*/\?f=json.*',
            'us-mo-columbia/us-mo-columbia-metadata.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnCountOnly=true.*',
            'us-mo-columbia/us-mo-columbia-count-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnIdsOnly=true.*',
            'us-mo-columbia/us-mo-columbia-ids-only.json',
            method='GET',
        )
        self.responses.add(
            method='POST',
            url=re.compile('.*query.*'),
            body=Exception(),
        )

        dump = EsriDumper(self.fake_url, pause_seconds=0.01)
        with self.assertRaisesRegex(EsriDownloadError, "Could not connect to URL"):
            list(dump)

    def test_geo_queries_when_oid_enumeration_doesnt_work(self):
        self.add_fixture_response(
            r'.*/\?f=json.*',
            'us-il-cook/metadata.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnCountOnly=true.*',
            'us-il-cook/count-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnIdsOnly=true.*',
            'us-il-cook/ids-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*geometry=.*',
            'us-il-cook/page-full.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*geometry=.*',
            'us-il-cook/page-partial.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*geometry=.*',
            'us-il-cook/page-partial.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*geometry=.*',
            'us-il-cook/page-partial.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*geometry=.*',
            'us-il-cook/page-partial.json',
            method='GET',
        )

        dump = EsriDumper(self.fake_url)
        data = list(dump)

        # Note that this count is entirely fake because of the deduping happening
        # This test is only designed to make sure we're splitting into smaller
        # bounding boxes.

        self.assertEqual(2, len(data))

    def test_empty_result_set_short_circuits(self):
        self.add_fixture_response(
            r'.*/\?f=json.*',
            'us-il-chicago/metadata.json',
            method='GET',
        )

        self.add_fixture_response(
            '.*returnCountOnly=true.*',
            'us-il-chicago/count-only.json',
            method='GET',
        )

        dump = EsriDumper(self.fake_url)
        data = list(dump)

        self.assertEqual(0, len(data))

    def test_esri_json_output(self):
        self.add_fixture_response(
            r'.*/\?f=json.*',
            'us-ca-carson/us-ca-carson-metadata.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnCountOnly=true.*',
            'us-ca-carson/us-ca-carson-count-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*returnIdsOnly=true.*',
            'us-ca-carson/us-ca-carson-ids-only.json',
            method='GET',
        )
        self.add_fixture_response(
            '.*query.*',
            'us-ca-carson/us-ca-carson-0.json',
            method='POST',
        )

        dump = EsriDumper(self.fake_url, output_format='esrijson')
        data = list(dump)
        self.assertIn('attributes', data[0], msg='Data does not have "attributes" key with output format == esrijson')

    def test_find_oid_field_name(self):
        dump = EsriDumper(self.fake_url)
        oid = {'name': 'FID', 'type': 'esriFieldTypeOID'}
        named = {'name': 'ObjectID', 'type': 'esriFieldTypeInteger'}
        other = {'name': 'ADDRESS', 'type': 'esriFieldTypeString'}

        self.assertEqual('OBJECTID', dump._find_oid_field_name({'objectIdField': 'OBJECTID', 'fields': [other]}))
        self.assertEqual('FID', dump._find_oid_field_name({'fields': [other, oid]}))
        self.assertEqual('FID', dump._find_oid_field_name({'fields': [named, oid]}))
        self.assertEqual('ObjectID', dump._find_oid_field_name({'fields': [other, named]}))
        self.assertIsNone(dump._find_oid_field_name({'fields': [other]}))

    def test_page_size_capped_at_max_record_count(self):
        self.responses.add(
            method='GET',
            url=re.compile(r'.*/\?f=json.*'),
            json={'maxRecordCount': 500, 'supportsPagination': True, 'fields': []},
            match_querystring=True,
        )
        self.responses.add(
            method='GET',
            url=re.compile('.*returnCountOnly=true.*'),
            json={'count': 1200},
            match_querystring=True,
        )
        for _ in range(3):
            self.responses.add(method='POST', url=re.compile('.*query.*'), json={'features': []})

        list(EsriDumper(self.fake_url, max_page_size=2000, pause_seconds=0))

        pages = [c.request for c in self.responses.calls if c.request.method == 'POST']
        self.assertEqual(3, len(pages))
        self.assertIn('resultRecordCount=500', pages[0].body)

    def test_service_url_gives_helpful_error(self):
        self.responses.add(
            method='GET',
            url=re.compile(r'.*\?f=json.*'),
            json={'currentVersion': 10.91, 'layers': [{'id': 0, 'name': 'Addresses'}, {'id': 3, 'name': 'Parcels'}]},
            match_querystring=True,
        )
        dump = EsriDumper('http://example.com/arcgis/rest/services/Base/MapServer')

        with self.assertRaises(EsriDownloadError) as e:
            list(dump)

        self.assertIn('is a service, not a layer', str(e.exception))
        self.assertIn('http://example.com/arcgis/rest/services/Base/MapServer/3 (Parcels)', str(e.exception))

    def test_group_layer_url_gives_helpful_error(self):
        self.responses.add(
            method='GET',
            url=re.compile(r'.*\?f=json.*'),
            json={'id': 0, 'name': 'Land', 'type': 'Group Layer', 'fields': None,
                  'subLayers': [{'id': 1, 'name': 'Parcels'}, {'id': 2, 'name': 'Lots'}]},
            match_querystring=True,
        )
        dump = EsriDumper('http://example.com/arcgis/rest/services/Base/MapServer/0')

        with self.assertRaises(EsriDownloadError) as e:
            list(dump)

        self.assertIn('is a group layer', str(e.exception))
        self.assertIn('http://example.com/arcgis/rest/services/Base/MapServer/2 (Lots)', str(e.exception))

    OFFSET_AND_STATS_METADATA = {
        'maxRecordCount': 1000,
        'supportsPagination': True,
        'supportsStatistics': True,
        'objectIdField': 'OBJECTID',
        'fields': [{'name': 'OBJECTID', 'type': 'esriFieldTypeOID'}],
    }

    def _add_layer(self, row_count, oid_min=None, oid_max=None, pages=0, metadata=None):
        self.responses.add(
            method='GET',
            url=re.compile(r'.*/\?f=json.*'),
            json=metadata or self.OFFSET_AND_STATS_METADATA,
            match_querystring=True,
        )
        self.responses.add(
            method='GET',
            url=re.compile('.*returnCountOnly=true.*'),
            json={'count': row_count},
            match_querystring=True,
        )
        if oid_min is not None:
            self.responses.add(
                method='GET',
                url=re.compile('.*outStatistics=.*'),
                json={'features': [{'attributes': {'THE_MIN': oid_min, 'THE_MAX': oid_max}}]},
                match_querystring=True,
            )
            self.responses.add(
                method='GET',
                url=re.compile('.*returnIdsOnly=true.*'),
                json={'objectIdFieldName': 'OBJECTID', 'objectIds': [oid_min, oid_max]},
                match_querystring=True,
            )
        for _ in range(pages):
            self.responses.add(method='POST', url=re.compile('.*query.*'), json={'features': []})

    def _page_bodies(self):
        return [c.request.body for c in self.responses.calls if c.request.method == 'POST']

    def test_dense_oids_page_by_oid_range(self):
        self._add_layer(2500, oid_min=1, oid_max=3000, pages=3)

        list(EsriDumper(self.fake_url, pause_seconds=0))

        bodies = self._page_bodies()
        self.assertEqual(3, len(bodies))
        self.assertTrue(all('resultOffset' not in b for b in bodies))
        self.assertIn('where=OBJECTID+%3E+0+AND+OBJECTID+%3C%3D+1000', bodies[0])
        stats_calls = [c for c in self.responses.calls if 'outStatistics' in c.request.url]
        self.assertEqual(1, len(stats_calls))

    def test_sparse_oids_keep_result_offset(self):
        self._add_layer(2500, oid_min=1, oid_max=3200, pages=3)

        list(EsriDumper(self.fake_url, pause_seconds=0))

        bodies = self._page_bodies()
        self.assertEqual(3, len(bodies))
        self.assertTrue(all('resultOffset' in b for b in bodies))

    def test_oid_range_failure_keeps_result_offset(self):
        self._add_layer(2500, pages=3)
        self.responses.add(
            method='GET',
            url=re.compile('.*outStatistics=.*'),
            json={'error': {'code': 400, 'message': 'Unable to complete operation.'}},
            match_querystring=True,
        )

        list(EsriDumper(self.fake_url, pause_seconds=0))

        self.assertTrue(all('resultOffset' in b for b in self._page_bodies()))

    def test_oid_density_limit_none_keeps_result_offset(self):
        self._add_layer(2500, pages=3)

        list(EsriDumper(self.fake_url, pause_seconds=0, oid_density_limit=None))

        self.assertTrue(all('resultOffset' in b for b in self._page_bodies()))
        self.assertFalse(any('outStatistics' in c.request.url for c in self.responses.calls))

    def test_start_with_keeps_result_offset(self):
        self._add_layer(2500, pages=2)

        list(EsriDumper(self.fake_url, pause_seconds=0, start_with=1000))

        bodies = self._page_bodies()
        self.assertEqual(2, len(bodies))
        self.assertIn('resultOffset=1000', bodies[0])
        self.assertFalse(any('outStatistics' in c.request.url for c in self.responses.calls))

    def test_no_statistics_keeps_result_offset(self):
        metadata = dict(self.OFFSET_AND_STATS_METADATA, supportsStatistics=False)
        self._add_layer(2500, pages=3, metadata=metadata)

        list(EsriDumper(self.fake_url, pause_seconds=0))

        self.assertTrue(all('resultOffset' in b for b in self._page_bodies()))

    def _add_paginated_layer_with_field_check(self, check_response):
        self.responses.add(
            method='GET',
            url=re.compile(r'.*/\?f=json.*'),
            json={'maxRecordCount': 1000, 'supportsPagination': True, 'fields': []},
            match_querystring=True,
        )
        self.responses.add(
            method='GET',
            url=re.compile('.*returnCountOnly=true.*'),
            json={'count': 10},
            match_querystring=True,
        )
        self.responses.add(method='POST', url=re.compile('.*query.*'), json=check_response)
        self.responses.add(method='POST', url=re.compile('.*query.*'), json={'features': []})

    def test_pagination_keeps_requested_fields(self):
        self._add_paginated_layer_with_field_check({'features': [{'attributes': {'OBJECTID': 1}}]})

        list(EsriDumper(self.fake_url, fields=['OBJECTID', 'ADDRESS'], pause_seconds=0))

        page = self.responses.calls[-1].request.body
        self.assertIn('outFields=OBJECTID%2CADDRESS', page)

    def test_pagination_drops_fields_the_server_cant_handle(self):
        self._add_paginated_layer_with_field_check(
            {'error': {'code': 400, 'message': 'Failed to execute query.'}})

        list(EsriDumper(self.fake_url, fields=['OBJECTID', 'ADDRESS'], pause_seconds=0))

        page = self.responses.calls[-1].request.body
        self.assertIn('outFields=%2A', page)
