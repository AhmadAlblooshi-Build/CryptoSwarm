"""
Multi-Timeframe Confluence Agent
Checks 15m and 1h timeframes to confirm 3m signal direction.
Returns a confluence score that modifies the master brain confidence.

Logic:
- If 15m and 1h both agree with 3m signal: confidence BOOST +25
- If 15m agrees, 1h neutral: confidence boost +10
- If 15m and 1h both disagree with 3m signal: confidence PENALTY -30
- If only one disagrees: confidence penalty -15
- Strong confluence: decision proceeds
- Strong conflict: decision overridden to HOLD

Returns:
{
    "score": int (-100 to +100),
    "direction": str,
    "tf_15m_direction": str,
    "tf_1h_direction": str,
    "confluence": str ("STRONG" | "MODERATE" | "WEAK" | "CONFLICT"),
    "confidence_modifier": int (-30 to +25)
}
"""

import pandas as pd
import numpy as np


def _analyze_timeframe(df: pd.DataFrame) -> str:
    """
    Quick direction analysis for a given timeframe.
    Returns: "BULLISH", "BEARISH", or "NEUTRAL"
    """
    close = df['close']

    # EMA trend
    ema9 = close.ewm(span=9).mean().iloc[-1]
    ema21 = close.ewm(span=21).mean().iloc[-1]
    ema50 = close.ewm(span=50).mean().iloc[-1]
    price = close.iloc[-1]

    bullish = sum([price > ema9, price > ema21, price > ema50, ema9 > ema21, ema21 > ema50])
    bearish = sum([price < ema9, price < ema21, price < ema50, ema9 < ema21, ema21 < ema50])

    # RSI
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / (loss + 0.0001)
    rsi = (100 - (100 / (1 + rs))).iloc[-1]

    if rsi < 35:
        bullish += 2
    elif rsi > 65:
        bearish += 2

    # MACD
    ema12 = close.ewm(span=12).mean()
    ema26 = close.ewm(span=26).mean()
    macd = ema12 - ema26
    signal = macd.ewm(span=9).mean()
    if macd.iloc[-1] > signal.iloc[-1]:
        bullish += 1
    else:
        bearish += 1

    if bullish >= 5:
        return "BULLISH"
    elif bearish >= 5:
        return "BEARISH"
    else:
        return "NEUTRAL"


def analyze(pair: str, client, primary_direction: str) -> dict:
    """
    Analyze 15m and 1h timeframes and check confluence with primary 3m direction.
    primary_direction: "LONG", "SHORT", or "HOLD" from master brain
    """
    try:
        # Fetch 15m candles
        klines_15m = client.get_klines(symbol=pair, interval='15m', limit=100)
        df_15m = pd.DataFrame(klines_15m, columns=[
            'timestamp', 'open', 'high', 'low', 'close', 'volume',
            'close_time', 'quote_volume', 'trades', 'taker_buy_base',
            'taker_buy_quote', 'ignore'
        ])
        for col in ['open', 'high', 'low', 'close', 'volume']:
            df_15m[col] = df_15m[col].astype(float)

        # Fetch 1h candles
        klines_1h = client.get_klines(symbol=pair, interval='1h', limit=50)
        df_1h = pd.DataFrame(klines_1h, columns=[
            'timestamp', 'open', 'high', 'low', 'close', 'volume',
            'close_time', 'quote_volume', 'trades', 'taker_buy_base',
            'taker_buy_quote', 'ignore'
        ])
        for col in ['open', 'high', 'low', 'close', 'volume']:
            df_1h[col] = df_1h[col].astype(float)

        dir_15m = _analyze_timeframe(df_15m)
        dir_1h = _analyze_timeframe(df_1h)

        # Map primary direction to BULLISH/BEARISH
        primary = "BULLISH" if primary_direction == "LONG" else "BEARISH" if primary_direction == "SHORT" else "NEUTRAL"

        # Calculate confluence
        agreements = 0
        conflicts = 0

        if dir_15m == primary:
            agreements += 1
        elif dir_15m != "NEUTRAL" and dir_15m != primary:
            conflicts += 1

        if dir_1h == primary:
            agreements += 1
        elif dir_1h != "NEUTRAL" and dir_1h != primary:
            conflicts += 1

        # Determine confluence level and confidence modifier
        if agreements == 2 and conflicts == 0:
            confluence = "STRONG"
            confidence_modifier = 25
            score = 80 if primary == "BULLISH" else -80
        elif agreements == 1 and conflicts == 0:
            confluence = "MODERATE"
            confidence_modifier = 10
            score = 40 if primary == "BULLISH" else -40
        elif conflicts == 2:
            confluence = "CONFLICT"
            confidence_modifier = -30  # Strong override — don't trade
            score = 0
        elif conflicts == 1:
            confluence = "WEAK"
            confidence_modifier = -15
            score = 20 if primary == "BULLISH" else -20
        else:
            confluence = "NEUTRAL"
            confidence_modifier = 0
            score = 0

        direction = "BULLISH" if score > 15 else "BEARISH" if score < -15 else "NEUTRAL"

        return {
            "score": score,
            "direction": direction,
            "tf_15m_direction": dir_15m,
            "tf_1h_direction": dir_1h,
            "confluence": confluence,
            "confidence_modifier": confidence_modifier,
            "agreements": agreements,
            "conflicts": conflicts,
        }

    except Exception as e:
        return {
            "score": 0,
            "direction": "NEUTRAL",
            "tf_15m_direction": "NEUTRAL",
            "tf_1h_direction": "NEUTRAL",
            "confluence": "NEUTRAL",
            "confidence_modifier": 0,
            "error": str(e)
        }
