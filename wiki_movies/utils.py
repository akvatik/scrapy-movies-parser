import json
import re
from html import unescape
from urllib.parse import quote_plus


REFERENCE_RE = re.compile(r"\[\s*\d+\s*]|\[\s*[a-zа-я]\s*]", re.IGNORECASE)
NOISE_NOTE_RE = re.compile(r"\[(?:источник|нет источника|уточнить|значимость)[^\]]*]", re.IGNORECASE)
WHITESPACE_RE = re.compile(r"\s+")
YEAR_RE = re.compile(r"(18|19|20|21)\d{2}")
IMDB_ID_RE = re.compile(r"(tt\d{6,10})", re.IGNORECASE)
WIKIDATA_ID_RE = re.compile(r"(Q\d+)")
JSON_IMDB_RATING_RE = re.compile(r'"ratingValue"\s*:\s*"?(?P<rating>\d+(?:\.\d+)?)"?')

IGNORED_TOKENS = {
    "",
    ",",
    ";",
    "/",
    "|",
    "и",
    "или",
    "•",
}


def normalize_text(value):
    if value is None:
        return ""

    text = unescape(str(value)).replace("\xa0", " ")
    text = REFERENCE_RE.sub("", text)
    text = NOISE_NOTE_RE.sub("", text)
    text = WHITESPACE_RE.sub(" ", text)
    return text.strip(" \t\r\n,;")


def extract_page_title(response):
    title = normalize_text(
        response.xpath('normalize-space(string(//*[@id="firstHeading"]))').get()
    )
    if title:
        return title

    og_title = normalize_text(response.css('meta[property="og:title"]::attr(content)').get())
    if og_title:
        return og_title.split(" — Википедия", 1)[0].strip()

    page_name = response.url.split("/wiki/")[-1]
    page_name = page_name.replace("_", " ")
    return normalize_text(page_name)


def unique_preserve_order(values):
    seen = set()
    result = []
    for value in values:
        key = value.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(value)
    return result


def canonicalize_label(label):
    text = normalize_text(label).lower().replace("ё", "е")
    text = text.replace(":", "")
    return WHITESPACE_RE.sub(" ", text)


def labels_match(header, variants):
    header_key = canonicalize_label(header)
    if not header_key:
        return False

    for variant in variants:
        variant_key = canonicalize_label(variant)
        if header_key == variant_key:
            return True
        if header_key.startswith(variant_key) or variant_key.startswith(header_key):
            return True
        if f" {variant_key} " in f" {header_key} ":
            return True
    return False


def selector_text_values(selector):
    values = []

    list_nodes = selector.xpath(".//li")
    if list_nodes:
        for node in list_nodes:
            text = normalize_text(" ".join(node.xpath(".//text()[normalize-space()]").getall()))
            if text and text.casefold() not in IGNORED_TOKENS:
                values.append(text)
        return unique_preserve_order(values)

    link_nodes = selector.xpath(
        './/a[normalize-space() and not(ancestor::sup[contains(@class, "reference")])]'
    )
    for node in link_nodes:
        text = normalize_text(" ".join(node.xpath(".//text()[normalize-space()]").getall()))
        if text and text.casefold() not in IGNORED_TOKENS:
            values.append(text)

    if values:
        return unique_preserve_order(values)

    raw_text = normalize_text(" ".join(selector.xpath(".//text()[normalize-space()]").getall()))
    if not raw_text:
        return []

    parts = [
        normalize_text(part)
        for part in re.split(r"\s*(?:,|;|/|\||•)\s*|\s{2,}", raw_text)
    ]
    parts = [part for part in parts if part and part.casefold() not in IGNORED_TOKENS]
    if parts:
        return unique_preserve_order(parts)

    return [raw_text]


def extract_infobox_value(infobox, field_variants):
    if infobox is None:
        return ""

    rows = infobox.xpath(".//tr[th]")
    for row in rows:
        header = normalize_text(" ".join(row.xpath("./th[1]//text()[normalize-space()]").getall()))
        if not labels_match(header, field_variants):
            continue

        value_selector = row.xpath("./td[1] | ./th/following-sibling::td[1]")
        if not value_selector:
            continue

        values = selector_text_values(value_selector[0])
        if values:
            return ", ".join(values)

    return ""


def extract_year_from_text(value):
    if not value:
        return ""

    match = YEAR_RE.search(value)
    return match.group(0) if match else ""


def extract_imdb_id_from_text(value):
    if not value:
        return ""

    match = IMDB_ID_RE.search(value)
    return match.group(1).lower() if match else ""


def normalize_imdb_id(value):
    if not value:
        return ""

    imdb_id = normalize_text(value).lower()
    if imdb_id.startswith("tt"):
        return imdb_id
    digits = re.sub(r"\D+", "", imdb_id)
    return f"tt{digits}" if digits else ""


def extract_imdb_rating_from_html(html):
    if not html:
        return ""

    scripts = re.findall(
        r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>',
        html,
        flags=re.IGNORECASE | re.DOTALL,
    )

    for script_body in scripts:
        try:
            payload = json.loads(script_body.strip())
        except json.JSONDecodeError:
            continue

        rating = _find_rating_in_json(payload)
        if rating:
            return rating

    match = JSON_IMDB_RATING_RE.search(html)
    if match:
        return match.group("rating")

    return ""


def _find_rating_in_json(payload):
    if isinstance(payload, dict):
        aggregate = payload.get("aggregateRating")
        if isinstance(aggregate, dict):
            rating = normalize_text(aggregate.get("ratingValue", ""))
            if rating:
                return rating

        for value in payload.values():
            rating = _find_rating_in_json(value)
            if rating:
                return rating

    if isinstance(payload, list):
        for value in payload:
            rating = _find_rating_in_json(value)
            if rating:
                return rating

    return ""


def build_imdb_title_url(imdb_id):
    return f"https://www.imdb.com/title/{normalize_imdb_id(imdb_id)}/"


def build_imdb_rating_api_url(imdb_id):
    return f"https://api.agregarr.org/api/ratings?id={normalize_imdb_id(imdb_id)}"


def build_imdb_search_url(title, year=""):
    query = normalize_text(title)
    if year:
        query = f"{query} {year}"
    return f"https://www.imdb.com/find/?q={quote_plus(query)}&s=tt&ttype=ft"


def extract_wikidata_id_from_links(hrefs):
    for href in hrefs:
        match = WIKIDATA_ID_RE.search(href or "")
        if match:
            return match.group(1)
    return ""


def is_probably_movie_page(response, extracted):
    title = extract_page_title(response)
    if "(значения)" in title.lower():
        return False

    page_categories = " ".join(
        normalize_text(text).lower() for text in response.css("#mw-normal-catlinks a::text").getall()
    )
    if "страницы значений" in page_categories:
        return False

    if any(extracted.get(name) for name in ("genre", "director", "country", "year")):
        return True

    intro = " ".join(
        normalize_text(text).lower()
        for text in response.xpath(
            '//*[@id="mw-content-text"]//p[position() <= 2]//text()[normalize-space()]'
        ).getall()
    )

    film_keywords = (
        " фильм",
        " кинофильм",
        " телефильм",
        " мультфильм",
        " художественный фильм",
        " документальный фильм",
        " короткометражный фильм",
    )
    return any(keyword in f" {intro} " for keyword in film_keywords)
