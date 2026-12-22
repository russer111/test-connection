# Paper Ledger Accounting and Precision

## Status and safety boundary

This specification describes the paper-trading accounting model only. It does not enable exchange execution, wallet signing, withdrawals, or on-chain transactions. Live execution remains disabled and out of scope.

Paper balances are analytical records, not withdrawable asset amounts. In particular, the paper cash precision described here must not be interpreted as Bitcoin network or venue precision.

## Unit quantities and prices

New paper-ledger fills use accounting version 2. Asset quantities, fill prices, and position average cost are stored as canonical decimal text rather than SQLite floating-point values or fixed-scale database numerics. This avoids SQLite REAL conversion and preserves the exact decimal representation across SQLite and PostgreSQL.

The accepted unit-value range supports up to 18 fractional decimal places and up to 20 integer digits. Values are represented with Python Decimal arithmetic; calculations use a precision-80 local decimal context. Unit values are rounded to 18 fractional places with ROUND_HALF_EVEN where the accounting contract requires quantization.

## Cash and booked notional

Cash balances, initial cash, fees, cash deltas, and realized PnL remain fixed at 10 fractional decimal places in the paper ledger. This is an internal accounting scale, not a claim about exchange, token, or blockchain precision.

For a fill, quantity multiplied by price is calculated under precision 80 and the booked notional is quantized to 10 fractional places using ROUND_HALF_EVEN. A fill whose booked notional rounds to zero is rejected.

For buys, total booked cost is the rounded notional plus the fee. Position average cost is recalculated from the booked cost basis and rounded to 18 fractional places. For sells, booked cash proceeds are rounded notional less the fee. Realized PnL is derived from those same booked proceeds less the disposed quantity's cost basis, then rounded to 10 fractional places. This keeps cash movement and realized PnL internally consistent.

## Replay and reconciliation

Ledger events created under the earlier accounting contract are treated as accounting version 1. New fills explicitly record accounting_version 2. Reconciliation replays each event using the semantics of its recorded version; historical v1 records are not silently reinterpreted using v2 precision rules.

Version 2 reconciliation uses exact decimal values and the documented 18-place unit precision. Legacy v1 reconciliation retains its historical tolerance and arithmetic behavior.

## Migration and historical data

Migration 0031 changes paper-ledger unit quantity and price storage to exact decimal text. PostgreSQL casts are explicit. Downgrade is fail-closed: if stored values cannot fit the old Numeric(28,10) representation without loss, downgrade must fail rather than truncate or round them silently.

The existing USD paper-equity history and its schema remain unchanged. BTC-denominated portfolio valuation snapshots are stored separately and retain canonical decimal strings in their immutable payloads.

## Future execution boundary

Any separately approved future execution or withdrawal component must apply the specific asset, network, venue, and transaction precision rules at its own boundary. It must reject unsupported precision and dust amounts before execution. It must never reuse the paper ledger's 10-place cash scale as an on-chain BTC amount rule.

## Operational invariants

- Paper accounting remains isolated from live execution.
- Decimal arithmetic and explicit rounding modes are required for ledger calculations.
- Historical events retain their original accounting-version semantics.
- Snapshots and ledger evidence remain auditable and reproducible.
- Precision migrations must not silently destroy historical values.
