"""
Market Regime Detector
Runs before every trading decision.
Classifies current market into one of four regimes:

TRENDING_UP   — price making higher highs, higher lows, strong ADX
TRENDING_DOWN — price making lower highs, lower lows, strong ADX
RANGING       — price bouncing between clear support/resistance
CHOPPY        — random, no clear direction, avoid standard signals

Returns:
{
    "regime": str,
    "adx": float,
    "trend_strength": str,
    "action": str ("PROCEED" | "PROCEED_CAUTIOUS" | "MEAN_REVERT_ONLY"),
    "confidence_modifier": int,
    "score": int
}
"""

import pandas as pd
import numpy as np


def _calculate_adx(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> float:
    """Calculate Average Directional Index (ADX)"""
    try:
        plus_dm = high.diff()
        minus_dm = low.diff().abs()
        plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0)
        minus_dm = minus_dm.where((minus_dm > plus_dm.abs()) & (minus_dm > 0), 0)

        tr1 = high - low
        tr2 = (high - close.shift()).abs()
        tr3 = (low - close.shift()).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

        atr = tr.rolling(period).mean()
        plus_di = 100 * (plus_dm.rolling(period).mean() / (atr + 0.0001))
        minus_di = 100 * (minus_dm.rolling(period).mean() / (atr + 0.0001))
        dx = 100 * ((plus_di - minus_di).abs() / (plus_di + minus_di + 0.0001))
        adx = dx.rolling(period).mean().iloc[-1]
        return round(adx, 2) if not pd.isna(adx) else 20.0
    except:
        return 20.0


def _detect_swing_highs_lows(close: pd.Series, window: int = 5) -> dict:
    """Detect recent swing highs and lows"""
    highs = []
    lows = []

    for i in range(window, len(close) - window):
        val = close.iloc[i]
        local_max = close.iloc[i-window:i+window+1].max()
        local_min = close.iloc[i-window:i+window+1].min()

        if val == local_max:
            highs.append(val)
        if val == local_min:
            lows.append(val)

    return {"highs": highs[-3:], "lows": lows[-3:]}


def analyze(pair: str, client) -> dict:
    try:
        klines = client.get_klines(symbol=pair, interval='3m', limit=100)
        df = pd.DataFrame(klines, columns=[
            'timestamp', 'open', 'high', 'low', 'close', 'volume',
            'close_time', 'quote_volume', 'trades', 'taker_buy_base',
            'taker_buy_quote', 'ignore'
        ])
        for col in ['open', 'high', 'low', 'close', 'volume']:
            df[col] = df[col].astype(float)

        close = df['close']
        high = df['high']
        low = df['low']

        # Calculate ADX
        adx = _calculate_adx(high, low, close)

        # Calculate trend direction using EMAs
        ema20 = close.ewm(span=20).mean()
        ema50 = close.ewm(span=50).mean()
        price = close.iloc[-1]
        ema20_val = ema20.iloc[-1]
        ema50_val = ema50.iloc[-1]

        # Price change over last 20 candles (1 hour on 3m)
        price_change_20 = (close.iloc[-1] - close.iloc[-20]) / close.iloc[-20]

        # Swing analysis
        swings = _detect_swing_highs_lows(close)
        highs = swings['highs']
        lows = swings['lows']

        # Check for higher highs and higher lows (uptrend)
        higher_highs = len(highs) >= 2 and highs[-1] > highs[-2] if len(highs) >= 2 else False
        higher_lows = len(lows) >= 2 and lows[-1] > lows[-2] if len(lows) >= 2 else False

        # Check for lower highs and lower lows (downtrend)
        lower_highs = len(highs) >= 2 and highs[-1] < highs[-2] if len(highs) >= 2 else False
        lower_lows = len(lows) >= 2 and lows[-1] < lows[-2] if len(lows) >= 2 else False

        # Classify regime
        if adx >= 30 and price > ema20_val and price > ema50_val and price_change_20 > 0.005:
            regime = "TRENDING_UP"
            trend_strength = "STRONG" if adx >= 40 else "MODERATE"
            action = "PROCEED"
            confidence_modifier = 15  # Boost — clear trend
            score = 60

        elif adx >= 30 and price < ema20_val and price < ema50_val and price_change_20 < -0.005:
            regime = "TRENDING_DOWN"
            trend_strength = "STRONG" if adx >= 40 else "MODERATE"
            action = "PROCEED"
            confidence_modifier = 15  # Boost — clear trend (SHORT trades favored)
            score = -60

        elif adx >= 20 and (higher_highs or higher_lows) and price > ema50_val:
            regime = "TRENDING_UP"
            trend_strength = "WEAK"
            action = "PROCEED"
            confidence_modifier = 5
            score = 30

        elif adx >= 20 and (lower_highs or lower_lows) and price < ema50_val:
            regime = "TRENDING_DOWN"
            trend_strength = "WEAK"
            action = "PROCEED"
            confidence_modifier = 5
            score = -30

        elif adx < 20:
            # Low ADX = ranging or choppy
            # Check if there's a clear range
            recent_high = high.tail(30).max()
            recent_low = low.tail(30).min()
            range_pct = (recent_high - recent_low) / recent_low

            if range_pct < 0.02:
                # Tight range = ranging market
                regime = "RANGING"
                trend_strength = "NONE"
                action = "PROCEED_CAUTIOUS"
                confidence_modifier = -5
                score = 0
            else:
                # Wide but directionless = choppy
                regime = "CHOPPY"
                trend_strength = "NONE"
                action = "PROCEED_CAUTIOUS"  # Still proceed but with reduced confidence
                confidence_modifier = -10
                score = 0
        else:
            regime = "RANGING"
            trend_strength = "NONE"
            action = "PROCEED_CAUTIOUS"
            confidence_modifier = 0
            score = 0

        direction = "BULLISH" if score > 15 else "BEARISH" if score < -15 else "NEUTRAL"

        return {
            "regime": regime,
            "score": score,
            "direction": direction,
            "adx": adx,
            "trend_strength": trend_strength,
            "action": action,
            "confidence_modifier": confidence_modifier,
            "price_change_20c": round(price_change_20 * 100, 2),
            "higher_highs": higher_highs,
            "higher_lows": higher_lows,
            "lower_highs": lower_highs,
            "lower_lows": lower_lows,
        }

    except Exception as e:
        return {
            "regime": "UNKNOWN",
            "score": 0,
            "direction": "NEUTRAL",
            "adx": 20.0,
            "trend_strength": "NONE",
            "action": "PROCEED",
            "confidence_modifier": 0,
            "error": str(e)
        }
