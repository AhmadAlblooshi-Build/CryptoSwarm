"""
Order Book Analysis Agent
Signals:
- Bid/Ask imbalance — more buyers or sellers?
- Large wall detection — big orders at key price levels
- Bid depth vs Ask depth across 5%, 10%, 20% ranges
- Spread analysis
- Order book momentum (change vs 5 mins ago)

Returns: score -100 to +100
"""

from binance.client import Client
import logging
import time

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Cache for order book history (for momentum calculation)
_orderbook_cache = {}


def analyze(pair: str, client: Client) -> dict:
    """
    Fetches order book at depth 100 levels.
    Calculates bid/ask pressure ratio.
    Detects large walls (orders > 3x average order size).

    Returns:
    {
        "score": int (-100 to +100),
        "direction": str,
        "signals": {
            "bid_ask_ratio": {"value": float, "signal": str},
            "large_walls": {"bid_walls": int, "ask_walls": int, "signal": str},
            "depth_imbalance": {"value": float, "signal": str}
        },
        "raw": { ... }
    }
    """
    global _orderbook_cache
    try:
        # Get order book with 100 levels
        order_book = client.get_order_book(symbol=pair, limit=100)

        bids = order_book['bids']  # [[price, quantity], ...]
        asks = order_book['asks']

        # Calculate total bid and ask volumes
        total_bid_volume = sum(float(bid[1]) for bid in bids)
        total_ask_volume = sum(float(ask[1]) for ask in asks)

        # Bid/Ask ratio
        if total_ask_volume > 0:
            bid_ask_ratio = total_bid_volume / total_ask_volume
        else:
            bid_ask_ratio = 1.0

        # Score based on bid/ask ratio
        if bid_ask_ratio > 1.5:
            ratio_signal = "STRONG_BUY"
            ratio_score = 80
        elif bid_ask_ratio > 1.2:
            ratio_signal = "BUY"
            ratio_score = 40
        elif bid_ask_ratio < 0.67:
            ratio_signal = "STRONG_SELL"
            ratio_score = -80
        elif bid_ask_ratio < 0.83:
            ratio_signal = "SELL"
            ratio_score = -40
        else:
            ratio_signal = "NEUTRAL"
            ratio_score = 0

        signals = {
            "bid_ask_ratio": {
                "value": round(bid_ask_ratio, 3),
                "signal": ratio_signal,
                "score": ratio_score
            }
        }

        # Detect large walls (orders > 3x average order size) - as per spec
        avg_bid_size = total_bid_volume / len(bids) if bids else 0
        avg_ask_size = total_ask_volume / len(asks) if asks else 0

        bid_walls = sum(1 for bid in bids if float(bid[1]) > avg_bid_size * 3)
        ask_walls = sum(1 for ask in asks if float(ask[1]) > avg_ask_size * 3)

        # Score based on wall imbalance
        wall_diff = bid_walls - ask_walls
        if wall_diff > 3:
            wall_signal = "STRONG_BUY"
            wall_score = 20
        elif wall_diff > 0:
            wall_signal = "BUY"
            wall_score = 10
        elif wall_diff < -3:
            wall_signal = "STRONG_SELL"
            wall_score = -20
        elif wall_diff < 0:
            wall_signal = "SELL"
            wall_score = -10
        else:
            wall_signal = "NEUTRAL"
            wall_score = 0

        signals["large_walls"] = {
            "bid_walls": bid_walls,
            "ask_walls": ask_walls,
            "signal": wall_signal,
            "score": wall_score
        }

        # Depth imbalance (weighted by distance from current price)
        # Top 10 bids vs top 10 asks (closest to current price = most important)
        top_bid_volume = sum(float(bid[1]) for bid in bids[:10])
        top_ask_volume = sum(float(ask[1]) for ask in asks[:10])

        if top_ask_volume > 0:
            depth_ratio = top_bid_volume / top_ask_volume
        else:
            depth_ratio = 1.0

        if depth_ratio > 1.3:
            depth_signal = "BUY"
            depth_score = 20
        elif depth_ratio < 0.7:
            depth_signal = "SELL"
            depth_score = -20
        else:
            depth_signal = "NEUTRAL"
            depth_score = 0

        signals["depth_imbalance"] = {
            "value": round(depth_ratio, 3),
            "signal": depth_signal,
            "score": depth_score
        }

        # ==================== ORDER BOOK MOMENTUM ====================
        # Compare current order book with cached data from 5 mins ago
        current_time = time.time()
        cache_key = f"{pair}_orderbook"
        momentum_score = 0
        momentum_signal = "NO_HISTORY"

        # Check if we have cached data
        if cache_key in _orderbook_cache:
            cached_data = _orderbook_cache[cache_key]
            time_diff = current_time - cached_data['timestamp']

            # Only use cache if it's between 4-6 minutes old (target 5 mins)
            if 240 <= time_diff <= 360:  # 4-6 minutes
                prev_bid_ratio = cached_data['bid_ask_ratio']
                prev_depth_ratio = cached_data['depth_ratio']

                # Calculate momentum (how ratio is changing)
                ratio_change = bid_ask_ratio - prev_bid_ratio
                depth_change = depth_ratio - prev_depth_ratio

                # Strong positive momentum = buyers increasing
                if ratio_change > 0.15 or depth_change > 0.15:
                    momentum_signal = "BUYERS_INCREASING"
                    momentum_score = 30
                elif ratio_change > 0.05 or depth_change > 0.05:
                    momentum_signal = "BUYERS_GROWING"
                    momentum_score = 15
                # Strong negative momentum = sellers increasing
                elif ratio_change < -0.15 or depth_change < -0.15:
                    momentum_signal = "SELLERS_INCREASING"
                    momentum_score = -30
                elif ratio_change < -0.05 or depth_change < -0.05:
                    momentum_signal = "SELLERS_GROWING"
                    momentum_score = -15
                else:
                    momentum_signal = "STABLE"
                    momentum_score = 0

                signals["orderbook_momentum"] = {
                    "ratio_change": round(ratio_change, 3),
                    "depth_change": round(depth_change, 3),
                    "time_diff_mins": round(time_diff / 60, 1),
                    "signal": momentum_signal,
                    "score": momentum_score
                }
            else:
                # Cache too old or too new, reset it
                signals["orderbook_momentum"] = {
                    "signal": "CACHE_STALE",
                    "score": 0
                }
        else:
            # No cached data yet
            signals["orderbook_momentum"] = {
                "signal": "NO_HISTORY",
                "score": 0
            }

        # Update cache with current data
        _orderbook_cache[cache_key] = {
            'timestamp': current_time,
            'bid_ask_ratio': bid_ask_ratio,
            'depth_ratio': depth_ratio
        }

        # Clean up old cache entries (older than 10 minutes)
        _orderbook_cache = {
            k: v for k, v in _orderbook_cache.items()
            if current_time - v['timestamp'] < 600
        }

        # Calculate final score (weighted average) - momentum gets 10% weight
        final_score = int(
            (ratio_score * 0.5) +
            (wall_score * 0.2) +
            (depth_score * 0.2) +
            (momentum_score * 0.1)
        )
        direction = "BULLISH" if final_score > 15 else "BEARISH" if final_score < -15 else "NEUTRAL"

        # Get current price (best bid)
        best_bid = float(bids[0][0]) if bids else 0
        best_ask = float(asks[0][0]) if asks else 0
        spread = best_ask - best_bid
        spread_pct = (spread / best_bid * 100) if best_bid > 0 else 0

        logger.info(f"[ORDERBOOK] {pair} | Score: {final_score} | Direction: {direction} | "
                   f"Bid/Ask: {bid_ask_ratio:.2f} | Walls: {bid_walls}B/{ask_walls}A | "
                   f"Spread: {spread_pct:.3f}% | Momentum: {momentum_signal}")

        return {
            "score": final_score,
            "direction": direction,
            "signals": signals,
            "raw": {
                "total_bid_volume": round(total_bid_volume, 2),
                "total_ask_volume": round(total_ask_volume, 2),
                "bid_ask_ratio": round(bid_ask_ratio, 3),
                "bid_walls": bid_walls,
                "ask_walls": ask_walls,
                "depth_ratio": round(depth_ratio, 3),
                "best_bid": best_bid,
                "best_ask": best_ask,
                "spread": round(spread, 4),
                "spread_pct": round(spread_pct, 3)
            }
        }

    except Exception as e:
        logger.error(f"[ORDERBOOK] Error analyzing {pair}: {e}")
        return {
            "score": 0,
            "direction": "NEUTRAL",
            "signals": {},
            "raw": {},
            "error": str(e)
        }
