"""Use exact text affinity for SQLite paper valuation amounts."""

import hashlib
import json
from decimal import Decimal, InvalidOperation, localcontext

from alembic import op
import sqlalchemy as sa


revision = "0045_exact_paper_valuation"
down_revision = "0044_ind_l2_books"
branch_labels = None
depends_on = None


def _canonical_amount(value: object, field: str) -> str:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise RuntimeError(
            f"Cannot migrate paper valuation snapshot: invalid {field}"
        ) from exc
    if not amount.is_finite():
        raise RuntimeError(
            f"Cannot migrate paper valuation snapshot: non-finite {field}"
        )
    text_value = format(amount, "f")
    if "." in text_value:
        text_value = text_value.rstrip("0").rstrip(".")
    return text_value or "0"


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        # PostgreSQL keeps native NUMERIC(38,18), which is exact decimal storage.
        return

    with op.batch_alter_table(
        "paper_portfolio_valuation_snapshots", recreate="always"
    ) as batch_op:
        batch_op.drop_constraint(
            "ck_paper_portfolio_valuation_equity_balance", type_="check"
        )
        batch_op.drop_constraint(
            "ck_paper_portfolio_valuation_nonnegative_values", type_="check"
        )
        for column in ("equity", "cash_balance", "market_value", "unrealized_pnl"):
            batch_op.alter_column(
                column,
                existing_type=sa.Numeric(38, 18),
                type_=sa.String(80),
                existing_nullable=False,
            )
        batch_op.create_check_constraint(
            "ck_paper_portfolio_valuation_nonnegative_values",
            "CAST(equity AS NUMERIC) >= 0 "
            "AND CAST(cash_balance AS NUMERIC) >= 0 "
            "AND CAST(market_value AS NUMERIC) >= 0",
        )

    # SQLite's old NUMERIC affinity may already have converted values through
    # binary float. The append-only payload retains the original canonical
    # decimal strings; verify its digest before using it to repair the index columns.
    rows = bind.execute(
        sa.text(
            "SELECT id, payload, payload_hash "
            "FROM paper_portfolio_valuation_snapshots ORDER BY id"
        )
    ).mappings().all()
    for row in rows:
        payload = row["payload"]
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except json.JSONDecodeError as exc:
                raise RuntimeError(
                    "Cannot migrate paper valuation snapshot: malformed payload"
                ) from exc
        if not isinstance(payload, dict):
            raise RuntimeError(
                "Cannot migrate paper valuation snapshot: missing canonical payload"
            )
        canonical = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), allow_nan=False
        )
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if digest != row["payload_hash"]:
            raise RuntimeError(
                "Cannot migrate paper valuation snapshot: payload hash mismatch"
            )
        amounts = {
            field: _canonical_amount(payload.get(field), field)
            for field in ("equity", "cash_balance", "market_value", "unrealized_pnl")
        }
        if any(
            Decimal(amounts[field]) < 0
            for field in ("equity", "cash_balance", "market_value")
        ):
            raise RuntimeError(
                "Cannot migrate paper valuation snapshot: negative amount"
            )
        with localcontext() as accounting_context:
            accounting_context.prec = 80
            if Decimal(amounts["equity"]) != (
                Decimal(amounts["cash_balance"]) + Decimal(amounts["market_value"])
            ):
                raise RuntimeError(
                    "Cannot migrate paper valuation snapshot: inconsistent accounting totals"
                )
        bind.execute(
            sa.text(
                "UPDATE paper_portfolio_valuation_snapshots "
                "SET equity=:equity, cash_balance=:cash_balance, "
                "market_value=:market_value, unrealized_pnl=:unrealized_pnl "
                "WHERE id=:id"
            ),
            {"id": row["id"], **amounts},
        )


def downgrade() -> None:
    raise RuntimeError(
        "Downgrade is intentionally unsupported: SQLite NUMERIC affinity would "
        "reintroduce binary-float precision loss in paper valuation history."
    )
