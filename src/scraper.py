import requests
import json

class ZendeskScraper:

    def __init__(self):
        self.base_url = "https://support.optisigns.com/api/v2/help_center"
    
    def get_all_articles(self):

        url = f"{self.base_url}/articles.json"

        articles = []

        while url:

            print(f"Fetching {url}")

            response = requests.get(url)

            response.raise_for_status()

            data = response.json()

            articles.extend(data["articles"])

            url = data["next_page"]

        return articles