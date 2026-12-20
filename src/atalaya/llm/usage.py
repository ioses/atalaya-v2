"""Coste estimado de las llamadas (T027, research.md §10).

Los precios vienen de `config/model_prices.toml`. Un modelo sin precio tiene coste desconocido
(`None`): nunca se inventa un precio.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from atalaya.config import CONFIG_DIR

MILLION = Decimal(1_000_000)
COST_QUANTUM = Decimal("0.0001")


@dataclass(frozen=True)
class ModelPrice:
    input_per_mtok: Decimal
    output_per_mtok: Decimal


@dataclass(frozen=True)
class PriceTable:
    prices: dict[str, ModelPrice]

    @classmethod
    def from_file(cls, path: Path | None = None) -> PriceTable:
        with (path or CONFIG_DIR / "model_prices.toml").open("rb") as fh:
            data = tomllib.load(fh, parse_float=Decimal)
        return cls(
            {
                name: ModelPrice(
                    Decimal(entry["input_per_mtok"]), Decimal(entry["output_per_mtok"])
                )
                for name, entry in data.get("models", {}).items()
            }
        )

    def estimate(self, model: str, input_tokens: int, output_tokens: int) -> Decimal | None:
        price = self.prices.get(model)
        if price is None:
            return None
        cost = (
            Decimal(input_tokens) * price.input_per_mtok
            + Decimal(output_tokens) * price.output_per_mtok
        ) / MILLION
        return cost.quantize(COST_QUANTUM, rounding=ROUND_HALF_UP)
