"""Daily sales forecasting (M13): XGBoost over confirmed orders, checked against naive baselines.

One global model per business predicts daily units per product group (a model without its
size) for h = 1..14 days. A model is used only after a rolling-origin backtest shows MASE < 1
and a lower MASE than both the naive and the seasonal-naive (m = 7) forecasts.
"""
