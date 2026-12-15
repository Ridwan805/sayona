"""Finance & Price-Tracking Agent (Bangladesh / BDT default) with SQLite price history & alerts."""
from __future__ import annotations

import re
import sqlite3
import time

from agents.base_agent import AgentRequest, AgentResponse, BaseAgent
from tools import price_extractor


class FinanceAgent(BaseAgent):
    name = "finance_agent"
    display_name = "Finance & Price Tracker"
    status_label = "Checking Prices"
    description = "Fetches live Bangladeshi tech prices (Star Tech, Ryans, TechLand BD), USD-BDT rate, and price alerts."
    capabilities = ("product_price", "retailer_compare", "price_alerts", "usd_bdt_rate", "price_history")

    def __init__(self, db: sqlite3.Connection, model_manager=None):
        self.db = db
        self.model_manager = model_manager
        with self.db:
            self.db.execute(
                """
                CREATE TABLE IF NOT EXISTS price_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_query TEXT NOT NULL,
                    retailer TEXT NOT NULL,
                    title TEXT NOT NULL,
                    price_bdt INTEGER NOT NULL,
                    url TEXT NOT NULL,
                    checked_at REAL NOT NULL
                )
                """
            )
            self.db.execute(
                """
                CREATE TABLE IF NOT EXISTS price_alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_query TEXT NOT NULL,
                    target_bdt INTEGER NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at REAL NOT NULL
                )
                """
            )

    def can_handle(self, prompt: str, intent: str = "") -> bool:
        if intent in {"product_price", "exchange_rate", "price_alert"}:
            return True
        low = (prompt or "").casefold()
        return bool(re.search(
            r"\b(price of|ram price|ddr5|rtx 5070|compare.*prices|usd to bdt|dollar rate|"
            r"exchange rate|falls below|notify me when|track that|price increased)\b",
            low,
        ))

    def _record_listings(self, query: str, listings: list[price_extractor.PriceListing]) -> None:
        now = time.time()
        with self.db:
            for item in listings[:8]:
                self.db.execute(
                    "INSERT INTO price_history(product_query, retailer, title, price_bdt, url, checked_at) VALUES (?,?,?,?,?,?)",
                    (query.casefold(), item.retailer, item.title, item.price_bdt, item.url, now),
                )

    def handle(self, request: AgentRequest) -> AgentResponse:
        low = request.prompt.casefold()

        # 1. Exchange rate
        if "usd" in low or "dollar" in low or "exchange rate" in low:
            rate = price_extractor.fetch_usd_to_bdt()
            if rate is not None:
                return AgentResponse(
                    self.name,
                    f"1 USD is currently about ৳{rate:.2f} BDT.",
                    spoken_text=f"One US dollar is currently about {rate:.2f} taka.",
                    sources=[("ExchangeRate-API", "https://open.er-api.com/v6/latest/USD")],
                    data={"usd_bdt": rate},
                )
            return AgentResponse(self.name, "I couldn't verify the live USD to BDT exchange rate right now.", status="unavailable")

        # 2. Price alert creation
        if m_alert := re.search(r"(?:falls?\s+below|under|below)\s+(?:৳|tk\.?|bdt)?\s*(\d[\d,]*)", low):
            target_bdt = int(m_alert.group(1).replace(",", ""))
            prod = str(request.context.get("last_product") or request.params.get("product") or "").strip()
            if not prod:
                return AgentResponse(self.name, f"Which product should I track below ৳{target_bdt:,}?", needs_confirm=True)
            with self.db:
                self.db.execute(
                    "INSERT INTO price_alerts(product_query, target_bdt, created_at) VALUES (?,?,?)",
                    (prod.casefold(), target_bdt, time.time()),
                )
            return AgentResponse(
                self.name,
                f"Price alert set: I'll notify you when {prod} drops below ৳{target_bdt:,}.",
                spoken_text=f"Price alert set for {prod} below {target_bdt:,} taka.",
            )

        if "track that" in low:
            prod = str(request.context.get("last_product") or "").strip()
            if not prod:
                return AgentResponse(self.name, "Which product would you like me to track?")
            return AgentResponse(
                self.name,
                f"What target price in taka should I alert you at for {prod}?",
                spoken_text=f"What target price in taka should I set for {prod}?",
            )

        # 3. Extract clean product query
        prod_q = str(request.params.get("product") or "").strip()
        if not prod_q:
            prod_q = re.sub(
                r"^(?:what(?:'s| is| are)\s+(?:the\s+)?(?:current\s+)?(?:price\s+of\s+)?|compare\s+|how\s+much\s+(?:is|are)\s+)",
                "",
                request.prompt.strip(),
                flags=re.I,
            )
            prod_q = re.sub(r"\s+(?:between\s+star\s*tech.*|in\s+bangladesh|on\s+star\s*tech.*|at\s+ryans.*)$", "", prod_q, flags=re.I).strip(" .?!")
            # Handle follow-ups like "What about 32GB?"
            if re.match(r"^(?:what\s+about|how\s+about)\s+(\d+\s*gb.*)$", prod_q, re.I) and request.context.get("last_product"):
                cap = re.match(r"^(?:what\s+about|how\s+about)\s+(.+)$", prod_q, re.I).group(1)
                prev = str(request.context["last_product"])
                prod_q = re.sub(r"\b\d+\s*gb\b", cap, prev, flags=re.I) if re.search(r"\b\d+\s*gb\b", prev, re.I) else f"{cap} {prev}"

        # Historical price check
        if "increased" in low or "last week" in low or "price history" in low:
            rows = self.db.execute(
                "SELECT price_bdt, retailer, checked_at FROM price_history WHERE product_query LIKE ? ORDER BY checked_at ASC",
                (f"%{prod_q.casefold()}%",),
            ).fetchall()
            if len(rows) >= 2:
                first_p, last_p = rows[0][0], rows[-1][0]
                diff = last_p - first_p
                trend = f"increased by ৳{diff:,}" if diff > 0 else f"dropped by ৳{abs(diff):,}" if diff < 0 else "stayed the same"
                return AgentResponse(
                    self.name,
                    f"Tracked prices for {prod_q} {trend} (from ৳{first_p:,} to ৳{last_p:,}).",
                )
            return AgentResponse(self.name, f"I don't have enough saved price history for {prod_q} yet.")

        # 4. Live Bangladeshi retailer scrape
        retailers = None
        if "star tech" in low and "ryans" in low:
            retailers = ["startech", "ryans"]
        listings, errors = price_extractor.fetch_bangladesh_prices(prod_q, retailers=retailers)
        if not listings:
            return AgentResponse(
                self.name,
                f"I couldn't verify live available listings for {prod_q} right now.",
                status="unavailable",
                data={"product": prod_q, "errors": errors},
            )

        self._record_listings(prod_q, listings)
        prices = [x.price_bdt for x in listings]
        lo, hi = min(prices), max(prices)
        best = min(listings, key=lambda x: x.price_bdt)
        by_ret = {}
        for x in listings:
            if x.retailer not in by_ret or x.price_bdt < by_ret[x.retailer].price_bdt:
                by_ret[x.retailer] = x
        ret_summary = ", ".join(f"{r}: ৳{it.price_bdt:,}" for r, it in by_ret.items())
        display = f"{prod_q}: ৳{lo:,}–{hi:,} across {len(by_ret)} retailers ({ret_summary}). Lowest: {best.title} at {best.retailer}."
        spoken = f"Available {prod_q} in Bangladesh currently ranges from {lo:,} to {hi:,} taka. The lowest listing is {best.price_bdt:,} taka at {best.retailer}."
        sources = [(f"{it.retailer} — {it.title} (৳{it.price_bdt:,})", it.url) for it in listings[:5]]
        return AgentResponse(
            self.name,
            display,
            spoken_text=spoken,
            sources=sources,
            data={"product": prod_q, "min_bdt": lo, "max_bdt": hi},
        )
