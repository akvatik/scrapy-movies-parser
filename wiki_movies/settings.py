BOT_NAME = "wiki_movies"

SPIDER_MODULES = ["wiki_movies.spiders"]
NEWSPIDER_MODULE = "wiki_movies.spiders"

ROBOTSTXT_OBEY = False

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36 "
    "ScrapyCourseProject/1.0 (+https://ru.wikipedia.org/)"
)

DOWNLOAD_DELAY = 1.0
RANDOMIZE_DOWNLOAD_DELAY = True
CONCURRENT_REQUESTS = 8
DOWNLOAD_TIMEOUT = 25

RETRY_ENABLED = True
RETRY_TIMES = 3
TELNETCONSOLE_ENABLED = False

AUTOTHROTTLE_ENABLED = True
AUTOTHROTTLE_START_DELAY = 1.0
AUTOTHROTTLE_MAX_DELAY = 10.0
AUTOTHROTTLE_TARGET_CONCURRENCY = 2.0

DEFAULT_REQUEST_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ru,en;q=0.9",
}

ITEM_PIPELINES = {
    "wiki_movies.pipelines.MovieExportPipeline": 300,
}

FEED_EXPORT_ENCODING = "utf-8"
FEED_EXPORT_FIELDS = [
    "title",
    "genre",
    "director",
    "country",
    "year",
    "imdb_rating",
    "wikipedia_url",
]

LOG_LEVEL = "INFO"
