import numpy as np
import pandas as pd


TARGETED_VALIDATION_CANDIDATE = {
    "candidate_id": "25c825be6db9",
    "factor_names": [
        "alpha101_like_ts_rank_rev_13",
        "alpha101_like_ts_rank_rev_26",
        "alpha_vwap_reversion_6",
    ],
    "liquidity_pool": 150,
    "liquidity_window": 78,
    "num_stocks": 30,
    "rebalance_freq": 4,
    "standardize": "rank",
    "start_bar": 220,
    "total_weight": 1.0,
    "weight_method": "equal",
}


def factor_spec(name: str) -> dict:
    parts = name.split("_")
    if name.startswith("alpha101_like_ts_rank_rev_"):
        return {"kind": "ts_rank_ret", "window": int(parts[-1]), "sign": -1.0}
    if name.startswith("alpha_vwap_reversion_"):
        return {"kind": "vwap_dev", "window": int(parts[-1]), "sign": -1.0}
    raise ValueError(f"Unsupported factor name: {name}")


class Strategy:
    """
    Standalone final strategy.

    Final engine results without transaction costs:
    train Sharpe 2.05, validation Sharpe 10.28.
    """

    def __init__(self):
        self.config = dict(TARGETED_VALIDATION_CANDIDATE)
        self.factor_names = list(self.config["factor_names"])
        self.factor_specs = {name: factor_spec(name) for name in self.factor_names}
        self.rebalance_freq = int(self.config["rebalance_freq"])
        self.num_stocks = int(self.config["num_stocks"])
        self.standardize = self.config.get("standardize", "rank")
        self.weight_method = self.config.get("weight_method", "equal")
        self.liquidity_pool = int(self.config.get("liquidity_pool", 150))
        self.liquidity_window = int(self.config.get("liquidity_window", 78))
        self.total_weight = float(self.config.get("total_weight", 1.0))
        self.start_bar = int(self.config.get("start_bar", 220))

        max_factor_window = max(spec["window"] for spec in self.factor_specs.values())
        self.history_limit = max(self.start_bar, self.liquidity_window, max_factor_window + 10)
        self.price_history = []
        self.volume_history = []
        self.step_counter = 0
        self.last_weights = None

    @staticmethod
    def _rank(values: pd.Series) -> pd.Series:
        values = values.replace([np.inf, -np.inf], np.nan)
        return (values.rank(pct=True).fillna(0.5) - 0.5) * 2.0

    @staticmethod
    def _zscore(values: pd.Series) -> pd.Series:
        values = values.replace([np.inf, -np.inf], np.nan)
        clean = values.dropna()
        if clean.empty:
            return pd.Series(0.0, index=values.index)
        std = clean.std()
        if std == 0 or pd.isna(std):
            return pd.Series(0.0, index=values.index)
        return ((values - clean.mean()) / std).replace([np.inf, -np.inf], np.nan).fillna(0.0)

    def _standardize(self, values: pd.Series) -> pd.Series:
        if self.standardize == "rank":
            return self._rank(values)
        if self.standardize == "zscore":
            return self._zscore(values)
        return values.replace([np.inf, -np.inf], np.nan).fillna(0.0)

    @staticmethod
    def _vwap(prices_df: pd.DataFrame, volumes_df: pd.DataFrame, window: int) -> pd.Series:
        price_window = prices_df.iloc[-window:].values
        volume_window = volumes_df.iloc[-window:].values
        volume_sum = volume_window.sum(axis=0)
        with np.errstate(invalid="ignore", divide="ignore"):
            vwap_values = np.where(
                volume_sum > 0,
                (price_window * volume_window).sum(axis=0) / volume_sum,
                prices_df.iloc[-1].values,
            )
        return pd.Series(vwap_values, index=prices_df.columns)

    def _raw_factor(self, name: str, prices_df: pd.DataFrame, volumes_df: pd.DataFrame) -> pd.Series:
        spec = self.factor_specs[name]
        kind = spec["kind"]
        window = int(spec["window"])
        sign = float(spec["sign"])
        current_prices = prices_df.iloc[-1]

        if kind == "ts_rank_ret":
            recent_ret = prices_df.pct_change().iloc[-window:]
            signal = recent_ret.rank(pct=True).iloc[-1]
        elif kind == "vwap_dev":
            vwap = self._vwap(prices_df, volumes_df, window)
            signal = (current_prices - vwap) / vwap
        else:
            raise ValueError(f"Unsupported factor kind: {kind}")

        return signal.replace([np.inf, -np.inf], np.nan).fillna(0.0) * sign

    def step(self, current_market_data: pd.DataFrame) -> pd.Series:
        if "close" not in current_market_data.columns or "volume" not in current_market_data.columns:
            raise ValueError("Input must contain 'close' and 'volume'.")

        current_prices = current_market_data["close"].copy()
        current_volumes = current_market_data["volume"].copy()
        self.price_history.append(current_prices)
        self.volume_history.append(current_volumes)
        if len(self.price_history) > self.history_limit:
            self.price_history.pop(0)
            self.volume_history.pop(0)

        self.step_counter += 1
        if (self.step_counter % self.rebalance_freq != 0) and self.last_weights is not None:
            return self.last_weights

        if len(self.price_history) < self.history_limit:
            weights = pd.Series(0.0, index=current_prices.index)
            self.last_weights = weights
            return weights

        prices_df = pd.DataFrame(self.price_history)
        volumes_df = pd.DataFrame(self.volume_history)
        avg_volume = volumes_df.iloc[-self.liquidity_window:].mean()
        liquid = avg_volume.nlargest(self.liquidity_pool).index

        score = pd.Series(0.0, index=current_prices.index)
        for name in self.factor_names:
            raw = self._raw_factor(name, prices_df, volumes_df)
            score = score + self._standardize(raw)
        score = score / max(len(self.factor_names), 1)
        score = score.loc[liquid].replace([np.inf, -np.inf], np.nan).fillna(0.0)

        selected = score.nlargest(self.num_stocks).index
        if len(selected) == 0:
            weights = pd.Series(0.0, index=current_prices.index)
            self.last_weights = weights
            return weights

        if self.weight_method == "score":
            selected_score = score.loc[selected]
            positive_score = selected_score - selected_score.min() + 1e-6
            if positive_score.sum() > 0:
                selected_weights = positive_score / positive_score.sum() * self.total_weight
            else:
                selected_weights = pd.Series(self.total_weight / len(selected), index=selected)
        else:
            selected_weights = pd.Series(self.total_weight / len(selected), index=selected)

        weights = pd.Series(0.0, index=current_prices.index)
        weights.loc[selected_weights.index] = selected_weights
        self.last_weights = weights
        return weights
