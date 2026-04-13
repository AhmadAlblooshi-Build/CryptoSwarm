"""
Order Flow Imbalance Agent
Uses Binance recent trades API to measure actual buy vs sell pressure.

Instead of order book (static) — reads actual executed trades (dynamic).

Every cycle fetches last 1000 trades for the pair:
- Taker buy = buyer initiated = bullish pressure
- Taker sell = seller initiated = bearish pressure

Buy/Sell ratio over last 1000 trades tells us who is winning.

Combined with price direction = powerful signal.

Returns same structure as other agents:
{
    "score": int (-100 to +100),
    "direction": str,
    "signals": dict
}
"""

import requests
import time

# Cache to avoid hitting API too frequently
_flow_cache = {}
_CACHE_SECONDS = 30  # Cache for 30 seconds


def _get_recent_trades(pair: str, client) -> dict:
    """Fetch last 1000 recent trades and calculate buy/sell pressure"""
    cache_key = f"flow_{pair}"
    now = time.time()

    if cache_key in _flow_cache and now - _flow_cache[cache_key]['time'] < _CACHE_SECONDS:
        return _flow_cache[cache_key]['data']

    try:
        # Binance recent trades endpoint — gives us taker side
        trades = client.get_recent_trades(symbol=pair, limit=1000)

        buy_volume = 0
        sell_volume = 0
        buy_count = 0
        sell_count = 0

        for trade in trades:
            qty = float(trade['qty'])
            is_buyer_maker = trade['isBuyerMaker']

            # isBuyerMaker = True means the buyer was the maker (limit order)
            # meaning the SELLER was the taker (aggressor) = selling pressure
            if is_buyer_maker:
                sell_volume += qty
                sell_count += 1
            else:
                # Buyer was the taker (aggressor) = buying pressure
                buy_volume += qty
                buy_count += 1

        total_volume = buy_volume + sell_volume
        buy_ratio = buy_volume / (total_volume + 0.0001)
        sell_ratio = sell_volume / (total_volume + 0.0001)

        # Large trade analysis — look for whale orders
        # A "large" trade is any trade > 5x the average trade size
        avg_trade_size = total_volume / max(len(trades), 1)
        large_buys = sum(1 for t in trades if float(t['qty']) > avg_trade_size * 5 and not t['isBuyerMaker'])
        large_sells = sum(1 for t in trades if float(t['qty']) > avg_trade_size * 5 and t['isBuyerMaker'])

        result = {
            "buy_volume": round(buy_volume, 4),
            "sell_volume": round(sell_volume, 4),
            "buy_ratio": round(buy_ratio, 4),
            "sell_ratio": round(sell_ratio, 4),
            "buy_count": buy_count,
            "sell_count": sell_count,
            "large_buys": large_buys,
            "large_sells": large_sells,
            "avg_trade_size": round(avg_trade_size, 4),
            "total_trades_analyzed": len(trades)
        }

        _flow_cache[cache_key] = {'data': result, 'time': now}
        return result

    except Exception as e:
        return {
            "buy_volume": 0,
            "sell_volume": 0,
            "buy_ratio": 0.5,
            "sell_ratio": 0.5,
            "buy_count": 0,
            "sell_count": 0,
            "large_buys": 0,
            "large_sells": 0,
            "error": str(e)
        }


def analyze(pair: str, client) -> dict:
    try:
        flow = _get_recent_trades(pair, client)

        buy_ratio = flow.get('buy_ratio', 0.5)
        large_buys = flow.get('large_buys', 0)
        large_sells = flow.get('large_sells', 0)

        # ================================================================
        # Primary Score: Buy/Sell Ratio
        # ================================================================
        if buy_ratio >= 0.75:
            ratio_score = 100   # Overwhelming buying pressure
            ratio_sig = "STRONG_BUY_FLOW"
        elif buy_ratio >= 0.65:
            ratio_score = 70
            ratio_sig = "BUY_FLOW"
        elif buy_ratio >= 0.58:
            ratio_score = 40
            ratio_sig = "MILD_BUY_FLOW"
        elif buy_ratio >= 0.52:
            ratio_score = 15
            ratio_sig = "SLIGHT_BUY"
        elif buy_ratio <= 0.25:
            ratio_score = -100  # Overwhelming selling pressure
            ratio_sig = "STRONG_SELL_FLOW"
        elif buy_ratio <= 0.35:
            ratio_score = -70
            ratio_sig = "SELL_FLOW"
        elif buy_ratio <= 0.42:
            ratio_score = -40
            ratio_sig = "MILD_SELL_FLOW"
        elif buy_ratio <= 0.48:
            ratio_score = -15
            ratio_sig = "SLIGHT_SELL"
        else:
            ratio_score = 0
            ratio_sig = "BALANCED"

        # ================================================================
        # Whale Order Modifier
        # ================================================================
        whale_modifier = 0
        whale_sig = "NO_WHALES"

        if large_buys > large_sells * 2 and large_buys >= 3:
            whale_modifier = 25   # Whales are buying
            whale_sig = "WHALE_BUYING"
        elif large_sells > large_buys * 2 and large_sells >= 3:
            whale_modifier = -25  # Whales are selling
            whale_sig = "WHALE_SELLING"
        elif large_buys > large_sells:
            whale_modifier = 10
            whale_sig = "MILD_WHALE_BUYING"
        elif large_sells > large_buys:
            whale_modifier = -10
            whale_sig = "MILD_WHALE_SELLING"

        # ================================================================
        # Final Score
        # ================================================================
        final_score = ratio_score + whale_modifier
        final_score = max(-100, min(100, final_score))
        direction = "BULLISH" if final_score > 15 else "BEARISH" if final_score < -15 else "NEUTRAL"

        return {
            "score": final_score,
            "direction": direction,
            "signals": {
                "buy_sell_ratio": {
                    "buy_ratio": buy_ratio,
                    "signal": ratio_sig,
                    "score": ratio_score
                },
                "whale_activity": {
                    "large_buys": large_buys,
                    "large_sells": large_sells,
                    "signal": whale_sig,
                    "modifier": whale_modifier
                }
            },
            "raw": flow
        }

    except Exception as e:
        return {
            "score": 0,
            "direction": "NEUTRAL",
            "signals": {},
            "error": str(e)
        }
