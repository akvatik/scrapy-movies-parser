from itemadapter import ItemAdapter

from wiki_movies.utils import normalize_text


class MovieExportPipeline:
    export_fields = (
        "title",
        "genre",
        "director",
        "country",
        "year",
        "imdb_rating",
        "wikipedia_url",
    )

    def process_item(self, item, spider):
        adapter = ItemAdapter(item)

        for field_name in self.export_fields:
            value = adapter.get(field_name, "")
            if value is None:
                value = ""
            adapter[field_name] = normalize_text(str(value))

        if not any(adapter.get(name) for name in ("genre", "director", "country", "year")):
            spider.logger.warning(
                "Film page has no extracted infobox fields: %s",
                adapter.get("wikipedia_url", ""),
            )

        return item
