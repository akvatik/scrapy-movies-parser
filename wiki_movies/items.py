import scrapy


class WikipediaMovieItem(scrapy.Item):
    title = scrapy.Field()
    genre = scrapy.Field()
    director = scrapy.Field()
    country = scrapy.Field()
    year = scrapy.Field()
    imdb_rating = scrapy.Field()
    wikipedia_url = scrapy.Field()

    # Internal fields used during crawling; they are excluded from CSV export.
    imdb_id = scrapy.Field()
    wikidata_id = scrapy.Field()
