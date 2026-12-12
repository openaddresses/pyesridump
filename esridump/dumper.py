import json
import logging
import time
from urllib.parse import urlencode

import requests

from esridump.errors import EsriDownloadError
from esridump.esri2geojson import esri2geojson
from esridump.reproject import make_transformer, reproject_geometry


class EsriDumper:
    def __init__(
        self,
        url,
        parent_logger=None,
        extra_query_args=None,
        extra_headers=None,
        timeout=None,
        fields=None,
        request_geometry=True,
        outSR=None,
        proxy=None,
        start_with=None,
        geometry_precision=None,
        paginate_oid=False,
        max_page_size=None,
        pause_seconds=10,
        requests_to_pause=5,
        num_of_retry=5,
        output_format='geojson',
        oid_density_limit=1.25,
    ):
        self._layer_url = url
        self._query_params = extra_query_args or {}
        self._headers = extra_headers or {}
        self._http_timeout = timeout or 30
        self._fields = fields or None
        self._outSR = outSR or '4326'
        self._request_geometry = request_geometry
        self._proxy = proxy or None
        self._startWith = start_with or 0
        self._precision = geometry_precision or 7
        self._paginate_oid = paginate_oid
        self._max_page_size = max_page_size or 1000
        self._oid_density_limit = oid_density_limit

        self._pause_seconds = pause_seconds
        self._requests_to_pause = requests_to_pause
        self._num_of_retry = num_of_retry

        if output_format not in ('geojson', 'esrijson'):
            raise ValueError(f'Invalid output format. Expecting "geojson" or "esrijson", got {output_format}')

        self._output_format = output_format

        if parent_logger:
            self._logger = parent_logger.getChild('esridump')
        else:
            self._logger = logging.getLogger('esridump')

    def _request(self, method, url, **kwargs):
        try:
            if self._proxy:
                url = self._proxy + url

                params = kwargs.pop('params', None)
                if params:
                    url += '?' + urlencode(params)

            self._logger.debug("%s %s, args %s", method, url, kwargs.get('params') or kwargs.get('data'))
            return requests.request(method, url, timeout=self._http_timeout, **kwargs)
        except requests.exceptions.SSLError:
            self._logger.warning("Retrying %s without SSL verification", url)
            return requests.request(method, url, timeout=self._http_timeout, verify=False, **kwargs)

    def _build_url(self, url=None):
        return self._layer_url + url if url else self._layer_url

    def _build_query_args(self, query_args=None):
        if query_args:
            complete_args = query_args
        else:
            complete_args = {}

        override_args = dict(**self._query_params)

        override_where = override_args.get('where')
        requested_where = query_args.get('where')
        if override_where and requested_where and requested_where != '1=1':
            # AND the where args together if the user is trying to override
            # the where param and we're trying to get 'all the rows'
            override_args['where'] = f'({requested_where}) AND ({override_where})'

        complete_args.update(override_args)

        return complete_args

    def _build_headers(self, headers=None):
        complete_headers = dict(**self._headers)
        if headers:
            complete_headers.update(headers)
        return complete_headers

    def _handle_esri_errors(self, response, error_message):
        if response.status_code != 200:
            raise EsriDownloadError(f'{response.request.url}: {error_message} HTTP {response.status_code} {response.text}')

        try:
            data = response.json()
        except:
            self._logger.error(f"Could not parse response from {response.request.url} as JSON:\n\n{response.text}")
            raise

        error = data.get('error')
        if error:
            raise EsriDownloadError(
                "{}: {} {}".format(
                    error_message,
                    error['message'],
                    ', '.join(error['details']),
                )
            )

        return data

    def can_handle_pagination(self, query_fields):
        check_args = self._build_query_args(
            {
                'resultOffset': 0,
                'resultRecordCount': 1,
                'where': '1=1',
                'returnGeometry': 'false',
                'outFields': ','.join(query_fields),
                'f': 'json',
            }
        )
        headers = self._build_headers()
        query_url = self._build_url('/query')
        response = self._request('POST', query_url, headers=headers, data=check_args)

        try:
            data = response.json()
        except ValueError:
            self._logger.error(
                "Could not parse response from pagination check %s as JSON:\n\n%s",
                response.request.url,
                response.text,
            )
            return False

        return not data.get('error')

    def get_metadata(self, url=None):
        query_args = self._build_query_args(
            {
                'f': 'json',
            }
        )
        headers = self._build_headers()
        url = url or self._build_url()
        response = self._request('GET', url, params=query_args, headers=headers)
        metadata_json = self._handle_esri_errors(response, "Could not retrieve layer metadata")
        return metadata_json

    def _check_is_layer(self, metadata):
        def describe(layers, base_url):
            return ', '.join(
                '{}/{} ({})'.format(base_url, layer.get('id'), layer.get('name')) for layer in (layers or [])[:10]
            )

        url = self._layer_url.rstrip('/')
        if 'layers' in metadata and 'fields' not in metadata:
            raise EsriDownloadError(
                "{} is a service, not a layer. Add a layer number to the URL. Layers: {}".format(
                    url, describe(metadata.get('layers'), url)
                )
            )

        if metadata.get('type') == 'Group Layer':
            parent_url = url.rsplit('/', 1)[0]
            raise EsriDownloadError(
                "{} is a group layer, which has no features of its own. Use one of its sublayers: {}".format(
                    url, describe(metadata.get('subLayers'), parent_url)
                )
            )

    def get_feature_count(self):
        query_args = self._build_query_args(
            {
                'where': '1=1',
                'returnCountOnly': 'true',
                'f': 'json',
            }
        )
        headers = self._build_headers()
        url = self._build_url('/query')
        response = self._request('GET', url, params=query_args, headers=headers)
        count_json = self._handle_esri_errors(response, "Could not retrieve row count")
        count = count_json.get('count')
        if count is None:
            raise EsriDownloadError("Server doesn't support returnCountOnly")
        return count_json['count']

    def _find_oid_field_name(self, metadata):
        oid_field_name = metadata.get('objectIdField')
        if not oid_field_name:
            fields = metadata.get('fields') or []
            for f in fields:
                if f.get('type') == 'esriFieldTypeOID':
                    oid_field_name = f['name']
                    break
            else:
                for f in fields:
                    if f['name'].lower() == 'objectid':
                        oid_field_name = f['name']
                        break

        return oid_field_name

    def _get_layer_min_max(self, oid_field_name):
        """Find the min and max values for the OID field."""
        query_args = self._build_query_args(
            {
                'f': 'json',
                'outFields': '',
                'outStatistics': json.dumps(
                    [
                        {'statisticType': 'min', 'onStatisticField': oid_field_name, 'outStatisticFieldName': 'THE_MIN'},
                        {'statisticType': 'max', 'onStatisticField': oid_field_name, 'outStatisticFieldName': 'THE_MAX'},
                    ],
                    separators=(',', ':'),
                ),
            }
        )
        headers = self._build_headers()
        url = self._build_url('/query')
        response = self._request('GET', url, params=query_args, headers=headers)
        metadata = self._handle_esri_errors(response, "Could not retrieve min/max oid values")

        # Some servers (specifically version 10.11, it seems) will respond with SQL statements
        # for the attribute names rather than the requested field names, so pick the min and max
        # deliberately rather than relying on the names.
        min_max_values = metadata['features'][0]['attributes'].values()
        min_value = min(min_max_values)
        max_value = max(min_max_values)
        query_args = self._build_query_args(
            {
                'f': 'json',
                'outFields': '*',
                'outStatistics': json.dumps(
                    [
                        {'statisticType': 'min', 'onStatisticField': oid_field_name, 'outStatisticFieldName': 'THE_MIN'},
                        {'statisticType': 'max', 'onStatisticField': oid_field_name, 'outStatisticFieldName': 'THE_MAX'},
                    ],
                    separators=(',', ':'),
                ),
            }
        )
        query_args = self._build_query_args(
            {
                'where': f'{oid_field_name} = {min_value} OR {oid_field_name} = {max_value}',
                'returnIdsOnly': 'true',
                'f': 'json',
            }
        )
        headers = self._build_headers()
        url = self._build_url('/query')
        response = self._request('GET', url, params=query_args, headers=headers)
        oid_data = self._handle_esri_errors(response, "Could not check min/max values")
        if (
            not oid_data
            or not oid_data.get('objectIds')
            or min_value not in oid_data['objectIds']
            or max_value not in oid_data['objectIds']
        ):
            raise EsriDownloadError('Server returned invalid min/max')

        return (int(min_value), int(max_value))

    def _dense_oid_range(self, metadata, oid_field_name, row_count):
        if not self._oid_density_limit or self._startWith:
            return None

        if not oid_field_name or not metadata.get('supportsStatistics'):
            return None

        try:
            (oid_min, oid_max) = self._get_layer_min_max(oid_field_name)
        except Exception as e:
            self._logger.info("Could not get the OID range (%s), keeping resultOffset paging", e)
            return None

        oid_span = oid_max - oid_min + 1
        if oid_span > self._oid_density_limit * row_count:
            self._logger.info(
                "OIDs too sparse to page by OID range (span %s for %s rows), keeping resultOffset paging", oid_span, row_count
            )
            return None

        return (oid_min, oid_max)

    def _get_layer_oids(self):
        query_args = self._build_query_args(
            {
                'where': '1=1',  # So we get everything
                'returnIdsOnly': 'true',
                'f': 'json',
            }
        )
        url = self._build_url('/query')
        headers = self._build_headers()
        response = self._request('GET', url, params=query_args, headers=headers)
        oid_data = self._handle_esri_errors(response, "Could not retrieve object IDs")
        oids = oid_data.get('objectIds')
        if not oids:
            raise EsriDownloadError("Server doesn't support returnIdsOnly")
        return oids

    def _fetch_bounded_features(self, envelope, outSR):
        query_args = self._build_query_args(
            {
                'geometry': json.dumps(envelope),
                'geometryType': 'esriGeometryEnvelope',
                'spatialRel': 'esriSpatialRelIntersects',
                'returnCountOnly': 'false',
                'returnIdsOnly': 'false',
                'returnGeometry': self._request_geometry,
                'outSR': outSR,
                'outFields': '*',
                'f': 'json',
            }
        )
        headers = self._build_headers()
        url = self._build_url('/query')
        response = self._request('GET', url, params=query_args, headers=headers)
        features = self._handle_esri_errors(response, "Could not retrieve a section of features")
        return features['features']

    def _split_envelope(self, envelope):
        half_width = (envelope['xmax'] - envelope['xmin']) / 2.0
        half_height = (envelope['ymax'] - envelope['ymin']) / 2.0
        return [
            {
                'xmin': envelope['xmin'],
                'ymin': envelope['ymin'],
                'xmax': envelope['xmin'] + half_width,
                'ymax': envelope['ymin'] + half_height,
            },
            {
                'xmax': envelope['xmin'] + half_width,
                'ymin': envelope['ymin'],
                'xmin': envelope['xmax'],
                'ymax': envelope['ymin'] + half_height,
            },
            {
                'xmin': envelope['xmin'],
                'ymax': envelope['ymin'] + half_height,
                'xmax': envelope['xmin'] + half_width,
                'ymin': envelope['ymax'],
            },
            {
                'xmax': envelope['xmin'] + half_width,
                'ymax': envelope['ymin'] + half_height,
                'xmin': envelope['xmax'],
                'ymin': envelope['ymax'],
            },
        ]

    def _scrape_an_envelope(self, envelope, outSR, max_records):
        features = self._fetch_bounded_features(envelope, outSR)

        if len(features) >= max_records:
            self._logger.info("Retrieved exactly the maximum record count. Splitting this box and retrieving the children.")

            envelopes = self._split_envelope(envelope)

            for child_envelope in envelopes:
                for feature in self._scrape_an_envelope(child_envelope, outSR, max_records):
                    yield feature
        else:
            for feature in features:
                yield feature

    def _convert_single_feature(self, feature):
        geometry = feature.get('geometry')
        if not self._request_geometry:
            geometry = None
        elif geometry:
            spatial_reference = geometry.get('spatialReference')
            if not spatial_reference:
                layer_url = self._layer_url.rstrip('/').rsplit('/', 1)[0]
                layer = self.get_metadata(layer_url)
                spatial_reference = (layer.get('extent') or {}).get('spatialReference') or layer.get('sourceSpatialReference')
            if not spatial_reference:
                raise EsriDownloadError("Could not find the feature's spatial reference")
            geometry = reproject_geometry(geometry, make_transformer(spatial_reference, self._outSR))

        attributes = feature.get('attributes')
        if self._fields and attributes:
            attributes = {k: v for k, v in attributes.items() if k in self._fields}

        feature = {'attributes': attributes, 'geometry': geometry}
        return esri2geojson(feature) if self._output_format == 'geojson' else feature

    def __iter__(self):
        query_fields = self._fields
        metadata = self.get_metadata()
        if 'feature' in metadata:
            yield self._convert_single_feature(metadata['feature'])
            return
        self._check_is_layer(metadata)
        page_size = min(self._max_page_size, metadata.get('maxRecordCount', 500))

        row_count = None

        try:
            row_count = self.get_feature_count()
        except EsriDownloadError:
            self._logger.info("Source does not support feature count")

        # If there are no records matching the query, short circuit and return an empty generator.
        if row_count == 0:
            return
            yield

        page_args = []

        oid_field_name = self._find_oid_field_name(metadata)
        supports_pagination = row_count is not None and bool(
            metadata.get('supportsPagination') or (metadata.get('advancedQueryCapabilities') or {}).get('supportsPagination')
        )
        use_offset = supports_pagination and not self._paginate_oid

        oid_range = None
        if use_offset:
            oid_range = self._dense_oid_range(metadata, oid_field_name, row_count)
            if oid_range:
                self._logger.info("OIDs are dense, so paging by OID range instead of resultOffset")
                use_offset = False

        if use_offset:
            # If the layer supports pagination, we can use resultOffset/resultRecordCount to paginate

            # There's a bug where some servers won't handle these queries in combination with a list of
            # fields specified. We'll make a single, 1 row query here to check if the server supports this
            # and switch to querying for all fields if specifying the fields fails.
            if query_fields and not self.can_handle_pagination(query_fields):
                self._logger.info("Source does not support pagination with fields specified, so querying for all fields.")
                query_fields = None

            for offset in range(self._startWith, row_count, page_size):
                query_args = self._build_query_args(
                    {
                        'resultOffset': offset,
                        'resultRecordCount': page_size,
                        'where': '1=1',
                        'geometryPrecision': self._precision,
                        'returnGeometry': self._request_geometry,
                        'outSR': self._outSR,
                        'outFields': ','.join(query_fields or ['*']),
                        'f': 'json',
                    }
                )
                page_args.append(query_args)
            self._logger.info("Built %s requests of size %s using resultOffset method", len(page_args), page_size)
        else:
            # If not, we can still use the `where` argument to paginate

            use_oids = True

            if not oid_field_name:
                raise EsriDownloadError("Could not find object ID field name for deduplication")

            if oid_range or metadata.get('supportsStatistics'):
                # If the layer supports statistics, we can request maximum and minimum object ID
                # to help build the pages
                try:
                    (oid_min, oid_max) = oid_range or self._get_layer_min_max(oid_field_name)

                    for page_min in range(oid_min - 1, oid_max, page_size):
                        page_max = min(page_min + page_size, oid_max)
                        query_args = self._build_query_args(
                            {
                                'where': f'{oid_field_name} > {page_min} AND {oid_field_name} <= {page_max}',
                                'geometryPrecision': self._precision,
                                'returnGeometry': self._request_geometry,
                                'outSR': self._outSR,
                                'outFields': ','.join(query_fields or ['*']),
                                'f': 'json',
                            }
                        )
                        page_args.append(query_args)
                    self._logger.info(f"Built {len(page_args)} requests using OID where clause method")

                    # If we reach this point we don't need to fall through to enumerating all object IDs
                    # because the statistics method worked
                    use_oids = False
                except EsriDownloadError:
                    self._logger.exception("Finding max/min from statistics failed. Trying OID enumeration.")

            if use_oids:
                # If the layer does not support statistics, we can request
                # all the individual IDs and page through them one chunk at
                # a time.

                try:
                    oids = sorted(map(int, self._get_layer_oids()))

                    for i in range(0, len(oids), page_size):
                        oid_chunk = oids[i : i + page_size]
                        page_min = oid_chunk[0]
                        page_max = oid_chunk[-1]
                        query_args = self._build_query_args(
                            {
                                'where': f'{oid_field_name} >= {page_min} AND {oid_field_name} <= {page_max}',
                                'geometryPrecision': self._precision,
                                'returnGeometry': self._request_geometry,
                                'outSR': self._outSR,
                                'outFields': ','.join(query_fields or ['*']),
                                'f': 'json',
                            }
                        )
                        page_args.append(query_args)
                    self._logger.info("Built %s requests using OID enumeration method", len(page_args))
                except EsriDownloadError:
                    self._logger.info("Falling back to geo queries")
                    # Use geospatial queries when none of the ID-based methods will work
                    bounds = metadata['extent']
                    saved = set()

                    for feature in self._scrape_an_envelope(bounds, self._outSR, page_size):
                        attrs = feature['attributes']
                        oid = attrs.get(oid_field_name)
                        if oid in saved:
                            continue

                        yield esri2geojson(feature)

                        saved.add(oid)

                    return

        query_url = self._build_url('/query')
        headers = self._build_headers()
        for query_index, query_args in enumerate(page_args, start=1):
            download_exception = None
            data = None

            #  try to do a request "num_of_retry" to increase the probability of fetching data successfully
            for retry in range(self._num_of_retry):
                try:
                    # pause every number of "requests_to_pause", that increase the probability for server response
                    if query_index % self._requests_to_pause == 0:
                        time.sleep(self._pause_seconds)
                        self._logger.info("pause for %s seconds", self._pause_seconds)
                    response = self._request('POST', query_url, headers=headers, data=query_args)
                    data = self._handle_esri_errors(response, "Could not retrieve this chunk of objects")
                    # reset the exception state.
                    download_exception = None
                    # get out of retry loop, as the request succeeded
                    break
                except TimeoutError as e:
                    raise EsriDownloadError("Timeout when connecting to URL", e)
                except ValueError as e:
                    raise EsriDownloadError("Could not parse JSON", e)
                except Exception as e:
                    download_exception = EsriDownloadError("Could not connect to URL", e)
                    # increase the pause time every retry, to increase the probability of fetching data successfully
                    time.sleep(self._pause_seconds * (retry + 1))
                    self._logger.info(f"retry pause {retry}")

            if download_exception:
                raise download_exception

            error = data.get('error')
            if error:
                raise EsriDownloadError(
                    "Problem querying ESRI dataset with args {}. Server said: {}".format(query_args, error['message'])
                )

            features = data.get('features')

            for feature in features:
                if self._output_format == 'geojson':
                    yield esri2geojson(feature)
                else:
                    yield feature
