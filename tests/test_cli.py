import logging
from unittest import mock
import os
import re
import responses
import unittest

import esridump.cli
from esridump.errors import EsriDownloadError
from esridump.cli import _parse_args as real_parse_args

class TestEsriDumpCommandlineHelpers(unittest.TestCase):
    def test_collect_headers(self):
        self.assertDictEqual(
            esridump.cli._collect_headers(['Content-Type: application/json']),
            {
                "Content-Type": "application/json"
            }
        )

    def test_collect_params(self):
        self.assertDictEqual(
            esridump.cli._collect_params(['outFields=PIN14']),
            {
                "outFields": "PIN14"
            }
        )


class TestEsriDumpCommandlineMain(unittest.TestCase):
    def setUp(self):
        self.responses = responses.RequestsMock()
        self.responses.start()

        self.add_fixture_response(
            '.*f=json.*',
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

        self.patcher = mock.patch('esridump.cli._parse_args')
        self.mock_parseargs = self.patcher.start()
        self.mock_outfile = mock.MagicMock()
        self.parse_return = mock.MagicMock()
        self.parse_return.url = 'http://example.com'
        self.parse_return.outfile = self.mock_outfile
        self.parse_return.max_page_size = 1000
        self.parse_return.loglevel = logging.ERROR
        self.parse_return.jsonlines = False
        self.parse_return.fields = None
        self.parse_return.request_geometry = True
        self.parse_return.headers = []
        self.parse_return.params = []
        self.parse_return.proxy = None
        self.parse_return.pause_seconds = 10
        self.parse_return.requests_to_pause = 5
        self.parse_return.output_format = 'geojson'
        self.parse_return.oid_density_limit = 1.25
        self.mock_parseargs.return_value = self.parse_return

        self.fake_url = 'http://example.com'

    def tearDown(self):
        self.patcher.stop()
        self.responses.stop(allow_assert=False)
        self.responses.reset()

    def add_fixture_response(self, url_re, file, method='POST', **kwargs):
        with open(os.path.join('tests/fixtures', file), 'r') as f:
            self.responses.add(
                method=method,
                url=re.compile(url_re),
                body=f.read(),
                match_querystring=True,
                **kwargs
            )

    def test_cli_simple(self):
        esridump.cli.main()

        # Make sure it has the FeatureCollection "header" and footer
        self.mock_outfile.write.assert_any_call('{"type":"FeatureCollection","features":[\n')
        self.mock_outfile.write.assert_any_call(']}')
        self.assertEqual(self.mock_outfile.write.call_count, 14)

    def test_cli_jsonlines(self):
        self.parse_return.jsonlines = True

        esridump.cli.main()

        # jsonlines won't have FeatureCollection wrapper
        self.assertEqual(self.mock_outfile.write.call_count, 12)

    def test_cli_override_where(self):
        self.parse_return.params = ['where=foo=bar']

        esridump.cli.main()

        self.assertIn('where=foo%3Dbar', self.responses.calls[2].request.url)
        self.assertIn('where=%28OBJECTID+%3E%3D+70193+AND+OBJECTID+%3C%3D+70307%29+AND+%28foo%3Dbar%29', self.responses.calls[3].request.body)
        self.assertEqual(self.mock_outfile.write.call_count, 14)

    def test_cli_closes_feature_collection_on_error(self):
        def failing_dump():
            yield {'type': 'Feature', 'properties': {'OBJECTID': 1}, 'geometry': None}
            raise EsriDownloadError('Timeout when connecting to URL')

        with mock.patch('esridump.cli.EsriDumper', return_value=failing_dump()):
            with self.assertRaises(EsriDownloadError):
                esridump.cli.main()

        written = ''.join(c.args[0] for c in self.mock_outfile.write.call_args_list)
        self.assertEqual(
            '{"type":"FeatureCollection","features":[\n'
            '{"type": "Feature", "properties": {"OBJECTID": 1}, "geometry": null}\n]}',
            written)

    def test_cli_pause_options(self):
        parsed = real_parse_args(['http://example.com', '-', '--pause-seconds', '0.5', '--requests-to-pause', '20'])
        self.assertEqual(0.5, parsed.pause_seconds)
        self.assertEqual(20, parsed.requests_to_pause)

        defaults = real_parse_args(['http://example.com', '-'])
        self.assertEqual(10, defaults.pause_seconds)
        self.assertEqual(5, defaults.requests_to_pause)

    def test_cli_passes_pause_options_to_dumper(self):
        self.parse_return.pause_seconds = 0.5
        self.parse_return.requests_to_pause = 20

        with mock.patch('esridump.cli.EsriDumper', return_value=iter([])) as dumper:
            esridump.cli.main()

        self.assertEqual(0.5, dumper.call_args.kwargs['pause_seconds'])
        self.assertEqual(20, dumper.call_args.kwargs['requests_to_pause'])
