from decimal import Decimal

import pytest
from sqlalchemy.dialects import postgresql

from backend.app.db.repositories import customers, models
from backend.app.schemas.common import PredictionDomain


class FakeResult:
    def mappings(self):
        return self

    def all(self):
        return []

    def __iter__(self):
        return iter(())


class FakeSession:
    def __init__(self):
        self.statements = []

    def execute(self, statement):
        self.statements.append(statement)
        return FakeResult()

    def scalar(self, statement):
        self.statements.append(statement)
        return 0


def compile_statement(statement):
    return str(
        statement.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )


def test_customer_filters_and_sort_are_applied(monkeypatch):
    monkeypatch.setattr(customers, "count_query_rows", lambda _db, _query: 0)
    db = FakeSession()

    customers.list_customers(
        db,
        limit=50,
        offset=0,
        status=None,
        contract_type=None,
        risk_level=None,
        search=None,
        tenure_min=12,
        tenure_max=36,
        churn_probability_min=Decimal("0.2"),
        churn_probability_max=Decimal("0.8"),
        sort_by="churn_probability",
        sort_order="desc",
    )

    sql = compile_statement(db.statements[-1])
    assert "tenure_months >= 12" in sql
    assert "tenure_months <= 36" in sql
    assert "churn_probability >= 0.2" in sql
    assert "churn_probability <= 0.8" in sql
    assert "churn_probability DESC NULLS LAST" in sql


@pytest.mark.parametrize(
    ("domain", "expected_sort_column"),
    [
        (PredictionDomain.CUSTOMERS, "total_customers ASC"),
        (PredictionDomain.NETWORK, "total_fragments ASC"),
    ],
)
def test_prediction_run_filters_and_domain_sort(
    domain, expected_sort_column
):
    db = FakeSession()

    models.list_prediction_runs(
        db,
        domain,
        limit=50,
        offset=0,
        status="failed",
        model_version_id="version-1",
        sort_by="total_inputs",
        sort_order="asc",
    )

    sql = compile_statement(db.statements[-1])
    assert "status = 'failed'" in sql
    assert "model_version_id = 'version-1'" in sql
    assert expected_sort_column in sql
