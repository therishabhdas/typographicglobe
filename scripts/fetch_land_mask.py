"""Download the Natural Earth 10m land polygons used only for gap filling / coverage checks."""
import urllib.request
from common import SOURCE

URL = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_land.geojson"
dest = SOURCE / "ne_10m_land.geojson"
if dest.exists():
    print("already there:", dest)
else:
    urllib.request.urlretrieve(URL, dest)
    print("saved", dest, dest.stat().st_size // 1024, "KB")