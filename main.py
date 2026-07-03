from src.scraper import ZendeskScraper
from src.markdown_converter import MarkdownConverter
from src.file_writer import FileWriter
from src.utils import slugify

def main():

    scraper = ZendeskScraper()

    converter = MarkdownConverter()

    writer = FileWriter()

    articles = scraper.get_all_articles()

    print(f"Found {len(articles)} articles")

    for article in articles:

        try:
            title = article["title"]
            body = article["body"]

            markdown = converter.convert(body)

            """ skip empty articles """
            if not markdown.strip():
                print(f"Skip empty article: {title}")
                continue

            filename = slugify(title)

            writer.save(filename, markdown)

            print(f"✓ {filename}")

        except Exception as e:
            print(f"✗ Failed: {article['title']} -> {e}")


if __name__ == "__main__":
    main()