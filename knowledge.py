"""Public website importer and simple SQLite keyword retriever."""
import json
import re
import sqlite3
import time
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

USER_AGENT = "CanopyTentsSupportBot/1.0 (public product information importer)"


class StoreKnowledge:
    def __init__(self, db_path, store_url):
        self.db_path = str(db_path)
        self.store_url = store_url.rstrip("/") + "/"
        self.domain = urlparse(self.store_url).netloc

    def connect(self):
        return sqlite3.connect(self.db_path)

    def initialize(self):
        with self.connect() as con:
            con.execute("""CREATE TABLE IF NOT EXISTS pages (
                url TEXT PRIMARY KEY, name TEXT NOT NULL, facts TEXT NOT NULL,
                updated_at INTEGER NOT NULL)""")

    def stats(self):
        with self.connect() as con:
            count = con.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
        return {"indexed_pages": count, "store_url": self.store_url}

    def _get(self, url):
        try:
            response = requests.get(url, timeout=15, headers={"User-Agent": USER_AGENT})
            response.raise_for_status()
            return response.text
        except requests.RequestException:
            return ""

    def _sitemap_urls(self):
        queue = [urljoin(self.store_url, "sitemap.xml"),
                 urljoin(self.store_url, "sitemap_index.xml")]
        seen, pages = set(), []
        while queue and len(seen) < 20 and len(pages) < 250:
            sitemap_url = queue.pop(0)
            if sitemap_url in seen or urlparse(sitemap_url).netloc != self.domain:
                continue
            seen.add(sitemap_url)
            xml = self._get(sitemap_url)
            if not xml:
                continue
            soup = BeautifulSoup(xml, "xml")
            is_index = bool(soup.find("sitemapindex"))
            for loc in soup.find_all("loc"):
                link = loc.get_text(strip=True)
                if urlparse(link).netloc != self.domain:
                    continue
                if is_index or link.lower().endswith(".xml"):
                    if link not in seen:
                        queue.append(link)
                elif link not in pages:
                    pages.append(link)
                if len(pages) >= 250:
                    break
        return pages

    def _extract(self, url, html):
        soup = BeautifulSoup(html, "html.parser")
        title = soup.find("h1")
        name = title.get_text(" ", strip=True) if title else (
            soup.title.get_text(" ", strip=True) if soup.title else url)
        facts = []
        # Prefer structured Product data when the website publishes it.
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string or script.get_text())
            except (ValueError, TypeError):
                continue
            nodes = data if isinstance(data, list) else [data]
            index = 0
            while index < len(nodes):
                node = nodes[index]
                index += 1
                if not isinstance(node, dict):
                    continue
                if isinstance(node.get("@graph"), list):
                    nodes.extend(node["@graph"])
                kind = node.get("@type", [])
                if isinstance(kind, str):
                    kind = [kind]
                if "Product" not in kind:
                    continue
                name = node.get("name") or name
                if node.get("description"):
                    facts.append("Description: " + str(node["description"]))
                offers = node.get("offers", {})
                if isinstance(offers, list):
                    offers = offers[0] if offers else {}
                if isinstance(offers, dict):
                    if offers.get("price") is not None:
                        facts.append(f"Listed price: {offers.get('priceCurrency', '')} {offers['price']}".strip())
                    if offers.get("availability"):
                        facts.append("Availability field: " + str(offers["availability"]).split("/")[-1])
                brand = node.get("brand")
                if isinstance(brand, dict):
                    brand = brand.get("name")
                if brand:
                    facts.append("Brand: " + str(brand))
                for key in ("sku", "material", "color", "size"):
                    if node.get(key):
                        facts.append(f"{key.title()}: {node[key]}")
        # Remove non-content elements before extracting visible text.
        for tag in soup(["script", "style", "noscript", "svg"]):
            tag.decompose()
        text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
        if text:
            facts.append("Page text: " + text[:4500])
        return name[:300], "\n".join(facts)[:7000]

    def sync(self):
        urls = self._sitemap_urls() or [self.store_url]
        urls = sorted(set(urls), key=lambda u: (
            0 if any(k in u.lower() for k in ("product", "tent", "shipping", "return", "faq")) else 1, u
        ))[:80]
        saved, skipped = 0, 0
        for url in urls:
            if urlparse(url).netloc != self.domain:
                continue
            html = self._get(url)
            if not html:
                skipped += 1
                continue
            name, facts = self._extract(url, html)
            if not facts:
                skipped += 1
                continue
            with self.connect() as con:
                con.execute("INSERT OR REPLACE INTO pages VALUES(?,?,?,?)",
                            (url, name, facts, int(time.time())))
            saved += 1
        return {"indexed": saved, "skipped": skipped, "total": self.stats()["indexed_pages"],
                "note": "Imported public page text and available Product JSON-LD. Verify commercial details on the live product page."}

    @staticmethod
    def _tokens(text):
        return set(re.findall(r"[a-z0-9]+", text.lower()))

    def search(self, query, limit=6):
        terms = self._tokens(query)
        with self.connect() as con:
            rows = con.execute("SELECT url,name,facts FROM pages").fetchall()
        scored = []
        for url, name, facts in rows:
            score = len(terms & self._tokens(name + " " + facts))
            if score:
                scored.append((score, url, name, facts))
        scored.sort(key=lambda row: row[0], reverse=True)
        return [{"url": url, "name": name, "facts": facts[:2500]}
                for _, url, name, facts in scored[:limit]]
