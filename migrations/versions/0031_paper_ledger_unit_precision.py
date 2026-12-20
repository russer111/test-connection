"""Store paper fill units as exact decimal text without changing quote-cash precision."""

from decimal import Decimal, InvalidOperation, localcontext

from alembic import op
import sqlalchemy as sa

revision = "0031_paper_ledger_unit_precision"
down_revision = "0030_single_use_paper_risk_auth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("paper_positions") as batch_op:
        batch_op.alter_column(
            "quantity",
            existing_type=sa.Numeric(28, 10),
            type_=sa.String(80),
            existing_nullable=False,
            postgresql_using="quantity::text",
        )
        batch_op.alter_column(
            "average_cost",
            existing_type=sa.Numeric(28, 10),
            type_=sa.String(80),
            existing_nullable=False,
            postgresql_using="average_cost::text",
        )
    with op.batch_alter_table("paper_ledger_events") as batch_op:
        batch_op.alter_column(
            "quantity",
            existing_type=sa.Numeric(28, 10),
            type_=sa.String(80),
            existing_nullable=True,
            postgresql_using="quantity::text",
        )
        batch_op.alter_column(
            "price",
            existing_type=sa.Numeric(28, 10),
            type_=sa.String(80),
            existing_nullable=True,
            postgresql_using="price::text",
        )


def downgrade() -> None:
    bind = op.get_bind()
    quantum = Decimal("0.0000000001")
    for table, column in (
        ("paper_positions", "quantity"),
        ("paper_positions", "average_cost"),
        ("paper_ledger_events", "quantity"),
        ("paper_ledger_events", "price"),
    ):
        values = bind.execute(
            sa.text(f"SELECT {column} FROM {table} WHERE {column} IS NOT NULL")
        ).scalars()
        for value in values:
            amount = Decimal(str(value))
            with localcontext() as context:
                context.prec = 80
                try:
                    rounded = amount.quantize(quantum)
                except InvalidOperation as exc:
                    raise RuntimeError(
                        "Cannot downgrade paper ledger precision: "
                        f"{table}.{column} exceeds the legacy decimal range"
                    ) from exc
            if amount.adjusted() > 17 or amount != rounded:
                raise RuntimeError(
                    "Cannot downgrade paper ledger precision: "
                    f"{table}.{column} contains values with more than 10 decimals"
                )
    with op.batch_alter_table("paper_ledger_events") as batch_op:
        batch_op.alter_column(
            "quantity",
            existing_type=sa.String(80),
            type_=sa.Numeric(28, 10),
            existing_nullable=True,
            postgresql_using="quantity::numeric(28,10)",
        )
        batch_op.alter_column(
            "price",
            existing_type=sa.String(80),
            type_=sa.Numeric(28, 10),
            existing_nullable=True,
            postgresql_using="price::numeric(28,10)",
        )
    with op.batch_alter_table("paper_positions") as batch_op:
        batch_op.alter_column(
            "quantity",
            existing_type=sa.String(80),
            type_=sa.Numeric(28, 10),
            existing_nullable=False,
            postgresql_using="quantity::numeric(28,10)",
        )
        batch_op.alter_column(
            "average_cost",
            existing_type=sa.String(80),
            type_=sa.Numeric(28, 10),
            existing_nullable=False,
            postgresql_using="average_cost::numeric(28,10)",
        )
