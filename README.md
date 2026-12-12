# esri-dump

Scrapes an Esri REST endpoint and writes a GeoJSON file.

## Installation

If you just want to use the command line tool `esri2geojson`, the recommended way to install this package is to create a [virtual environment](http://docs.python-guide.org/en/latest/dev/virtualenvs/) and install it there. This method does not require that you `git clone` this repository and can get you up and running quickly:

```
virtualenv esridump
source esridump/bin/activate
pip install esridump
```

Or, with [uv](https://docs.astral.sh/uv/):

```
uv tool install esridump
```

## Usage

### Command line

This module will install a command line utility called `esri2geojson` that accepts an Esri REST layer endpoint URL and a filename to write the output GeoJSON to:

```bash
esri2geojson https://maps.six.nsw.gov.au/arcgis/rest/services/sixmaps/MaritimePublic/MapServer/13 martime_maps.geojson
```

You can write to `stdout` by using the special output filename of `-` (a single dash character).

To download a single feature, add its object ID to the layer URL. This also works on layers whose queries return features without geometry:

```bash
esri2geojson https://example.com/arcgis/rest/services/Utilities/MapServer/1/117 feature.geojson
```

A single feature comes back in the layer's own spatial reference, so esridump converts it to the output spatial reference. Converting from Web Mercator is built in. For any other spatial reference, install the optional [pyproj](https://pyproj4.github.io/pyproj/) dependency with `pip install "esridump[proj]"`.

You can also pass in the `--jsonlines` option to write newline-separated (`\n`) lines of GeoJSON features, which you can then pipe into other applications.

To download every layer in a service, give the `MapServer` or `FeatureServer` URL and a directory. esridump writes one file per layer, named by the layer's ID and name, such as `1_electric-lines.geojson`. Group layers are skipped because their sublayers are written individually. Add `--include-tables` to also write the service's tables, which have no geometry. If a layer fails, esridump logs the error, continues with the rest, and lists the failed layers at the end.

```bash
esri2geojson https://example.com/arcgis/rest/services/Utilities/MapServer utilities/
```

To download several layers, give each URL, then a directory. You can mix layer and service URLs. When there's more than one URL, each file name starts with its service's name, such as `utilities-mapserver_1_electric-lines.geojson`, so layers from different services don't overwrite each other.

```bash
esri2geojson \
  https://example.com/arcgis/rest/services/Utilities/MapServer/1 \
  https://example.com/arcgis/rest/services/Roads/FeatureServer/0 \
  layers/
```

The URL usually points to a single layer, ending in the layer's number (like `.../MapServer/13`). Quote the URL if it contains characters your shell treats specially, such as `(`, `)` or `&`.

Run `esri2geojson --help` to see every option. Two of them are useful for most servers:

#### Query parameters (`-p` / `--param`)

`-p` adds a parameter to every query esridump sends to the server. Give it as `name=value` and repeat it for more than one parameter.

Pass a `where` clause to download only some features. esridump combines it with its own paging clauses using `AND`:

```bash
esri2geojson -p "where=CITY = 'SPRINGFIELD'" https://example.com/arcgis/rest/services/Addresses/MapServer/0 springfield.geojson
```

Pass a token for a layer that requires one, after you get the token from the server's login page or token endpoint:

```bash
esri2geojson -p token=YOUR_TOKEN https://example.com/arcgis/rest/services/Parcels/FeatureServer/0 parcels.geojson
```

Pass a geometry to download only the features in an area. This uses a bounding box in longitude and latitude:

```bash
esri2geojson \
  -p geometry=-88.0,41.6,-87.5,42.1 \
  -p geometryType=esriGeometryEnvelope \
  -p inSR=4326 \
  -p spatialRel=esriSpatialRelIntersects \
  https://example.com/arcgis/rest/services/Roads/MapServer/2 roads.geojson
```

See Esri's [query documentation](https://developers.arcgis.com/rest/services-reference/enterprise/query-feature-service-layer/) for the other parameters.

#### HTTP headers (`-H` / `--header`)

`-H` adds an HTTP header to every request, given as `Name: value`. Repeat it for more than one header. Some servers only answer requests that look like they came from their own web map:

```bash
esri2geojson -H "Referer: https://example.com/map/" https://example.com/arcgis/rest/services/Addresses/MapServer/0 addresses.geojson
```

### Python module

You can use this module in your code to get GeoJSON Feature-shaped Python `dicts` into your code:

```python
import json
from esridump.dumper import EsriDumper

d = EsriDumper('http://example.com/arcgis/rest/services/Layer/MapServer/1')

# Iterate over each feature
for feature in d:
    print(json.dumps(feature))

d = EsriDumper('http://example.com/arcgis/rest/services/Layer/MapServer/2')

# Or get all features in one list
all_features = list(d)
```

## Methodology

The module will do its best to find the most efficient method of retrieving data from the Esri server, given [the capabilities of the server](http://resources.arcgis.com/en/help/arcgis-rest-api/index.html#/Query_Feature_Service_Layer/02r3000000r1000000/). There are several strategies we use to get the data, described here in most to least efficient order:

### `resultOffset` Pagination

In ArcGIS REST API version 10.3, Esri added support for pagination directly with the `resultOffset` and `resultRecordCount` parameters. Unfortunately, most servers don't support this feature because the backend SQL engine must also be configured to support it. So far, it seems that only the Esri-hosted layers support this feature reliably.

`resultOffset` queries get slower as the offset grows, because the server has to skip every earlier row. So when a layer also supports statistics and its object IDs are dense (the span between the minimum and maximum `objectId` is at most 1.25 times the row count), we page with the `objectId` statistics `where`-clauses described below instead, which cost the same at any depth. Layers with sparse object IDs stay on `resultOffset`, because `where`-clause ranges over sparse IDs would take many more requests. Set `oid_density_limit` (`--oid-density-limit` on the command line) to change the 1.25 limit, or to `0` to always use `resultOffset` when it's available.

### `objectId` Field Chunking

In ArcGIS REST API version 10.0, Esri added support for the server to return an exhaustive list of object IDs for all features in a layer. Once this list of object IDs is retrieved, we break it into chunks of `maxRecordCount` queries using the `objectIds` parameter.

### `objectId` Statistics `where`-clauses

In ArcGIS REST API version 10.1, Esri added support for performing various statistical queries on the server without requiring the client to download the whole dataset. On servers that support this and don't respond to the `objectIds` queries, we will use a minimum and maximum statistics query to find the minimum and maximum values for the `objectId` column, then build chunks of `where`-clauses that narrow the range down to `objectId`s between two fenceposts.

### Geometry Quadtree Queries

When a server does not support any of these methods, we'll make recursive quad-tree queries using bounding envelopes. We start with a query for the layer's entire `extent`. If the server returns exactly the `maxRecordCount` number of features, we split that `extent` into 4 equal rectangles and query those. If those smaller queries return `maxRecordCount` features, we split the rectangle again and continue until the server returns something less than the `maxRecordCount`.

## Development

To suggest changes or improvements to this code, create a fork on Github and clone your repository locally:

```
git clone git@github.com:openaddresses/pyesridump.git # replace with your fork
cd pyesridump
```

We use [uv](https://docs.astral.sh/uv/) to manage dependencies for development. Make sure you have [uv installed](https://docs.astral.sh/uv/getting-started/installation/) and then install the dependencies for development:

```
uv sync
```

Use `uv run` to run the `esri2geojson` command with your changes, and to run (and add) tests to check that your changes didn't break anything:

```
uv run esri2geojson https://example.com/arcgis/rest/services/Layer/MapServer/0 output.geojson
uv run pytest
```

We use [ruff](https://docs.astral.sh/ruff/) to lint and format the code. Install the [pre-commit](https://pre-commit.com/) hooks to run it, and to keep `uv.lock` up to date, before each commit:

```
uv run pre-commit install
```

[pre-commit.ci](https://pre-commit.ci/) runs the same hooks on pull requests and pushes a commit to fix anything it can.

## See Also
This Python module was extracted from OpenAddresses [`machine`](http://github.com/openaddresses/machine), which was inspired by code from [`koop`](https://github.com/koopjs/koop). A similar node/JavaScript module is available in [`esri-dump`](https://github.com/openaddresses/esri-dump).
