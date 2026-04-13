"""
Technical Analysis Agent
Signals analyzed:
- RSI (14) — overbought/oversold
- MACD — momentum direction and crossovers
- Bollinger Bands — squeeze, breakout detection
- EMA 9/21/50/200 — trend direction
- Volume analysis — volume confirms or denies price moves
- Candlestick patterns — engulfing, doji, hammer, shooting star
- Support/Resistance levels — price approaching key levels
- ATR — volatility measurement

Returns: dict with score (-100 to +100) and breakdown of each signal
"""

import pandas as pd
import numpy as np
from binance.client import Client
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def analyze(pair: str, client: Client, config=None) -> dict:
    """
    Fetch 200 candles of 3m data and compute all technical signals.

    Returns:
    {
        "score": int (-100 to +100),
        "direction": "BULLISH" | "BEARISH" | "NEUTRAL",
        "signals": {
            "rsi": {"value": float, "signal": str, "weight": float},
            "macd": {"value": float, "signal": str, "weight": float},
            "bollinger": {"value": str, "signal": str, "weight": float},
            "ema_trend": {"value": str, "signal": str, "weight": float},
            "volume": {"value": float, "signal": str, "weight": float},
        },
        "raw": { ... all raw values ... }
    }
    """
    try:
        # Fetch 200 x 3m candles
        interval = config.CANDLE_INTERVAL if config else '3m'
        limit = config.CANDLE_LIMIT if config else 200
        klines = client.get_klines(symbol=pair, interval=interval, limit=limit)
        df = pd.DataFrame(klines, columns=[
            'timestamp', 'open', 'high', 'low', 'close', 'volume',
            'close_time', 'quote_volume', 'trades', 'taker_buy_base',
            'taker_buy_quote', 'ignore'
        ])
        df = df.astype({
            'open': float, 'high': float, 'low': float,
            'close': float, 'volume': float
        })

        close = df['close']
        high = df['high']
        low = df['low']
        volume = df['volume']

        signals = {}
        weighted_score = 0

        # --- RSI (weight: 20%) ---
        delta = close.diff()
        gain = delta.clip(lower=0).rolling(14).mean()
        loss = -delta.clip(upper=0).rolling(14).mean()
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        rsi_val = rsi.iloc[-1]

        # PHASE1 FIX: Narrower neutral range (45-55), more aggressive overbought/oversold
        if rsi_val <= 20:
            rsi_score, rsi_signal = 100, "EXTREME_OVERSOLD"
        elif rsi_val <= 30:
            rsi_score, rsi_signal = 70, "OVERSOLD"
        elif rsi_val <= 40:
            rsi_score, rsi_signal = 30, "MILD_OVERSOLD"
        elif rsi_val <= 45:
            rsi_score, rsi_signal = 10, "SLIGHT_BULLISH"
        elif rsi_val >= 80:
            rsi_score, rsi_signal = -100, "EXTREME_OVERBOUGHT"
        elif rsi_val >= 70:
            rsi_score, rsi_signal = -70, "OVERBOUGHT"
        elif rsi_val >= 60:
            rsi_score, rsi_signal = -30, "MILD_OVERBOUGHT"
        elif rsi_val >= 55:
            rsi_score, rsi_signal = -10, "SLIGHT_BEARISH"
        else:
            rsi_score, rsi_signal = 0, "NEUTRAL"  # 45-55 is truly neutral

        signals['rsi'] = {"value": round(rsi_val, 2), "signal": rsi_signal, "score": rsi_score, "weight": 0.20}
        weighted_score += rsi_score * 0.20

        # --- MACD (weight: 20%) ---
        ema12 = close.ewm(span=12).mean()
        ema26 = close.ewm(span=26).mean()
        macd_line = ema12 - ema26
        signal_line = macd_line.ewm(span=9).mean()
        histogram = macd_line - signal_line
        macd_cross = macd_line.iloc[-1] > signal_line.iloc[-1]
        macd_prev_cross = macd_line.iloc[-2] > signal_line.iloc[-2]

        if macd_cross and not macd_prev_cross:
            macd_signal = "BULLISH_CROSS"
            macd_score = 100
        elif not macd_cross and macd_prev_cross:
            macd_signal = "BEARISH_CROSS"
            macd_score = -100
        elif macd_cross:
            macd_signal = "BULLISH"
            macd_score = 40
        else:
            macd_signal = "BEARISH"
            macd_score = -40

        signals['macd'] = {"value": round(histogram.iloc[-1], 4), "signal": macd_signal, "score": macd_score, "weight": 0.20}
        weighted_score += macd_score * 0.20

        # --- Bollinger Bands (weight: 15%) ---
        bb_middle = close.rolling(20).mean()
        bb_std = close.rolling(20).std()
        bb_upper = bb_middle + 2 * bb_std
        bb_lower = bb_middle - 2 * bb_std
        price = close.iloc[-1]
        bb_pct = (price - bb_lower.iloc[-1]) / (bb_upper.iloc[-1] - bb_lower.iloc[-1])

        if bb_pct < 0.05:
            bb_signal = "STRONG_BUY"
            bb_score = 100
        elif bb_pct < 0.25:
            bb_signal = "BUY"
            bb_score = 50
        elif bb_pct > 0.95:
            bb_signal = "STRONG_SELL"
            bb_score = -100
        elif bb_pct > 0.75:
            bb_signal = "SELL"
            bb_score = -50
        else:
            bb_signal = "NEUTRAL"
            bb_score = 0

        signals['bollinger'] = {"value": round(bb_pct, 3), "signal": bb_signal, "score": bb_score, "weight": 0.15}
        weighted_score += bb_score * 0.15

        # --- EMA Trend (weight: 25%) ---
        # PHASE1 FIX: True neutral when mixed, explicit bearish/bullish count
        ema9 = close.ewm(span=9).mean().iloc[-1]
        ema21 = close.ewm(span=21).mean().iloc[-1]
        ema50 = close.ewm(span=50).mean().iloc[-1]
        ema200 = close.ewm(span=200).mean().iloc[-1]
        price = close.iloc[-1]

        # Bullish conditions
        bullish_count = sum([
            price > ema9,
            price > ema21,
            price > ema50,
            price > ema200,
            ema9 > ema21,
            ema21 > ema50,
            ema50 > ema200,  # Added — full trend alignment
        ])

        # Bearish conditions — explicitly scored
        bearish_count = sum([
            price < ema9,
            price < ema21,
            price < ema50,
            price < ema200,
            ema9 < ema21,
            ema21 < ema50,
            ema50 < ema200,
        ])

        if bullish_count >= 6:
            ema_score = 100
        elif bullish_count >= 5:
            ema_score = 70
        elif bullish_count >= 4:
            ema_score = 40
        elif bearish_count >= 6:
            ema_score = -100
        elif bearish_count >= 5:
            ema_score = -70
        elif bearish_count >= 4:
            ema_score = -40
        else:
            ema_score = 0  # Truly neutral — not slightly positive

        ema_signal = "BULLISH" if ema_score > 20 else "BEARISH" if ema_score < -20 else "NEUTRAL"

        signals['ema_trend'] = {"value": round(ema_score, 1), "signal": ema_signal, "score": ema_score, "weight": 0.25}
        weighted_score += ema_score * 0.25

        # --- Volume Analysis (weight: 20%) ---
        # PHASE1 FIX: Detect selling pressure even on low volume
        avg_vol = volume.rolling(20).mean().iloc[-1]
        cur_vol = volume.iloc[-1]
        vol_ratio = cur_vol / (avg_vol + 0.0001)
        price_chg = (close.iloc[-1] - close.iloc[-2]) / close.iloc[-2]

        if vol_ratio > 2.0 and price_chg > 0.001:
            vol_score, vol_signal = 100, "STRONG_BUY"
        elif vol_ratio > 2.0 and price_chg < -0.001:
            vol_score, vol_signal = -100, "STRONG_SELL"
        elif vol_ratio > 1.5 and price_chg > 0.001:
            vol_score, vol_signal = 70, "BUY"
        elif vol_ratio > 1.5 and price_chg < -0.001:
            vol_score, vol_signal = -70, "SELL"
        elif vol_ratio > 1.2 and price_chg > 0:
            vol_score, vol_signal = 40, "MILD_BUY"
        elif vol_ratio > 1.2 and price_chg < 0:
            vol_score, vol_signal = -40, "MILD_SELL"
        elif price_chg < -0.005:
            vol_score, vol_signal = -20, "WEAK_SELL"  # Persistent selling even on low vol
        elif price_chg > 0.005:
            vol_score, vol_signal = 20, "WEAK_BUY"
        else:
            vol_score, vol_signal = 0, "NEUTRAL"

        signals['volume'] = {"value": round(vol_ratio, 2), "signal": vol_signal, "score": vol_score, "weight": 0.20}
        weighted_score += vol_score * 0.20

        # --- Candlestick Patterns (bonus signal, not weighted in main score) ---
        # Get last 3 candles for pattern detection
        candle_open = df['open'].iloc[-3:].values
        candle_high = df['high'].iloc[-3:].values
        candle_low = df['low'].iloc[-3:].values
        candle_close = df['close'].iloc[-3:].values

        candle_pattern = "NONE"
        candle_score = 0

        # Current candle (last one)
        c_open, c_high, c_low, c_close = candle_open[-1], candle_high[-1], candle_low[-1], candle_close[-1]
        c_body = abs(c_close - c_open)
        c_range = c_high - c_low

        # Previous candle
        if len(candle_close) > 1:
            p_open, p_high, p_low, p_close = candle_open[-2], candle_high[-2], candle_low[-2], candle_close[-2]
            p_body = abs(p_close - p_open)
            p_range = p_high - p_low

            # Bullish Engulfing
            if c_close > c_open and p_close < p_open:  # Current green, previous red
                if c_close > p_open and c_open < p_close:  # Engulfs previous
                    candle_pattern = "BULLISH_ENGULFING"
                    candle_score = 30

            # Bearish Engulfing
            elif c_close < c_open and p_close > p_open:  # Current red, previous green
                if c_close < p_open and c_open > p_close:  # Engulfs previous
                    candle_pattern = "BEARISH_ENGULFING"
                    candle_score = -30

        # Hammer (bullish reversal)
        upper_wick = c_high - max(c_open, c_close)
        lower_wick = min(c_open, c_close) - c_low
        if c_range > 0 and lower_wick > c_body * 2 and upper_wick < c_body * 0.5:
            candle_pattern = "HAMMER"
            candle_score = 20

        # Shooting Star (bearish reversal)
        if c_range > 0 and upper_wick > c_body * 2 and lower_wick < c_body * 0.5:
            candle_pattern = "SHOOTING_STAR"
            candle_score = -20

        # Doji (indecision)
        if c_range > 0 and c_body < c_range * 0.1:
            candle_pattern = "DOJI"
            candle_score = 0  # Neutral, shows indecision

        signals['candlestick'] = {
            "value": candle_pattern,
            "signal": candle_pattern,
            "score": candle_score,
            "weight": 0.0  # Informational, adds to final score as bonus
        }

        # Add candlestick bonus to weighted score (small influence)
        weighted_score += candle_score * 0.1

        # --- ATR (Average True Range) - Volatility (weight: 0%) ---
        # ATR measures volatility - high ATR = high volatility
        tr1 = high.iloc[-1] - low.iloc[-1]  # High - Low
        tr2 = abs(high.iloc[-1] - close.iloc[-2])  # High - Previous Close
        tr3 = abs(low.iloc[-1] - close.iloc[-2])  # Low - Previous Close
        tr = max(tr1, tr2, tr3)
        atr = pd.Series([tr]).rolling(14).mean().iloc[-1] if len(df) > 14 else tr

        # Calculate ATR as percentage of price
        atr_pct = (atr / price) * 100 if price > 0 else 0

        # ATR is informational - high volatility = higher risk
        atr_signal = "HIGH_VOLATILITY" if atr_pct > 3 else "NORMAL_VOLATILITY" if atr_pct > 1 else "LOW_VOLATILITY"

        signals['atr'] = {
            "value": round(atr, 2),
            "pct": round(atr_pct, 2),
            "signal": atr_signal,
            "score": 0,  # Informational only
            "weight": 0.0
        }

        # --- Support/Resistance Levels (weight: 10%) ---
        # Calculate support/resistance using swing highs/lows from last 50 candles
        recent_high = high.tail(50)
        recent_low = low.tail(50)

        # Find local peaks (resistance) and troughs (support)
        resistance_levels = []
        support_levels = []

        for i in range(5, len(recent_high) - 5):
            # Resistance: price higher than 5 candles before and after
            if recent_high.iloc[i] == recent_high.iloc[i-5:i+6].max():
                resistance_levels.append(recent_high.iloc[i])

            # Support: price lower than 5 candles before and after
            if recent_low.iloc[i] == recent_low.iloc[i-5:i+6].min():
                support_levels.append(recent_low.iloc[i])

        # Get nearest support and resistance
        nearest_resistance = min([r for r in resistance_levels if r > price], default=price * 1.05)
        nearest_support = max([s for s in support_levels if s < price], default=price * 0.95)

        # Calculate distance to nearest levels
        dist_to_resistance = ((nearest_resistance - price) / price) * 100
        dist_to_support = ((price - nearest_support) / price) * 100

        # Score based on proximity to levels
        sr_score = 0
        if dist_to_support < 0.5:
            # Very close to support = likely bounce = buy
            sr_signal = "AT_SUPPORT_BUY"
            sr_score = 50
        elif dist_to_support < 1.5:
            # Near support = potential buy
            sr_signal = "NEAR_SUPPORT_BUY"
            sr_score = 25
        elif dist_to_resistance < 0.5:
            # Very close to resistance = likely rejection = sell
            sr_signal = "AT_RESISTANCE_SELL"
            sr_score = -50
        elif dist_to_resistance < 1.5:
            # Near resistance = potential sell
            sr_signal = "NEAR_RESISTANCE_SELL"
            sr_score = -25
        else:
            # In the middle = neutral
            sr_signal = "NEUTRAL"
            sr_score = 0

        signals['support_resistance'] = {
            "nearest_support": round(nearest_support, 2),
            "nearest_resistance": round(nearest_resistance, 2),
            "dist_to_support_pct": round(dist_to_support, 2),
            "dist_to_resistance_pct": round(dist_to_resistance, 2),
            "signal": sr_signal,
            "score": sr_score,
            "weight": 0.10
        }

        weighted_score += sr_score * 0.10

        # Final score
        final_score = round(weighted_score)
        direction = "BULLISH" if final_score > 15 else "BEARISH" if final_score < -15 else "NEUTRAL"

        logger.info(f"[TECHNICAL] {pair} | Score: {final_score} | Direction: {direction} | "
                   f"RSI: {rsi_val:.1f} | MACD: {macd_signal} | BB: {bb_signal} | "
                   f"EMA: {ema_signal} | VOL: {vol_signal} | Candle: {candle_pattern} | "
                   f"S/R: {sr_signal} | ATR: {atr_pct:.2f}%")

        return {
            "score": final_score,
            "direction": direction,
            "signals": signals,
            "raw": {
                "rsi": round(rsi_val, 2),
                "macd_histogram": round(histogram.iloc[-1], 4),
                "bb_pct": round(bb_pct, 3),
                "ema_score": round(ema_score, 1),
                "volume_ratio": round(vol_ratio, 2),
                "current_price": price,
                "atr": round(atr, 2),
                "atr_pct": round(atr_pct, 2),
                "nearest_support": round(nearest_support, 2),
                "nearest_resistance": round(nearest_resistance, 2)
            }
        }

    except Exception as e:
        logger.error(f"[TECHNICAL] Error analyzing {pair}: {e}")
        return {
            "score": 0,
            "direction": "NEUTRAL",
            "signals": {},
            "raw": {},
            "error": str(e)
        }
