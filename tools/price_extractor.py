"""Live product price extraction for Bangladeshi retailers (Star Tech, Ryans, TechLand BD, Computer Mania) & FX."""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


@dataclass
class PriceListing:
    retailer: str
    title: str
    price_bdt: int
    regular_price_bdt: int | None
    in_stock: bool
    url: str


def _parse_bdt(text: str) -> int | None:
    if not text:
        return None
    m = re.search(r"(\d[\d,]{2,})", text.replace(" ", ""))
    if not m:
        return None
    try:
        val = int(m.group(1).replace(",", ""))
        return val if 50 <= val <= 5_000_000 else None
    except ValueError:
        return None


def _tokens_match(query: str, title: str) -> bool:
    q_tokens = [t for t in re.findall(r"[a-z0-9]+", query.casefold()) if t not in {"price", "prices", "in", "bangladesh", "bd", "of", "the", "for", "a", "an"}]
    t_low = title.casefold()
    if not q_tokens:
        return True
    hits = sum(1 for t in q_tokens if t in t_low)
    return hits >= max(1, (len(q_tokens) + 1) // 2)


def fetch_startech(query: str, timeout: float = 6.0) -> list[PriceListing]:
    url = f"https://www.startech.com.bd/product/search?search={quote_plus(query)}"
    resp = requests.get(url, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "lxml")
    out: list[PriceListing] = []
    for card in soup.select(".p-item"):
        a = card.select_one(".p-item-name a")
        if not a:
            continue
        title = " ".join(a.get_text(" ", strip=True).split())
        href = a.get("href", "")
        if not _tokens_match(query, title):
            continue
        new_p = card.select_one(".price-new") or card.select_one(".p-item-price span")
        old_p = card.select_one(".price-old")
        price = _parse_bdt(new_p.get_text(" ", strip=True) if new_p else "")
        reg_price = _parse_bdt(old_p.get_text(" ", strip=True) if old_p else "")
        card_txt = card.get_text(" ", strip=True).casefold()
        in_stock = price is not None and "out of stock" not in card_txt and "up coming" not in card_txt and "upcoming" not in card_txt
        if price and in_stock:
            out.append(PriceListing("Star Tech", title, price, reg_price, True, href))
        if len(out) >= 5:
            break
    return out


def fetch_ryans(query: str, timeout: float = 6.0) -> list[PriceListing]:
    url = f"https://www.ryans.com/search?q={quote_plus(query)}"
    resp = requests.get(url, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "lxml")
    out: list[PriceListing] = []
    for card in soup.select(".category-single-product, .card-body"):
        a = card.select_one("a.product-title-grid, .card-title a, a[href*='ryans.com/']")
        if not a:
            continue
        title = " ".join(a.get_text(" ", strip=True).split())
        href = a.get("href", "")
        if not title or not _tokens_match(query, title):
            continue
        pr_el = card.select_one(".pr-text, .price, .special-price")
        price = _parse_bdt(pr_el.get_text(" ", strip=True) if pr_el else card.get_text(" ", strip=True))
        card_txt = card.get_text(" ", strip=True).casefold()
        in_stock = price is not None and "out of stock" not in card_txt and "upcoming" not in card_txt
        if price and in_stock:
            out.append(PriceListing("Ryans", title, price, None, True, href))
        if len(out) >= 5:
            break
    return out


def fetch_techland(query: str, timeout: float = 6.0) -> list[PriceListing]:
    url = f"https://www.techlandbd.com/index.php?route=product/search&search={quote_plus(query)}"
    resp = requests.get(url, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "lxml")
    out: list[PriceListing] = []
    for card in soup.select(".product-layout, .product-thumb"):
        a = card.select_one(".name a, h4 a")
        if not a:
            continue
        title = " ".join(a.get_text(" ", strip=True).split())
        href = a.get("href", "")
        if not _tokens_match(query, title):
            continue
        new_p = card.select_one(".price-new, .price")
        old_p = card.select_one(".price-old")
        price = _parse_bdt(new_p.get_text(" ", strip=True) if new_p else "")
        reg_price = _parse_bdt(old_p.get_text(" ", strip=True) if old_p else "")
        card_txt = card.get_text(" ", strip=True).casefold()
        in_stock = price is not None and "out of stock" not in card_txt and "upcoming" not in card_txt
        if price and in_stock:
            out.append(PriceListing("TechLand BD", title, price, reg_price, True, href))
        if len(out) >= 5:
            break
    return out


def fetch_bangladesh_prices(query: str, retailers: list[str] | None = None) -> tuple[list[PriceListing], list[str]]:
    """Query Bangladeshi tech retailers and return available PriceListings + any failed retailer names."""
    fetchers = {
        "startech": ("Star Tech", fetch_startech),
        "ryans": ("Ryans", fetch_ryans),
        "techland": ("TechLand BD", fetch_techland),
    }
    chosen = retailers or ["startech", "ryans", "techland"]
    results: list[PriceListing] = []
    errors: list[str] = []
    for key in chosen:
        if key not in fetchers:
            continue
        label, fn = fetchers[key]
        try:
            results.extend(fn(query))
        except Exception:
            errors.append(label)
    return results, errors


def fetch_usd_to_bdt(timeout: float = 5.0) -> float | None:
    """Retrieve current USD to BDT exchange rate from open.er-api.com."""
    try:
        resp = requests.get("https://open.er-api.com/v6/latest/USD", timeout=timeout)
        resp.raise_for_status()
        data = json.loads(resp.text)
        rate = data.get("rates", {}).get("BDT")
        return round(float(rate), 2) if rate else None
    except Exception:
        return None
