"""Look up a bag locally in fixed, public roaster catalogs."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from http.client import HTTPException
import json
import os
import re
import unicodedata
from urllib.request import HTTPRedirectHandler, Request, build_opener


@dataclass(frozen=True)
class Catalog:
    publisher: str
    host: str
    collection: str = ""
    coffee_types: tuple[str, ...] = ("coffee",)


# These URLs are transport configuration. Catalog results are evaluated for
# the current request and are never written to the reviewed registry.
_CATALOGS = (
    Catalog("Black & White Coffee Roasters", "blackwhiteroasters.com", "all-coffee",
            ("retail yr", "retail so")),
    Catalog("Counter Culture Coffee", "counterculturecoffee.com"),
    Catalog("Equator Coffees", "www.equatorcoffees.com"),
    Catalog("Intelligentsia Coffee", "www.intelligentsia.com"),
    Catalog("Kicking Horse Coffee", "kickinghorsecoffee.com", "coffee"),
    Catalog("Onyx Coffee Lab", "onyxcoffeelab.com", "coffee"),
    Catalog("Peet's Coffee", "www.peets.com", "signature-blends"),
    Catalog("PT's Coffee Roasting", "www.ptscoffee.com", "coffee", ("coffee", "coffee - nosubscribe")),
    Catalog("Starbucks", "www.shop.starbucks.com", "all-coffee", ("coffee beans", "reserve")),
    Catalog("Stumptown Coffee Roasters", "www.stumptowncoffee.com", coffee_types=(
        "coffee/blends", "coffee/single origin",
    )),
    Catalog("Verve Coffee Roasters", "www.vervecoffee.com"),
)
_ROASTS = {
    "light": "light",
    "medium light": "medium-light",
    "light medium": "medium-light",
    "medium": "medium",
    "med": "medium",
    "medium dark": "medium-dark",
    "med dark": "medium-dark",
    "dark": "dark",
}
_CATALOG_LIMIT = 2_500_000


def name_key(value: str) -> str:
    letters = unicodedata.normalize("NFKD", value.casefold())
    letters = "".join(char for char in letters if not unicodedata.combining(char))
    return " ".join(re.findall(r"[^\W_]+", letters.replace("'", "").replace("’", "")))


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _catalog_url(catalog: Catalog) -> str:
    collection = f"/collections/{catalog.collection}" if catalog.collection else ""
    return f"https://{catalog.host}{collection}/products.json?limit=250"


def _read_catalog(catalog: Catalog) -> list | None:
    request = Request(_catalog_url(catalog), headers={
        "Accept": "application/json", "User-Agent": "CoffeeLab/0.1",
    })
    try:
        with build_opener(_NoRedirect()).open(request, timeout=8) as response:
            data = response.read(_CATALOG_LIMIT + 1)
        if len(data) > _CATALOG_LIMIT:
            return None
        payload = json.loads(data)
    except (OSError, ValueError, HTTPException):
        return None
    products = payload.get("products") if isinstance(payload, dict) else None
    return products if isinstance(products, list) else None


def _catalog_details(product: dict) -> tuple[str | None, list[str]]:
    roasts = set()
    flavor_notes = []
    tags = product.get("tags")
    if not isinstance(tags, list):
        return None, []
    for tag in tags:
        if not isinstance(tag, str) or len(tag) > 80:
            continue
        label = tag.casefold()
        for prefix in ("roast:", "roastlevel__", "roast level__"):
            if label.startswith(prefix):
                roast = _ROASTS.get(name_key(tag[len(prefix):]).removesuffix(" roast"))
                if roast is not None:
                    roasts.add(roast)
                break
        for prefix in ("flavor profile:", "tasting notes:", "notes_"):
            if label.startswith(prefix):
                note = tag[len(prefix):].strip()
                if note and note not in flavor_notes:
                    flavor_notes.append(note)
                break
    return (next(iter(roasts)) if len(roasts) == 1 else None), flavor_notes[:5]


def _publisher_names(catalog: Catalog) -> set[str]:
    publisher = name_key(catalog.publisher)
    short = publisher.split(" coffee")[0]
    aliases = {publisher, short}
    if short == "black white":
        aliases.add("black and white")
    return aliases


def _matches(catalog: Catalog, products: list, wanted: str) -> list[dict]:
    prefixes = _publisher_names(catalog)
    matches = []
    for product in products:
        if not isinstance(product, dict):
            continue
        title, handle, kind = (product.get(field) for field in ("title", "handle", "product_type"))
        if not all(isinstance(field, str) for field in (title, handle, kind)):
            continue
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,159}", handle) or not title.strip() or len(title) > 180:
            continue
        if kind.casefold() not in catalog.coffee_types:
            continue
        title_key = name_key(title)
        names = {title_key}
        for publisher in prefixes:
            prefix = f"{publisher} "
            names.add(title_key.removeprefix(prefix) if title_key.startswith(prefix) else prefix + title_key)
        if wanted not in names:
            continue
        roast, notes = _catalog_details(product)
        url = f"https://{catalog.host}/products/{handle}"
        matches.append({
            "name": title,
            "publisher": catalog.publisher,
            "catalog_roast_tag": roast,
            "catalog_flavor_tags": notes,
            "catalog_url": _catalog_url(catalog),
            "provenance": [{"kind": "live_official_listing", "url": url}],
            "recipe_variants": [],
        })
    return matches


def lookup_official_product(bag_name: str) -> tuple[str, list[dict]]:
    """Fetch only preconfigured listing URLs; no request field goes over the wire."""
    if os.environ.get("COFFEE_OFFICIAL_LOOKUP", "").casefold() in {"off", "0"}:
        return "disabled", []
    wanted = name_key(bag_name)
    if not wanted or len(wanted) > 180:
        return "no_credible_match", []

    catalogs = tuple(
        catalog for catalog in _CATALOGS
        if any(wanted.startswith(prefix + " ") for prefix in _publisher_names(catalog))
    ) or _CATALOGS
    matches = {}
    checked = 0
    with ThreadPoolExecutor(max_workers=len(catalogs)) as executor:
        for catalog, products in zip(catalogs, executor.map(_read_catalog, catalogs)):
            if products is None:
                continue
            checked += 1
            for match in _matches(catalog, products, wanted):
                matches[match["provenance"][0]["url"]] = match
    if matches:
        return ("matched" if len(matches) == 1 else "ambiguous"), list(matches.values())
    return ("no_credible_match" if checked else "unavailable"), []
