"""Discover public source families. Emit metadata and links, without copying page bodies."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import io
import csv
import json
import re
import subprocess
import sys
from urllib.parse import urljoin, urlsplit
import xml.etree.ElementTree as ET


WCR = "https://worldcoffeeresearch.org"
VARIETIES = "https://varieties.worldcoffeeresearch.org"
ONYX = "https://onyxcoffeelab.com"
ONYX_EU = "https://onyxcoffeelab.eu"
WCR_SECTIONS = {"posts", "resources", "programs", "links", "work", "newsIndex", "programsIndex", "resourcesIndex", "focusCountries", "pages"}
SITEMAP_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
KASP_URL = WCR + "/download/50d65150-1428-4ded-9852-61f23f9c10f8"
RESEARCH_PAGES = (
    "/resources/arabica-ldp-snp-marker-panel", "/resources/coffea-arabica-genome",
    "/resources/potato-taste-defect", "/resources/sensory-lexicon",
    "/resources/wcr-catie-core-collection", "/programs/international-multilocation-variety-trial",
    "/es/programs/quality-trials", "/news/2022/core-collection-cupping", "/news/2023/gxe-cupping",
    "/news/2024/cup-quality-gxe-imlvt", "/news/first-member-cupping-innovea-arabica",
    "/news/new-tool-gives-arabica-breeders-a-faster-cheaper-way-to-select-better-coffee-trees",
)
RESEARCH_HOSTS = {
    "doi.org", "dx.doi.org", "pubmed.ncbi.nlm.nih.gov", "pmc.ncbi.nlm.nih.gov",
    "www.frontiersin.org", "www.nature.com", "datadryad.org", "figshare.com",
    "www.genesys-pgr.org", "www.ncbi.nlm.nih.gov", "coffea.appliedgenomics.org",
    "onlinelibrary.wiley.com", "www.sciencedirect.com", "sca.coffee", "www.catie.ac.cr",
}


def fetch(url):
    result = subprocess.run(
        ["curl", "--fail", "--silent", "--show-error", "--location", "--retry", "1",
         "--connect-timeout", "7", "--max-time", "17", url],
        capture_output=True,
        check=False,
    )
    if result.returncode:
        reason = result.stderr.decode(errors="replace").strip().splitlines()[-1]
        raise ValueError(reason)
    return result.stdout


def xml(url):
    try:
        return ET.fromstring(fetch(url))
    except ET.ParseError as exc:
        raise ValueError(f"Invalid XML: {url}") from exc


def site_section(url):
    match = re.search(r"-section-([^-]+)-", urlsplit(url).path)
    return match[1] if match else ""


def sitemap_entries(url):
    result = xml(url)
    links = []
    skipped = Counter()
    for entry in result.findall(f"{SITEMAP_NS}url"):
        location = entry.findtext(f"{SITEMAP_NS}loc")
        if not location or urlsplit(location).scheme != "https":
            skipped["missing_https_location"] += 1
            continue
        last_modified = entry.findtext(f"{SITEMAP_NS}lastmod")
        links.append({"url": location, "evidence": url, "locale": "es" if urlsplit(location).path.startswith("/es/")
                      else "en", "upstream_version": last_modified})
        for item in entry:
            if item.tag.endswith("}link") and item.get("rel") == "alternate":
                alternate = item.get("href")
                if alternate and alternate != location and urlsplit(alternate).scheme == "https":
                    links.append({"url": alternate, "evidence": url, "locale": item.get("hreflang"),
                                  "alternate_of": location, "upstream_version": last_modified})
    return links, dict(skipped)


def sitemaps(root, allowed):
    tree = xml(root)
    entries = []
    for item in tree.findall(f"{SITEMAP_NS}sitemap"):
        url = item.findtext(f"{SITEMAP_NS}loc")
        if url:
            section = site_section(url)
            if section:
                entries.append((section, url))
    if not entries:
        raise ValueError(f"No advertised sitemap indexes in {root}")
    result = {"root": root, "sections": {}, "excluded_sections": [], "errors": {}}
    wanted = [(section, url) for section, url in entries if allowed(section)]
    result["excluded_sections"] = sorted({section for section, _ in entries if not allowed(section)})
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [(section, url, executor.submit(sitemap_entries, url)) for section, url in wanted]
        for section, url, future in futures:
            try:
                rows, skipped = future.result()
                item = result["sections"].setdefault(section, {"entries": [], "documents": [], "excluded_rows": {}})
                if section == "pages":
                    relevant = [row for row in rows if urlsplit(row["url"]).path.rstrip("/").endswith(
                        "/coffea-arabica-genome")]
                    skipped["outside_research_scope"] = len(rows) - len(relevant)
                    rows = relevant
                item["entries"].extend(rows)
                item["documents"].append(url)
                item["excluded_rows"] = dict(Counter(item["excluded_rows"]) + Counter(skipped))
            except ValueError as exc:
                result["errors"][url] = str(exc)
    return result


def shopify_collection(locale, root=ONYX):
    initial = f"{root}{locale}/collections/coffee/products.json?limit=250&page="
    result = {"pages": [], "entries": [], "errors": {}, "terminal_verified": False}
    seen = set()
    for page in range(1, 11):
        url = f"{initial}{page}"
        try:
            products = json.loads(fetch(url))["products"]
        except (ValueError, KeyError) as exc:
            result["errors"][url] = str(exc)
            break
        result["pages"].append(url)
        if not products:
            result["terminal_verified"] = True
            break
        handles = {item["handle"] for item in products}
        if seen & handles:
            result["errors"][url] = "Pagination repeated a product handle"
            break
        seen.update(handles)
        for item in products:
            handle = item["handle"]
            result["entries"].append({"url": f"{root}{locale}/products/{handle}", "evidence": url,
                                      "name": item["title"], "upstream_version": item.get("updated_at"),
                                      "locale": "en-eu" if root == ONYX_EU else "en-int" if locale else "en-us",
                                      "alternate_of": f"{ONYX}/products/{handle}" if locale else None})
    return result


class GuideCards(HTMLParser):
    def __init__(self):
        super().__init__()
        self.card = None
        self.cards = {}
        self.tab = None
        self.tab_text = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "div" and "brew-card" in attrs.get("class", "").split() and attrs.get("data-title"):
            self.card = {"name": attrs["data-title"], "tabs": []}
        if self.card is None:
            return
        if tag == "a" and "/products/" in attrs.get("href", ""):
            href = attrs["href"]
            self.cards.setdefault(href, self.card)
        if tag == "button" and "brew-tab" in attrs.get("class", "").split() and attrs.get("data-tab"):
            self.tab = attrs["data-tab"]
            self.tab_text = []

    def handle_data(self, data):
        if self.tab is not None:
            self.tab_text.append(data.strip())

    def handle_endtag(self, tag):
        if tag == "button" and self.tab is not None:
            self.card["tabs"].append((self.tab, " ".join(part for part in self.tab_text if part)))
            self.tab = None


def onyx_guides(locale, root=ONYX):
    url = f"{root}{locale}/pages/brew-guides"
    parser = GuideCards()
    parser.feed(fetch(url).decode(errors="replace"))
    if not parser.cards:
        raise ValueError("Guide card selector found no entries")
    entries = []
    for href, card in sorted(parser.cards.items()):
        product_url = urljoin(url, href)
        for selector, method in card["tabs"]:
            entries.append({"url": url, "product": product_url, "name": f"{card['name']} — {method}",
                            "selector": selector, "evidence": url,
                            "locale": "en-eu" if root == ONYX_EU else "en-int" if locale else "en-us"})
    if not entries:
        raise ValueError("Guide tab selector found no entries")
    return entries


class HelpMethods(HTMLParser):
    def __init__(self, url, locale):
        super().__init__()
        self.url = url
        self.locale = locale
        self.product = None
        self.options = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "div" and "select-method-content" in attrs.get("class", "").split():
            self.product = attrs.get("data-product")
        if tag == "button" and self.product and attrs.get("data-guide-type") and attrs.get("data-source"):
            title = attrs["data-guide-type"]
            method = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
            self.options.append({"url": self.url, "evidence": self.url, "locale": self.locale,
                                 "selector": f"{self.product}/{method}", "name": f"{self.product} — {title}",
                                 "recipe_scope": attrs["data-source"]})


def onyx_help(locale, root, locale_key):
    url = f"{root}{locale}/pages/help-me-brew"
    parser = HelpMethods(url, locale_key)
    parser.feed(fetch(url).decode(errors="replace"))
    if not parser.options:
        raise ValueError("Help Me Brew method selector found no rows")
    return parser.options


class ResearchLinks(HTMLParser):
    def __init__(self, seed):
        super().__init__()
        self.seed = seed
        self.urls = set()

    def handle_starttag(self, tag, attrs):
        href = dict(attrs).get("href")
        if tag != "a" or not href:
            return
        url = urljoin(self.seed, href)
        parsed = urlsplit(url)
        if parsed.scheme != "https":
            return
        is_wcr_artifact = "/download/" in parsed.path or ("assetUid=" in parsed.query)
        is_document = parsed.path.lower().endswith((".pdf", ".csv", ".xlsx", ".zip"))
        if parsed.hostname in RESEARCH_HOSTS or (is_wcr_artifact or is_document) and (
                parsed.hostname == "worldcoffeeresearch.org" or parsed.hostname.endswith("assets-servd.host")):
            self.urls.add(url)


def research_links(path):
    url = WCR + path
    parser = ResearchLinks(url)
    parser.feed(fetch(url).decode(errors="replace"))
    return [{"url": link, "evidence": url} for link in sorted(parser.urls)]


def kasp_inventory():
    data = fetch(KASP_URL).decode("utf-8-sig")
    rows = csv.DictReader(io.StringIO(data))
    if "Variety" not in rows.fieldnames:
        raise ValueError("KASP CSV is missing the Variety field")
    return dict(Counter(row["Variety"].strip() for row in rows))


def discover():
    result = {"wcr": sitemaps(WCR + "/sitemap.xml", WCR_SECTIONS.__contains__),
              "varieties": sitemaps(VARIETIES + "/sitemap.xml", lambda section: section.startswith("varieties")),
              "onyx": {}}
    for key, root, locale in (("en-us", ONYX, ""), ("en-int", ONYX, "/en-int"), ("en-eu", ONYX_EU, "")):
        info = result["onyx"][key] = {"products": shopify_collection(locale, root)}
        try:
            info["guides"] = onyx_guides(locale, root)
        except ValueError as exc:
            info["guides"] = []
            info["guide_error"] = str(exc)
        try:
            info["help_methods"] = onyx_help(locale, root, key)
        except ValueError as exc:
            info["help_error"] = str(exc)
    result["research_links"] = {"pages": {}, "errors": {}}
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [(path, executor.submit(research_links, path)) for path in RESEARCH_PAGES]
        for path, future in futures:
            try:
                result["research_links"]["pages"][WCR + path] = future.result()
            except ValueError as exc:
                result["research_links"]["errors"][WCR + path] = str(exc)
    try:
        result["kasp_variety_counts"] = kasp_inventory()
    except ValueError as exc:
        result["kasp_error"] = str(exc)
    return result


if __name__ == "__main__":
    try:
        print(json.dumps(discover(), ensure_ascii=False, sort_keys=True, indent=2))
    except (ValueError, OSError) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
