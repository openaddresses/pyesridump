import re
from urllib.parse import urlparse

SERVICE_URL = re.compile(r'/(MapServer|FeatureServer)/?$', re.IGNORECASE)
SERVICE_NAME = re.compile(r'/([^/]+)/(MapServer|FeatureServer)(?:/\d+)?/?$', re.IGNORECASE)


def _base_url(url):
    return url.split('?', 1)[0].rstrip('/')


def _slug(text):
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')


def is_service_url(url):
    return bool(SERVICE_URL.search(_base_url(url)))


def service_layers(metadata, service_url, include_tables=False):
    base_url = _base_url(service_url)
    entries = list(metadata.get('layers') or [])
    if include_tables:
        entries += metadata.get('tables') or []

    return [
        {'id': entry['id'], 'name': entry.get('name') or str(entry['id']), 'url': f'{base_url}/{entry["id"]}'}
        for entry in entries
        if not entry.get('subLayerIds')
    ]


def layer_from_url(metadata, layer_url):
    layer_id = metadata.get('id', _base_url(layer_url).rsplit('/', 1)[-1])
    return {'id': layer_id, 'name': metadata.get('name') or str(layer_id), 'url': layer_url}


def service_prefix(url):
    match = SERVICE_NAME.search(_base_url(url))
    if match:
        return _slug(f'{match.group(1)}-{match.group(2)}')
    return _slug(urlparse(url).netloc)


def layer_filename(layer, extension, prefix=None):
    parts = [prefix, str(layer['id']), _slug(layer['name'])]
    return '_'.join(part for part in parts if part) + extension
