import math

from esridump.errors import EsriDownloadError

WEB_MERCATOR_WKIDS = {3857, 3785, 900913, 102100, 102113}
EARTH_RADIUS = 6378137.0


def _wkid(spatial_reference):
    if not spatial_reference:
        return None
    wkid = spatial_reference.get('latestWkid') or spatial_reference.get('wkid')
    return int(wkid) if wkid is not None else None


def _web_mercator_to_wgs84(x, y):
    lon = math.degrees(x / EARTH_RADIUS)
    lat = math.degrees(2 * math.atan(math.exp(y / EARTH_RADIUS)) - math.pi / 2)
    return lon, lat


def _pyproj_crs(spatial_reference, wkid):
    from pyproj import CRS
    from pyproj.exceptions import CRSError

    if wkid is not None:
        for authority in ('EPSG', 'ESRI'):
            try:
                return CRS.from_user_input(f'{authority}:{wkid}')
            except CRSError:
                continue
    if spatial_reference and spatial_reference.get('wkt'):
        return CRS.from_wkt(spatial_reference['wkt'])
    raise EsriDownloadError(f'Unknown spatial reference {spatial_reference}')


def make_transformer(from_spatial_reference, to_wkid):
    from_wkid = _wkid(from_spatial_reference)
    to_wkid = int(to_wkid)

    if from_wkid == to_wkid:
        return lambda x, y: (x, y)

    if from_wkid in WEB_MERCATOR_WKIDS and to_wkid == 4326:
        return _web_mercator_to_wgs84

    try:
        from pyproj import Transformer
    except ImportError:
        raise EsriDownloadError(
            f'Converting from spatial reference {from_wkid or from_spatial_reference} to {to_wkid} needs pyproj. '
            'Install it with `pip install esridump[proj]`.'
        ) from None

    transformer = Transformer.from_crs(
        _pyproj_crs(from_spatial_reference, from_wkid),
        _pyproj_crs({'wkid': to_wkid}, to_wkid),
        always_xy=True,
    )
    return transformer.transform


def _transform_positions(positions, transform):
    return [[*transform(p[0], p[1]), *p[2:]] for p in positions]


def reproject_geometry(geometry, transform):
    if not geometry:
        return geometry

    geometry = dict(geometry)
    if 'x' in geometry and 'y' in geometry and geometry['x'] is not None and geometry['y'] is not None:
        geometry['x'], geometry['y'] = transform(geometry['x'], geometry['y'])
    if 'points' in geometry:
        geometry['points'] = _transform_positions(geometry['points'], transform)
    if 'paths' in geometry:
        geometry['paths'] = [_transform_positions(path, transform) for path in geometry['paths']]
    if 'rings' in geometry:
        geometry['rings'] = [_transform_positions(ring, transform) for ring in geometry['rings']]
    geometry.pop('spatialReference', None)
    return geometry
