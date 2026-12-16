"""Collect data-quality findings in a JSON-serialisable form."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd


@dataclass
class IssueCollector:
    issues: list[dict[str, Any]] = field(default_factory=list)

    def add(self, issue_type: str, customer_id: Any = None, field_name: str | None = None,
        source_value: Any = None, other_value: Any = None, **details: Any, ) -> None:
        self.issues.append(
            {
                "issue_type": issue_type,
                "customer_id": None if customer_id is None else str(customer_id),
                "field_name": field_name,
                "source_value": None if source_value is None else str(source_value),
                "other_value": None if other_value is None else str(other_value),
                "details": {k: _plain(v) for k, v in details.items()},
            }
        )

    def frame(self) -> pd.DataFrame:
        if not self.issues:
            return pd.DataFrame(
                columns=["issue_type", "customer_id", "field_name", "source_value", "other_value", "details",]
            )
        return pd.DataFrame(self.issues)

    def summary(self) -> dict[str, int]:
        df = self.frame()
        if df.empty:
            return {}
        return df["issue_type"].value_counts().sort_index().to_dict()


def _plain(value: Any) -> Any:
    """Convert numpy/pandas scalars so psycopg2/JSON can serialise them."""
    if value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            return str(value)
    return str(value)
