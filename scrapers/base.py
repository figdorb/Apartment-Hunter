from abc import ABC, abstractmethod
from typing import List, Dict

class BaseScraper(ABC):
    """Abstract base class for all scraper modules."""
    
    def __init__(self, criteria: Dict):
        """
        Initializes the scraper with criteria.
        
        :param criteria: A dictionary parsed from criteria.json
        """
        self.criteria = criteria

    @abstractmethod
    def fetch_listings(self, browser) -> List[Dict]:
        """
        Scrapes listing data from the source.
        
        :param browser: A Playwright Browser object.
        :return: A list of dictionaries representing the scraped listings:
                 [
                   {
                     "id": "unique_listing_id",
                     "url": "listing_url",
                     "title": "title or snippet",
                     "price": 6000.0,
                     "rooms": 4.0,
                     "source": "Yad2" or "Facebook Group",
                     "raw_text": "entire description for logs"
                   }
                 ]
        """
        pass
