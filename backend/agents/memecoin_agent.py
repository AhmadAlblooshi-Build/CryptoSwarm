"""
Meme Coin Specialist Agent
Replaces technical_agent for: PEPEUSDT, WIFUSDT, DOGEUSDT, BONKUSDT, SHIBUSDT

Signals:
1. Volume Velocity (35% weight)
   - Current volume vs 20-period average
   - Direction of volume — is it buying or selling volume?
   - Volume explosion = momentum signal

2. Momentum Persistence (25% weight)
   - Count consecutive green or red 3-minute candles
   - Meme coins trend harder than BTC once they start
   - 3+ consecutive same direction = follow it

3. Price Position In Range (20% weight)
   - Where is price in the last 50-candle high/low range?
   - Bottom 10% of range = buy
   - Top 10% of range = sell
   - Meme coins oscillate between extremes

4. Candle Body Strength (20% weight)
   - Large body candle = conviction move
   - Small body / doji = indecision
   - Body > 70% of total candle range = strong signal

Returns same structure as technical_agent:
{
    "score": int (-100 to +100),
    "direction": "BULLISH" | "BEARISH" | "NEUTRAL",
    "signals": dict,
    "current_price": float
}
"""

import pandas as pd
import numpy as np


MEME_COINS = ['PEPEUSDT', 'WIFUSDT', 'DOGEUSDT', 'BONKUSDT', 'SHIBUSDT']


def is_meme_coin(pair: str) -> bool:
    return pair in MEME_COINS


def analyze(pair: str, client, config=None) -> dict:
    try:
        interval = '3m'
        limit = 200

        klines = client.get_klines(symbol=pair, interval=interval, limit=limit)
        df = pd.DataFrame(klines, columns=[
            'timestamp', 'open', 'high', 'low', 'close', 'volume',
            'close_time', 'quote_volume', 'trades', 'taker_buy_base',
            'taker_buy_quote', 'ignore'
        ])
        for col in ['open', 'high', 'low', 'close', 'volume', 'taker_buy_base', 'quote_volume']:
            df[col] = df[col].astype(float)

        close = df['close']
        high = df['high']
        low = df['low']
        volume = df['volume']
        taker_buy = df['taker_buy_base']
        price = close.iloc[-1]

        scores = {}
        weighted_total = 0

        # ================================================================
        # Signal 1: Volume Velocity (35% weight)
        # ================================================================
        avg_vol = volume.rolling(20).mean().iloc[-1]
        cur_vol = volume.iloc[-1]
        vol_ratio = cur_vol / (avg_vol + 0.0001)

        # Buy pressure ratio — how much of volume is buying
        cur_taker_buy = taker_buy.iloc[-1]
        buy_pressure = cur_taker_buy / (cur_vol + 0.0001)

        # Price direction in last candle
        price_chg_pct = (close.iloc[-1] - close.iloc[-2]) / (close.iloc[-2] + 0.0001)

        if vol_ratio > 5.0 and buy_pressure > 0.6:
            vol_score = 100   # Massive volume explosion + buying pressure
            vol_sig = "EXPLOSIVE_BUY"
        elif vol_ratio > 3.0 and buy_pressure > 0.6:
            vol_score = 80
            vol_sig = "STRONG_BUY_VOLUME"
        elif vol_ratio > 2.0 and buy_pressure > 0.55:
            vol_score = 60
            vol_sig = "BUY_VOLUME"
        elif vol_ratio > 1.5 and price_chg_pct > 0:
            vol_score = 40
            vol_sig = "MILD_BUY"
        elif vol_ratio > 5.0 and buy_pressure < 0.4:
            vol_score = -100  # Massive volume explosion + selling pressure
            vol_sig = "EXPLOSIVE_SELL"
        elif vol_ratio > 3.0 and buy_pressure < 0.4:
            vol_score = -80
            vol_sig = "STRONG_SELL_VOLUME"
        elif vol_ratio > 2.0 and buy_pressure < 0.45:
            vol_score = -60
            vol_sig = "SELL_VOLUME"
        elif vol_ratio > 1.5 and price_chg_pct < 0:
            vol_score = -40
            vol_sig = "MILD_SELL"
        else:
            vol_score = 0
            vol_sig = "NEUTRAL"

        scores['volume_velocity'] = {
            "value": round(vol_ratio, 2),
            "buy_pressure": round(buy_pressure, 3),
            "signal": vol_sig,
            "score": vol_score
        }
        weighted_total += vol_score * 0.35

        # ================================================================
        # Signal 2: Momentum Persistence (25% weight)
        # ================================================================
        # Count consecutive green (close > open) or red (close < open) candles
        last_10 = df.tail(10)
        consecutive_green = 0
        consecutive_red = 0

        for i in range(len(last_10) - 1, -1, -1):
            row = last_10.iloc[i]
            if row['close'] > row['open']:
                if consecutive_red > 0:
                    break
                consecutive_green += 1
            elif row['close'] < row['open']:
                if consecutive_green > 0:
                    break
                consecutive_red += 1
            else:
                break

        if consecutive_green >= 7:
            mom_score = 100
            mom_sig = "STRONG_BULL_MOMENTUM"
        elif consecutive_green >= 5:
            mom_score = 80
            mom_sig = "BULL_MOMENTUM"
        elif consecutive_green >= 3:
            mom_score = 55
            mom_sig = "MILD_BULL_MOMENTUM"
        elif consecutive_green >= 2:
            mom_score = 25
            mom_sig = "SLIGHT_BULL"
        elif consecutive_red >= 7:
            mom_score = -100
            mom_sig = "STRONG_BEAR_MOMENTUM"
        elif consecutive_red >= 5:
            mom_score = -80
            mom_sig = "BEAR_MOMENTUM"
        elif consecutive_red >= 3:
            mom_score = -55
            mom_sig = "MILD_BEAR_MOMENTUM"
        elif consecutive_red >= 2:
            mom_score = -25
            mom_sig = "SLIGHT_BEAR"
        else:
            mom_score = 0
            mom_sig = "NEUTRAL"

        scores['momentum_persistence'] = {
            "consecutive_green": consecutive_green,
            "consecutive_red": consecutive_red,
            "signal": mom_sig,
            "score": mom_score
        }
        weighted_total += mom_score * 0.25

        # ================================================================
        # Signal 3: Price Position In Range (20% weight)
        # ================================================================
        # Where is price in last 50 candles high/low range?
        last_50_high = high.tail(50).max()
        last_50_low = low.tail(50).min()
        price_range = last_50_high - last_50_low

        if price_range > 0:
            position_pct = (price - last_50_low) / price_range
        else:
            position_pct = 0.5

        if position_pct <= 0.05:
            pos_score = 100   # Bottom 5% of range = extreme buy zone
            pos_sig = "EXTREME_BOTTOM"
        elif position_pct <= 0.15:
            pos_score = 70
            pos_sig = "NEAR_BOTTOM"
        elif position_pct <= 0.30:
            pos_score = 35
            pos_sig = "LOWER_RANGE"
        elif position_pct >= 0.95:
            pos_score = -100  # Top 5% of range = extreme sell zone
            pos_sig = "EXTREME_TOP"
        elif position_pct >= 0.85:
            pos_score = -70
            pos_sig = "NEAR_TOP"
        elif position_pct >= 0.70:
            pos_score = -35
            pos_sig = "UPPER_RANGE"
        else:
            pos_score = 0
            pos_sig = "MID_RANGE"

        scores['price_position'] = {
            "value": round(position_pct, 3),
            "signal": pos_sig,
            "score": pos_score
        }
        weighted_total += pos_score * 0.20

        # ================================================================
        # Signal 4: Candle Body Strength (20% weight)
        # ================================================================
        # Last candle body vs total range
        last_open = df['open'].iloc[-1]
        last_close = close.iloc[-1]
        last_high = high.iloc[-1]
        last_low = low.iloc[-1]

        total_range = last_high - last_low
        body_size = abs(last_close - last_open)

        if total_range > 0:
            body_ratio = body_size / total_range
        else:
            body_ratio = 0

        is_green = last_close > last_open

        if body_ratio >= 0.85 and is_green:
            body_score = 100  # Near-perfect bullish candle
            body_sig = "STRONG_BULL_CANDLE"
        elif body_ratio >= 0.70 and is_green:
            body_score = 75
            body_sig = "BULL_CANDLE"
        elif body_ratio >= 0.55 and is_green:
            body_score = 45
            body_sig = "MILD_BULL_CANDLE"
        elif body_ratio >= 0.85 and not is_green:
            body_score = -100  # Near-perfect bearish candle
            body_sig = "STRONG_BEAR_CANDLE"
        elif body_ratio >= 0.70 and not is_green:
            body_score = -75
            body_sig = "BEAR_CANDLE"
        elif body_ratio >= 0.55 and not is_green:
            body_score = -45
            body_sig = "MILD_BEAR_CANDLE"
        elif body_ratio < 0.20:
            body_score = 0    # Doji — indecision
            body_sig = "DOJI"
        else:
            body_score = 10 if is_green else -10
            body_sig = "WEAK_CANDLE"

        scores['candle_body'] = {
            "body_ratio": round(body_ratio, 3),
            "signal": body_sig,
            "score": body_score
        }
        weighted_total += body_score * 0.20

        # ================================================================
        # Final Score
        # ================================================================
        final_score = round(weighted_total)
        final_score = max(-100, min(100, final_score))
        direction = "BULLISH" if final_score > 15 else "BEARISH" if final_score < -15 else "NEUTRAL"

        return {
            "score": final_score,
            "direction": direction,
            "signals": scores,
            "current_price": price,
            "agent_type": "MEMECOIN_SPECIALIST"
        }

    except Exception as e:
        return {
            "score": 0,
            "direction": "NEUTRAL",
            "signals": {},
            "error": str(e),
            "current_price": 0,
            "agent_type": "MEMECOIN_SPECIALIST"
        }
