#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["yfinance>=0.2.54"]
# ///
"""Persistent INR portfolio management for indian-stock-analysis."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import yfinance as yf

Exchange = Literal["NSE", "BSE"]


def normalize_ticker(symbol: str, exchange: Exchange = "NSE") -> str:
    ticker = symbol.strip().upper()
    if not ticker or any(char.isspace() for char in ticker):
        raise ValueError(f"Ticker must be one symbol, got {symbol!r}")
    if ticker.startswith("^") or ticker.endswith((".NS", ".BO")):
        return ticker
    if re.search(r"\.[A-Z]{1,4}$", ticker):
        return ticker
    return f"{ticker}.{'NS' if exchange == 'NSE' else 'BO'}"


def state_path() -> Path:
    override = os.environ.get("INDIAN_STOCK_ANALYSIS_STATE_DIR")
    if override:
        root = Path(override).expanduser()
    else:
        xdg_state = os.environ.get("XDG_STATE_HOME")
        root = (
            Path(xdg_state).expanduser() / "indian-stock-analysis"
            if xdg_state
            else Path.home() / ".local" / "state" / "indian-stock-analysis"
        )
    root.mkdir(parents=True, exist_ok=True)
    return root / "portfolios.json"


def finite_number(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def current_quote(ticker: str) -> tuple[float | None, str | None]:
    stock = yf.Ticker(ticker)
    info = stock.info or {}
    price = finite_number(info.get("regularMarketPrice") or info.get("currentPrice"))
    if price is None:
        history = stock.history(period="5d", auto_adjust=False)
        if history is not None and not history.empty:
            price = finite_number(history["Close"].dropna().iloc[-1])
    return price, info.get("currency")


def format_inr(value: float) -> str:
    sign = "-" if value < 0 else ""
    whole, decimal = f"{abs(value):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups: list[str] = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return f"{sign}₹{whole}.{decimal}"


@dataclass
class Asset:
    ticker: str
    quantity: float
    cost_basis: float
    added_at: str


@dataclass
class Portfolio:
    name: str
    created_at: str
    updated_at: str
    assets: list[Asset]


class PortfolioStore:
    def __init__(self, path: Path | None = None):
        self.path = path or state_path()
        self._data: dict[str, Any] | None = None

    def _load(self) -> dict[str, Any]:
        if self._data is not None:
            return self._data
        if not self.path.exists():
            self._data = {"version": 1, "currency": "INR", "portfolios": {}}
            return self._data
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                raw = json.load(handle)
            if not isinstance(raw, dict) or not isinstance(raw.get("portfolios"), dict):
                raise ValueError("Invalid portfolio file schema")
            self._data = raw
            return raw
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            raise ValueError(
                f"Cannot read portfolio data at {self.path}: {exc}"
            ) from exc

    def _save(self) -> None:
        if self._data is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        try:
            with temporary.open("w", encoding="utf-8") as handle:
                json.dump(self._data, handle, indent=2, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.path)
        finally:
            if temporary.exists():
                temporary.unlink()

    @staticmethod
    def _key(name: str) -> str:
        normalized = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
        if not normalized:
            raise ValueError("Portfolio name cannot be empty")
        return normalized

    def list_portfolios(self) -> list[str]:
        return [item["name"] for item in self._load()["portfolios"].values()]

    def get_default_name(self) -> str | None:
        names = self.list_portfolios()
        return names[0] if names else None

    def get_portfolio(self, name: str) -> Portfolio | None:
        item = self._load()["portfolios"].get(self._key(name))
        if item is None:
            return None
        return Portfolio(
            name=item["name"],
            created_at=item["created_at"],
            updated_at=item["updated_at"],
            assets=[Asset(**asset) for asset in item.get("assets", [])],
        )

    def create(self, name: str) -> Portfolio:
        data = self._load()
        key = self._key(name)
        if key in data["portfolios"]:
            raise ValueError(f"Portfolio {name!r} already exists")
        now = datetime.now(timezone.utc).isoformat()
        item = {
            "name": name.strip(),
            "created_at": now,
            "updated_at": now,
            "assets": [],
        }
        data["portfolios"][key] = item
        self._save()
        return Portfolio(item["name"], now, now, [])

    def delete(self, name: str) -> bool:
        data = self._load()
        removed = data["portfolios"].pop(self._key(name), None)
        if removed is None:
            return False
        self._save()
        return True

    def rename(self, old_name: str, new_name: str) -> bool:
        data = self._load()
        old_key = self._key(old_name)
        new_key = self._key(new_name)
        if old_key not in data["portfolios"]:
            return False
        if new_key in data["portfolios"] and new_key != old_key:
            raise ValueError(f"Portfolio {new_name!r} already exists")
        item = data["portfolios"].pop(old_key)
        item["name"] = new_name.strip()
        item["updated_at"] = datetime.now(timezone.utc).isoformat()
        data["portfolios"][new_key] = item
        self._save()
        return True

    def add(self, name: str, ticker: str, quantity: float, cost_basis: float) -> Asset:
        if quantity <= 0 or cost_basis < 0:
            raise ValueError(
                "Quantity must be positive and cost basis cannot be negative"
            )
        data = self._load()
        key = self._key(name)
        if key not in data["portfolios"]:
            raise ValueError(f"Portfolio {name!r} not found")
        item = data["portfolios"][key]
        if any(asset["ticker"] == ticker for asset in item["assets"]):
            raise ValueError(f"{ticker} is already present; use update")
        try:
            price, currency = current_quote(ticker)
        except Exception as exc:
            raise ValueError(f"Could not validate {ticker}: {exc}") from exc
        if price is None:
            raise ValueError(f"Could not validate {ticker}")
        if currency and currency != "INR":
            raise ValueError(f"{ticker} reports currency {currency}, not INR")
        now = datetime.now(timezone.utc).isoformat()
        raw = {
            "ticker": ticker,
            "quantity": quantity,
            "cost_basis": cost_basis,
            "added_at": now,
        }
        item["assets"].append(raw)
        item["updated_at"] = now
        self._save()
        return Asset(**raw)

    def update(
        self, name: str, ticker: str, quantity: float | None, cost_basis: float | None
    ) -> Asset | None:
        if quantity is not None and quantity <= 0:
            raise ValueError("Quantity must be positive")
        if cost_basis is not None and cost_basis < 0:
            raise ValueError("Cost basis cannot be negative")
        data = self._load()
        item = data["portfolios"].get(self._key(name))
        if item is None:
            return None
        for raw in item["assets"]:
            if raw["ticker"] == ticker:
                if quantity is not None:
                    raw["quantity"] = quantity
                if cost_basis is not None:
                    raw["cost_basis"] = cost_basis
                item["updated_at"] = datetime.now(timezone.utc).isoformat()
                self._save()
                return Asset(**raw)
        return None

    def remove(self, name: str, ticker: str) -> bool:
        data = self._load()
        item = data["portfolios"].get(self._key(name))
        if item is None:
            return False
        original = len(item["assets"])
        item["assets"] = [
            asset for asset in item["assets"] if asset["ticker"] != ticker
        ]
        if len(item["assets"]) == original:
            return False
        item["updated_at"] = datetime.now(timezone.utc).isoformat()
        self._save()
        return True


def resolve_name(store: PortfolioStore, requested: str | None) -> str:
    name = requested or store.get_default_name()
    if not name:
        raise ValueError("No portfolios found; create one first")
    return name


def show(portfolio: Portfolio) -> None:
    print(f"\nPORTFOLIO: {portfolio.name}")
    print(f"Updated: {portfolio.updated_at}")
    if not portfolio.assets:
        print("No holdings.")
        return
    total_cost = 0.0
    total_value = 0.0
    rows = []
    for asset in portfolio.assets:
        try:
            price, _ = current_quote(asset.ticker)
        except Exception:
            price = None
        cost = asset.quantity * asset.cost_basis
        value = asset.quantity * price if price is not None else None
        total_cost += cost
        if value is not None:
            total_value += value
        rows.append((asset, price, cost, value))
    print(
        f"{'Ticker':<18} {'Qty':>12} {'Avg cost':>16} "
        f"{'Price':>16} {'Value':>18} {'P&L':>18}"
    )
    for asset, price, cost, value in rows:
        price_text = format_inr(price) if price is not None else "unavailable"
        value_text = format_inr(value) if value is not None else "unavailable"
        pnl_text = format_inr(value - cost) if value is not None else "unavailable"
        print(
            f"{asset.ticker:<18} {asset.quantity:>12.4f} "
            f"{format_inr(asset.cost_basis):>16} {price_text:>16} "
            f"{value_text:>18} {pnl_text:>18}"
        )
    print(
        f"Cost: {format_inr(total_cost)} | Value: {format_inr(total_value)} | "
        f"P&L: {format_inr(total_value - total_cost)}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Manage INR portfolios of NSE/BSE equities"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="List portfolios")
    create = commands.add_parser("create", help="Create a portfolio")
    create.add_argument("name")
    delete = commands.add_parser("delete", help="Delete a portfolio")
    delete.add_argument("name")
    rename = commands.add_parser("rename", help="Rename a portfolio")
    rename.add_argument("old_name")
    rename.add_argument("new_name")
    show_parser = commands.add_parser("show", help="Show holdings and current P&L")
    show_parser.add_argument("--portfolio", "-p")

    for command in ("add", "update", "remove"):
        sub = commands.add_parser(command)
        sub.add_argument("ticker")
        sub.add_argument("--exchange", choices=["NSE", "BSE"], default="NSE")
        sub.add_argument("--portfolio", "-p")
        if command in {"add", "update"}:
            sub.add_argument("--quantity", "-q", type=float, required=command == "add")
            sub.add_argument("--cost", "-c", type=float, required=command == "add")

    args = parser.parse_args()
    store = PortfolioStore()
    try:
        if args.command == "create":
            portfolio = store.create(args.name)
            print(f"Created portfolio: {portfolio.name}")
        elif args.command == "list":
            names = store.list_portfolios()
            print("\n".join(names) if names else "No portfolios found.")
        elif args.command == "delete":
            if not store.delete(args.name):
                raise ValueError(f"Portfolio {args.name!r} not found")
            print(f"Deleted portfolio: {args.name}")
        elif args.command == "rename":
            if not store.rename(args.old_name, args.new_name):
                raise ValueError(f"Portfolio {args.old_name!r} not found")
            print(f"Renamed portfolio: {args.old_name} -> {args.new_name}")
        elif args.command == "show":
            name = resolve_name(store, args.portfolio)
            portfolio = store.get_portfolio(name)
            if portfolio is None:
                raise ValueError(f"Portfolio {name!r} not found")
            show(portfolio)
        else:
            name = resolve_name(store, args.portfolio)
            ticker = normalize_ticker(args.ticker, args.exchange)
            if args.command == "add":
                asset = store.add(name, ticker, args.quantity, args.cost)
                print(
                    f"Added {asset.ticker}: {asset.quantity} shares @ "
                    f"{format_inr(asset.cost_basis)}"
                )
            elif args.command == "update":
                if args.quantity is None and args.cost is None:
                    raise ValueError("Specify --quantity and/or --cost")
                asset = store.update(name, ticker, args.quantity, args.cost)
                if asset is None:
                    raise ValueError(f"{ticker} not found in {name!r}")
                print(
                    f"Updated {asset.ticker}: {asset.quantity} shares @ "
                    f"{format_inr(asset.cost_basis)}"
                )
            elif args.command == "remove":
                if not store.remove(name, ticker):
                    raise ValueError(f"{ticker} not found in {name!r}")
                print(f"Removed {ticker} from {name}")
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Unexpected error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
