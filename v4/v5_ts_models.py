# ============================================================
# Cell: Time Series Models for Stage-2 Regression
# Moving Average & Prophet — autoregressive on past days_to_section
# ============================================================

import pandas as pd
import numpy as np
from sklearn.metrics import mean_absolute_error, mean_squared_error, mean_absolute_percentage_error

# ============================================================
# 1. Moving Average Model
# ============================================================

class MovingAverageRegressor:
    """Simple moving average of past days_to_section values per stock.
       If a stock has no past dividend records, returns -1."""
    
    def __init__(self, window=None):
        """
        window: int or None
            Number of past periods to average. None = all available history.
        """
        self.window = window
        self.history_ = None  # dict: stock_code -> list of past dts values
    
    def fit(self, df_train):
        """Build history from training data.
           df_train must have columns: stock_code, time_section, days_to_section, labels_01
        """
        self.history_ = {}
        pos = df_train[df_train['labels_01'] == 1]
        for code, grp in pos.groupby('stock_code'):
            vals = grp.sort_values('time_section')['days_to_section'].values
            if self.window is not None:
                vals = vals[-self.window:]
            self.history_[code] = list(vals)
        return self
    
    def predict(self, df_pred):
        """Predict days_to_section for each row in df_pred.
           df_pred must have stock_code column.
        """
        preds = np.full(len(df_pred), -1.0, dtype=np.float64)
        for i, (_, row) in enumerate(df_pred.iterrows()):
            code = row['stock_code']
            if code in self.history_ and len(self.history_[code]) > 0:
                preds[i] = np.mean(self.history_[code])
        return preds
    
    def __repr__(self):
        return f"MovingAverageRegressor(window={self.window})"


# ============================================================
# 2. Prophet Model
# ============================================================

class ProphetRegressor:
    """Prophet time-series model per stock. Uses past days_to_section
       to forecast the next value. If a stock has insufficient history
       (< 3 observations) or no past dividends, returns -1."""
    
    def __init__(self, min_history=3, **prophet_kwargs):
        """
        min_history: minimum past observations required to fit Prophet
        prophet_kwargs: passed to Prophet() constructor
        """
        self.min_history = min_history
        self.prophet_kwargs = prophet_kwargs
        self.models_ = {}  # stock_code -> fitted Prophet model
        self.last_ds_ = {} # stock_code -> last ds value for forecasting
    
    def fit(self, df_train):
        """Fit one Prophet model per stock using its historical dts series.
           df_train must have: stock_code, time_section, days_to_section, labels_01
        """
        from prophet import Prophet
        
        self.models_ = {}
        self.last_ds_ = {}
        
        pos = df_train[df_train['labels_01'] == 1].copy()
        # time_section is year int; create a datetime: year-06-30 as midpoint
        pos['ds'] = pd.to_datetime(pos['time_section'].astype(int).astype(str) + '-12-31')
        pos['y'] = pos['days_to_section']
        
        for code, grp in pos.groupby('stock_code'):
            grp = grp.sort_values('ds')
            if len(grp) < self.min_history:
                continue
            try:
                m = Prophet(**self.prophet_kwargs)
                m.fit(grp[['ds', 'y']])
                self.models_[code] = m
                self.last_ds_[code] = grp['ds'].max()
            except Exception:
                continue
        return self
    
    def predict(self, df_pred):
        """Predict days_to_section for each row."""
        preds = np.full(len(df_pred), -1.0, dtype=np.float64)
        
        for i, (_, row) in enumerate(df_pred.iterrows()):
            code = row['stock_code']
            if code not in self.models_:
                continue
            
            # Create future dataframe: predict 1 period ahead from last known ds
            # time_section is year int for prediction
            ts_val = int(row['time_section'])
            future_ds = pd.to_datetime(str(ts_val) + '-12-31')
            
            # Only forecast 1 step from the last training point
            last_ds = self.last_ds_[code]
            periods = int((future_ds - last_ds).days)
            if periods <= 0:
                periods = 365  # fallback to 1 year
            
            future = self.models_[code].make_future_dataframe(
                periods=1, freq='YS'  # year start frequency
            )
            forecast = self.models_[code].predict(future)
            # Take the last prediction
            preds[i] = forecast['yhat'].iloc[-1]
        
        return preds
    
    def __repr__(self):
        return f"ProphetRegressor(min_history={self.min_history})"


# ============================================================
# 3. Cross Validation for Time Series (pure autoregressive) Models
# ============================================================

def cross_validation_ts(model, model_name, df, val_period, test_period,
                         thres=0.5, nval=4, ntest=8, verbose=True):
    """
    Cross validation for pure autoregressive time-series models (MA, Prophet).
    These models ONLY use past days_to_section — no feature columns needed.
    Classifier probabilities (fusion_prob) must already be in df.

    Parameters
    ----------
    model : regressor object with .fit(df_train) and .predict(df_pred)
    model_name : str
    df : pd.DataFrame
        Must contain: stock_code, time_section, days_to_section, labels_01, fusion_prob
    val_period : list of int (years)
    test_period : list of int (years)
    thres : float — probability threshold to classify as positive
    nval : int — training window size for validation (years)
    ntest : int — training window size for test (years)
    verbose : bool

    Returns
    -------
    val_metrics : pd.DataFrame
    test_metrics : pd.DataFrame
    val_pred : pd.DataFrame
    test_pred : pd.DataFrame
    """
    df = df.copy()
    val_metrics = []
    test_metrics = []
    val_pred, test_pred = [], []

    if verbose:
        print(f"Cross Validation (TS) for {model_name}")

    # ---------- Validation Loop ----------
    for val_time in val_period:
        df_train = df.loc[df['time_section'].between(val_time - nval, val_time - 1)]
        df_val = df.loc[df['time_section'] == val_time].copy()
        df_pred = df_val[['stock_code', 'time_section', 'days_to_section', 'labels_01']].copy()
        
        # Classify using pre-computed fusion_prob
        val_cls_pred = np.where(df_val['fusion_prob'] >= thres, 1, 0)
        df_pred[f'{model_name}_cls_prob'] = df_val['fusion_prob'].values
        df_pred[f'{model_name}_cls_pred'] = val_cls_pred
        df_pred[f'{model_name}_reg_pred'] = -1.0
        
        # Fit time-series model on training data
        model.fit(df_train)
        
        # Predict all
        reg_y_pred = model.predict(df_val)
        
        # Only keep predictions for samples classified as positive
        df_pred[f'{model_name}_reg_pred'] = reg_y_pred
        df_pred.loc[df_pred[f'{model_name}_cls_pred'] == 0, f'{model_name}_reg_pred'] = -1.0
        
        # Metrics
        mae = mean_absolute_error(df_val['days_to_section'], df_pred[f'{model_name}_reg_pred'])
        mse = mean_squared_error(df_val['days_to_section'], df_pred[f'{model_name}_reg_pred'])
        mape = mean_absolute_percentage_error(df_val['days_to_section'], df_pred[f'{model_name}_reg_pred'])
        pos_mask = df_val['labels_01'] == 1
        pos_mape = mean_absolute_percentage_error(
            df_val.loc[pos_mask, 'days_to_section'],
            df_pred.loc[pos_mask, f'{model_name}_reg_pred']
        ) if pos_mask.sum() > 0 else np.nan
        
        if verbose:
            print(f"  Val Year {val_time}: MAE={mae:.2f}, MSE={mse:.2f}, MAPE={mape:.4f}, POS_MAPE={pos_mape:.4f}")
        
        val_metrics.append([model_name, val_time, mae, mse, mape, pos_mape])
        val_pred.append(df_pred)

    val_metrics = pd.DataFrame(val_metrics, columns=['model', 'val_year', 'MAE', 'MSE', 'MAPE', 'POS_MAPE'])
    val_pred = pd.concat(val_pred, ignore_index=True)

    if not verbose:
        return val_metrics

    # ---------- Test Loop ----------
    for test_time in test_period:
        df_train = df.loc[df['time_section'].between(test_time - ntest, test_time - 1)]
        df_test = df.loc[df['time_section'] == test_time].copy()
        df_pred = df_test[['stock_code', 'time_section', 'days_to_section', 'labels_01']].copy()
        
        test_cls_pred = np.where(df_test['fusion_prob'] >= thres, 1, 0)
        df_pred[f'{model_name}_cls_prob'] = df_test['fusion_prob'].values
        df_pred[f'{model_name}_cls_pred'] = test_cls_pred
        df_pred[f'{model_name}_reg_pred'] = -1.0
        
        model.fit(df_train)
        reg_y_pred = model.predict(df_test)
        
        df_pred[f'{model_name}_reg_pred'] = reg_y_pred
        df_pred.loc[df_pred[f'{model_name}_cls_pred'] == 0, f'{model_name}_reg_pred'] = -1.0
        
        mae = mean_absolute_error(df_test['days_to_section'], df_pred[f'{model_name}_reg_pred'])
        mse = mean_squared_error(df_test['days_to_section'], df_pred[f'{model_name}_reg_pred'])
        mape = mean_absolute_percentage_error(df_test['days_to_section'], df_pred[f'{model_name}_reg_pred'])
        pos_mask = df_test['labels_01'] == 1
        pos_mape = mean_absolute_percentage_error(
            df_test.loc[pos_mask, 'days_to_section'],
            df_pred.loc[pos_mask, f'{model_name}_reg_pred']
        ) if pos_mask.sum() > 0 else np.nan
        
        if verbose:
            print(f"  Test Year {test_time}: MAE={mae:.2f}, MSE={mse:.2f}, MAPE={mape:.4f}, POS_MAPE={pos_mape:.4f}")
        
        test_metrics.append([model_name, test_time, mae, mse, mape, pos_mape])
        test_pred.append(df_pred)

    test_metrics = pd.DataFrame(test_metrics, columns=['model', 'test_year', 'MAE', 'MSE', 'MAPE', 'POS_MAPE'])
    test_pred = pd.concat(test_pred, ignore_index=True)

    return val_metrics, test_metrics, val_pred, test_pred


# ============================================================
# 4. Usage Examples
# ============================================================

# --- Moving Average ---
# ma = MovingAverageRegressor(window=3)   # average of last 3 dividends
# ma_val, ma_test, ma_vp, ma_tp = cross_validation_ts(
#     ma, "MA_3", df,
#     val_period=[2018, 2019, 2020, 2021, 2022],
#     test_period=[2023, 2024],
#     thres=0.5
# )

# --- Prophet ---
# prophet = ProphetRegressor(min_history=3)
# pr_val, pr_test, pr_vp, pr_tp = cross_validation_ts(
#     prophet, "Prophet", df,
#     val_period=[2018, 2019, 2020, 2021, 2022],
#     test_period=[2023, 2024],
#     thres=0.5
# )
