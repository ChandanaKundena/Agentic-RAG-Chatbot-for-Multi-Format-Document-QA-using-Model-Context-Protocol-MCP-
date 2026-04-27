"""Wikipedia fallback search utility — cleaned"""
import requests
from typing import Dict, Any


class WikipediaSearch:
    """Search Wikipedia as a fallback when documents don't contain the answer"""

    BASE_URL = "https://en.wikipedia.org/w/api.php"
    HEADERS = {"User-Agent": "AgenticRAG-Chatbot/2.0"}
    TIMEOUT = 6

    def search(self, query: str) -> Dict[str, Any]:
        """
        Search Wikipedia for `query`.

        Returns:
            dict with keys: success (bool), title, content, url  (on success)
                            success (False), error (str)          (on failure)
        """
        try:
            clean = self._clean_query(query)

            # Step 1: find the best matching article title
            search_resp = requests.get(
                self.BASE_URL,
                params={
                    "action": "query",
                    "format": "json",
                    "list": "search",
                    "srsearch": clean,
                    "srlimit": 3,
                },
                headers=self.HEADERS,
                timeout=self.TIMEOUT,
            )

            if search_resp.status_code != 200:
                return {"success": False, "error": "Wikipedia search request failed"}

            results = search_resp.json().get("query", {}).get("search", [])
            if not results:
                return {"success": False, "error": "No Wikipedia results found"}

            page_title = results[0]["title"]

            # Step 2: fetch a meaningful extract
            content = self._get_page_extract(page_title)

            return {
                "success": True,
                "title": page_title,
                "content": content,
                "url": f"https://en.wikipedia.org/wiki/{page_title.replace(' ', '_')}",
            }

        except requests.exceptions.Timeout:
            return {"success": False, "error": "Wikipedia request timed out"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def _clean_query(self, query: str) -> str:
        """Strip common question-word prefixes so Wikipedia finds a better article"""
        prefixes = [
            "what is", "what are", "who is", "who are",
            "where is", "where are", "when was", "when is",
            "how to", "how does", "explain", "define",
            "tell me about", "meaning of",
        ]
        clean = query.lower().strip().rstrip("?")
        for prefix in prefixes:
            if clean.startswith(prefix):
                clean = clean[len(prefix):].strip()
                break
        return clean

    def _get_page_extract(self, page_title: str) -> str:
        """Fetch the intro extract for a Wikipedia page"""
        try:
            resp = requests.get(
                self.BASE_URL,
                params={
                    "action": "query",
                    "format": "json",
                    "prop": "extracts",
                    "exintro": True,
                    "explaintext": True,
                    "exchars": 1500,
                    "titles": page_title,
                },
                headers=self.HEADERS,
                timeout=self.TIMEOUT,
            )
            if resp.status_code == 200:
                pages = resp.json().get("query", {}).get("pages", {})
                for _, page_info in pages.items():
                    extract = page_info.get("extract", "").strip()
                    if extract:
                        return extract
            return "No content available from Wikipedia."
        except Exception as e:
            return f"Error fetching Wikipedia content: {e}"