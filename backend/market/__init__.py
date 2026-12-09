"""AURA Market & World Intelligence.

A research and decision-support subsystem: news discovery and verification, historical market data,
event-to-market analysis, backtested probabilistic forecasts with a permanent ledger, and
opportunity/risk screens. It never trades, never connects to a broker and never invents news or
numbers: anything it cannot source is reported as unknown.

Own SQLite file (market.db) so it stays independent of the core schema."""

DISCLAIMER = ("Informational research only, not investment advice or a recommendation to buy or sell. "
              "Forecasts are probabilistic estimates that can be wrong; check the backtest and the "
              "forecast ledger before relying on any of them.")
