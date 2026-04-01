import json

import scrapy

from wiki_movies.items import WikipediaMovieItem
from wiki_movies.utils import (
    build_imdb_rating_api_url,
    build_imdb_search_url,
    extract_imdb_id_from_text,
    extract_infobox_value,
    extract_page_title,
    extract_wikidata_id_from_links,
    extract_year_from_text,
    is_probably_movie_page,
    normalize_imdb_id,
    normalize_text,
)


class WikipediaMoviesSpider(scrapy.Spider):
    name = "wikipedia_movies"
    allowed_domains = [
        "ru.wikipedia.org",
        "www.wikidata.org",
        "wikidata.org",
        "www.imdb.com",
        "imdb.com",
        "api.agregarr.org",
    ]
    start_urls = [
        (
            "https://ru.wikipedia.org/w/index.php?"
            "title=Категория:Фильмы_по_алфавиту&"
            "pageuntil=38-я+параллель+%28фильм%29#mw-pages"
        )
    ]

    genre_labels = (
        "Жанр",
        "Жанры",
    )
    director_labels = (
        "Режиссёр",
        "Режиссер",
        "Режиссёры",
        "Режиссеры",
        "Постановщик",
    )
    country_labels = (
        "Страна",
        "Страны",
        "Страна производства",
    )
    year_labels = (
        "Год",
        "Дата премьеры",
        "Премьера",
        "Первый показ",
        "Выход",
    )

    imdb_headers = {
        "Accept-Language": "en-US,en;q=0.9",
    }

    def parse(self, response):
        movie_links = response.css("#mw-pages li a::attr(href)").getall()
        if not movie_links:
            self.logger.warning("No movie links found on category page: %s", response.url)

        for href in movie_links:
            if not self.is_article_link(href):
                continue
            yield response.follow(
                href,
                callback=self.parse_movie,
                errback=self.errback_movie,
            )

        next_page = response.xpath(
            '//div[@id="mw-pages"]//a[contains(normalize-space(), "Следующая страница")]/@href'
        ).get()
        if next_page:
            yield response.follow(
                next_page,
                callback=self.parse,
                errback=self.errback_category,
            )

    def parse_movie(self, response):
        infoboxes = response.xpath('//table[contains(@class, "infobox")]')
        infobox = infoboxes[0] if infoboxes else None

        item = WikipediaMovieItem()
        item["title"] = extract_page_title(response)
        item["genre"] = extract_infobox_value(infobox, self.genre_labels)
        item["director"] = extract_infobox_value(infobox, self.director_labels)
        item["country"] = extract_infobox_value(infobox, self.country_labels)

        year_value = extract_infobox_value(infobox, self.year_labels)
        item["year"] = extract_year_from_text(year_value)
        item["imdb_rating"] = ""
        item["wikipedia_url"] = response.url.split("#", 1)[0]

        if not is_probably_movie_page(response, item):
            self.logger.info("Skipping non-movie page: %s", response.url)
            return

        imdb_id = self.extract_imdb_id(response)
        if imdb_id:
            item["imdb_id"] = imdb_id
            yield scrapy.Request(
                url=build_imdb_rating_api_url(imdb_id),
                callback=self.parse_imdb_rating_api,
                errback=self.errback_imdb,
                meta={"item": item},
            )
            return

        wikidata_id = extract_wikidata_id_from_links(
            response.xpath('//*[@id="t-wikibase"]//a/@href | //a[contains(@href, "wikidata.org/wiki/Q")]/@href').getall()
        )
        if wikidata_id:
            item["wikidata_id"] = wikidata_id
            yield response.follow(
                f"https://www.wikidata.org/wiki/Special:EntityData/{wikidata_id}.json",
                callback=self.parse_wikidata,
                errback=self.errback_wikidata,
                meta={"item": item},
            )
            return

        yield from self.request_imdb_search(response, item)

    def parse_wikidata(self, response):
        item = response.meta["item"]

        try:
            payload = json.loads(response.text)
        except json.JSONDecodeError:
            self.logger.warning("Failed to decode Wikidata JSON: %s", response.url)
            yield from self.request_imdb_search(response, item)
            return

        wikidata_id = item.get("wikidata_id", "")
        claims = payload.get("entities", {}).get(wikidata_id, {}).get("claims", {})
        imdb_claims = claims.get("P345", [])

        imdb_id = ""
        for claim in imdb_claims:
            datavalue = (
                claim.get("mainsnak", {})
                .get("datavalue", {})
                .get("value", "")
            )
            imdb_id = normalize_imdb_id(datavalue)
            if imdb_id:
                break

        if imdb_id:
            item["imdb_id"] = imdb_id
            yield scrapy.Request(
                url=build_imdb_rating_api_url(imdb_id),
                callback=self.parse_imdb_rating_api,
                errback=self.errback_imdb,
                meta={"item": item},
            )
            return

        yield from self.request_imdb_search(response, item)

    def request_imdb_search(self, response, item):
        title = item.get("title", "")
        year = item.get("year", "")
        if not title:
            yield item
            return

        self.logger.info("IMDb id not found directly, searching IMDb for: %s", title)
        yield scrapy.Request(
            url=build_imdb_search_url(title, year),
            callback=self.parse_imdb_search,
            errback=self.errback_imdb,
            meta={"item": item},
            headers=self.imdb_headers,
        )

    def parse_imdb_search(self, response):
        item = response.meta["item"]

        candidate_hrefs = response.xpath('//a[contains(@href, "/title/tt")]/@href').getall()
        seen = set()
        for href in candidate_hrefs:
            imdb_id = extract_imdb_id_from_text(href)
            if not imdb_id or imdb_id in seen:
                continue
            seen.add(imdb_id)
            item["imdb_id"] = imdb_id
            yield scrapy.Request(
                url=build_imdb_rating_api_url(imdb_id),
                callback=self.parse_imdb_rating_api,
                errback=self.errback_imdb,
                meta={"item": item},
            )
            return

        self.logger.warning("IMDb search returned no matches for: %s", item.get("title", ""))
        yield item

    def parse_imdb_rating_api(self, response):
        item = response.meta["item"]

        try:
            payload = json.loads(response.text)
        except json.JSONDecodeError:
            self.logger.info("IMDb rating API returned invalid JSON: %s", response.url)
            yield item
            return

        rating = ""
        if isinstance(payload, list) and payload:
            rating_value = payload[0].get("rating")
            if rating_value not in (None, ""):
                rating = str(rating_value)
        elif isinstance(payload, dict):
            rating_value = payload.get("rating")
            if rating_value not in (None, ""):
                rating = str(rating_value)

        item["imdb_rating"] = rating

        if not item["imdb_rating"]:
            self.logger.info(
                "IMDb rating is unavailable for %s (imdb_id=%s)",
                item.get("title", ""),
                item.get("imdb_id", ""),
            )

        yield item

    def extract_imdb_id(self, response):
        imdb_links = response.xpath('//a[contains(@href, "imdb.com/title/tt")]/@href').getall()
        for href in imdb_links:
            imdb_id = extract_imdb_id_from_text(href)
            if imdb_id:
                return imdb_id

        return extract_imdb_id_from_text(response.text)

    def errback_category(self, failure):
        self.logger.error("Category request failed: %s", failure.request.url)

    def errback_movie(self, failure):
        self.logger.error("Movie page request failed: %s", failure.request.url)

    def errback_wikidata(self, failure):
        self.logger.warning("Wikidata request failed: %s", failure.request.url)
        item = failure.request.meta.get("item")
        if item:
            yield from self.request_imdb_search(failure.request, item)

    def errback_imdb(self, failure):
        self.logger.info("IMDb request failed, rating left empty: %s", failure.request.url)
        item = failure.request.meta.get("item")
        if item:
            yield item

    @staticmethod
    def is_article_link(href):
        if not href or not href.startswith("/wiki/"):
            return False

        article_part = href[len("/wiki/") :]
        blocked_prefixes = (
            "Категория:",
            "Служебная:",
            "Файл:",
            "Шаблон:",
            "Википедия:",
            "Wikipedia:",
            "Обсуждение:",
            "Портал:",
            "Portal:",
            "Help:",
            "Special:",
        )
        return not article_part.startswith(blocked_prefixes)
