import re

SERVICE_URL = re.compile(r'/(MapServer|FeatureServer)/?$', re.IGNORECASE)


def is_service_url(url):
    return bool(SERVICE_URL.search(url.split('?', 1)[0]))


def service_layers(metadata, service_url, include_tables=False):
    base_url = service_url.split('?', 1)[0].rstrip('/')
    entries = list(metadata.get('layers') or [])
    if include_tables:
        entries += metadata.get('tables') or []

    return [
        {'id': entry['id'], 'name': entry.get('name') or str(entry['id']), 'url': f'{base_url}/{entry["id"]}'}
        for entry in entries
        if not entry.get('subLayerIds')
    ]


def layer_filename(layer, extension):
    slug = re.sub(r'[^a-z0-9]+', '-', layer['name'].lower()).strip('-')
    return f'{layer["id"]}_{slug}{extension}' if slug else f'{layer["id"]}{extension}'
