import argparse
import email.parser
import json
import logging
import os
import sys
import urllib.parse

import requests

from esridump import EsriDumper
from esridump.errors import EsriDownloadError
from esridump.service import is_service_url, layer_filename, layer_from_url, service_layers, service_prefix


def _collect_headers(strings):
    headers = {}
    parser = email.parser.Parser()

    for string in strings:
        headers.update(dict(parser.parsestr(string)))

    return headers


def _collect_params(strings):
    params = {}

    for string in strings:
        params.update(dict(urllib.parse.parse_qsl(string)))

    return params


def _parse_args(args):
    parser = argparse.ArgumentParser(description="Convert Esri layers to GeoJSON")
    parser.add_argument(
        "urls",
        metavar="url",
        nargs='+',
        help="Esri layer URL, or a MapServer or FeatureServer URL to dump every layer. Give more than one to dump them all",
    )
    parser.add_argument(
        "outfile",
        help="Output file name (use - for stdout), or for several URLs or a MapServer or FeatureServer URL, "
        "a directory to write one file per layer to",
    )
    parser.add_argument("--proxy", help="Proxy string to send requests through ie: https://example.com/proxy.ashx?<SERVER>")
    parser.add_argument(
        "--jsonlines",
        action='store_true',
        default=False,
        help="Output newline-delimited GeoJSON Features instead of a FeatureCollection",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action='store_const',
        dest='loglevel',
        const=logging.DEBUG,
        default=logging.INFO,
        help="Turn on verbose logging",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action='store_const',
        dest='loglevel',
        const=logging.WARNING,
        default=logging.INFO,
        help="Turn off most logging",
    )
    parser.add_argument("-f", "--fields", help="Specify a comma-separated list of fields to request from the server")
    parser.add_argument(
        "--no-geometry",
        dest='request_geometry',
        action='store_false',
        default=True,
        help="Don't request geometry for the feature so the server returns attributes only",
    )
    parser.add_argument(
        "-H",
        "--header",
        action='append',
        dest='headers',
        default=[],
        help="Add an HTTP header to send when requesting from Esri server",
    )
    parser.add_argument(
        "-p",
        "--param",
        action='append',
        dest='params',
        default=[],
        help="Add a URL parameter to send when requesting from Esri server",
    )
    parser.add_argument("-t", "--timeout", type=int, default=30, help="HTTP timeout in seconds, default 30")
    parser.add_argument(
        "--pause-seconds",
        type=float,
        default=10,
        help="Seconds to pause every --requests-to-pause requests to go easy on the server, default 10",
    )
    parser.add_argument(
        "--requests-to-pause", type=int, default=5, help="Number of requests to make between pauses, default 5"
    )
    parser.add_argument(
        "-m", "--max-page-size", type=int, default=1000, help="Maximum number of features to pull per batch, default 1000"
    )
    parser.add_argument(
        "--paginate-oid",
        dest='paginate_oid',
        action='store_true',
        default=False,
        help="Turn on paginate by OID regardless of normal pagination support",
    )
    parser.add_argument(
        "--oid-density-limit",
        dest='oid_density_limit',
        type=float,
        default=1.25,
        help="On layers that support resultOffset pagination, page by OID range instead when "
        "the OID span is at most this many times the row count. 0 turns this off. Default 1.25",
    )
    parser.add_argument(
        "--output-format",
        dest='output_format',
        action='store',
        default='geojson',
        help="The JSON output format of the feature data",
    )
    parser.add_argument(
        "--include-tables",
        dest='include_tables',
        action='store_true',
        default=False,
        help="When dumping a whole service, also dump its tables, which have no geometry",
    )

    return parser.parse_args(args)


def main():
    args = _parse_args(sys.argv[1:])
    headers = _collect_headers(args.headers)
    params = _collect_params(args.params)

    logger = logging.getLogger('cli')
    logger.setLevel(args.loglevel)
    handler = logging.StreamHandler()
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    handler.setFormatter(formatter)
    logger.addHandler(handler)

    requested_fields = args.fields.split(',') if args.fields else None

    dumper_args = {
        "extra_query_args": params,
        "extra_headers": headers,
        "fields": requested_fields,
        "request_geometry": args.request_geometry,
        "proxy": args.proxy,
        "timeout": args.timeout,
        "pause_seconds": args.pause_seconds,
        "requests_to_pause": args.requests_to_pause,
        "max_page_size": args.max_page_size,
        "parent_logger": logger,
        "paginate_oid": args.paginate_oid,
        "oid_density_limit": args.oid_density_limit,
        "output_format": args.output_format,
    }

    if len(args.urls) > 1 or is_service_url(args.urls[0]):
        _dump_layers(args, dumper_args, logger)
        return

    dumper = EsriDumper(args.urls[0], **dumper_args)
    if args.outfile == '-':
        _write_features(dumper, sys.stdout, args.jsonlines)
    else:
        with open(args.outfile, 'w', encoding='utf-8') as outfile:
            _write_features(dumper, outfile, args.jsonlines)


def _write_features(features, outfile, jsonlines):
    if jsonlines:
        for feature in features:
            outfile.write(json.dumps(feature))
            outfile.write('\n')
    else:
        outfile.write('{"type":"FeatureCollection","features":[\n')
        try:
            for i, feature in enumerate(features):
                if i:
                    outfile.write(',\n')
                outfile.write(json.dumps(feature))
        finally:
            outfile.write('\n')
            outfile.write(']}')


def _find_layers(args, dumper_args, logger):
    layers = []
    unreadable = []
    for url in args.urls:
        try:
            metadata = EsriDumper(url, **dumper_args).get_metadata()
        except (EsriDownloadError, requests.RequestException) as e:
            logger.error("Could not read %s: %s", url, e)
            unreadable.append(url)
            continue

        if is_service_url(url):
            found = service_layers(metadata, url, include_tables=args.include_tables)
        else:
            found = [layer_from_url(metadata, url)]

        prefix = service_prefix(url) if len(args.urls) > 1 else None
        for layer in found:
            if layer['url'] not in {existing['url'] for existing in layers}:
                layers.append({**layer, 'prefix': prefix})

    return layers, unreadable


def _dump_layers(args, dumper_args, logger):
    single_file = os.path.splitext(args.outfile)[1].lower() in ('.geojson', '.geojsonl', '.json', '.jsonl')
    if args.outfile == '-' or single_file or os.path.isfile(args.outfile):
        if len(args.urls) > 1:
            sys.exit(f"Several URLs need a directory to write one file per layer to, not {args.outfile}")
        sys.exit(f"{args.urls[0]} is a service, so give a directory to write one file per layer to, not {args.outfile}")

    layers, unreadable = _find_layers(args, dumper_args, logger)
    failed = list(unreadable)
    os.makedirs(args.outfile, exist_ok=True)
    extension = '.geojsonl' if args.jsonlines else '.geojson'

    for layer in layers:
        path = os.path.join(args.outfile, layer_filename(layer, extension, layer['prefix']))
        logger.info("Dumping layer %s (%s) to %s", layer['id'], layer['name'], path)
        try:
            with open(path, 'w', encoding='utf-8') as outfile:
                _write_features(EsriDumper(layer['url'], **dumper_args), outfile, args.jsonlines)
        except (EsriDownloadError, requests.RequestException) as e:
            logger.error("Could not dump layer %s (%s): %s", layer['id'], layer['name'], e)
            failed.append(f"{layer['id']} ({layer['name']})")

    if failed:
        total = len(layers) + len(unreadable)
        sys.exit(f"Could not dump {len(failed)} of {total} layers: {', '.join(failed)}")


if __name__ == '__main__':
    main()
