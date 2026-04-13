"""
On-Chain Intelligence Agent
Data sources (all free, no API keys required):
1. Fear & Greed Index — api.alternative.me/fng/
2. BTC Dominance & Market Cap — api.coingecko.com/api/v3/global

Signals:
- Fear & Greed MOMENTUM → falling F&G = bearish, rising F&G = bullish
- BTC dominance change → rising dominance = altcoin weakness

Returns: score -100 to +100

Implementation:
1. Fetch Fear & Greed: GET https://api.alternative.me/fng/?limit=2
   MOMENTUM-BASED SCORING (not contrarian):
   - Falling F&G (sentiment worsening) → BEARISH score (supports SHORT)
   - Rising F&G (sentiment improving) → BULLISH score (supports LONG)
   - Change magnitude:
     * ≥ 10 change → ±80 score (strong momentum)
     * ≥ 5 change → ±50 score (moderate momentum)
     * ≥ 2 change → ±25 score (slight momentum)
   - Extreme levels add context:
     * F&G ≤ 15 → -20 (capitulation risk)
     * F&G ≥ 85 → +20 (FOMO phase)

2. BTC Dominance: GET https://api.coingecko.com/api/v3/global
   - For altcoins: rising BTC dominance = bearish, falling = bullish
   - For BTC: neutral signal
"""

import requests
import logging
import time
from typing import Optional

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Cache for CoinGecko API (10 minute TTL to avoid rate limiting)
_coingecko_cache = {
    'data': None,
    'timestamp': 0
}


def _score_fear_greed_momentum(fg_current: int, fg_yesterday: int) -> dict:
    """
    Score Fear & Greed based on MOMENTUM and DIRECTION of change.

    Key insight: The DIRECTION of sentiment change is the signal, not the absolute level.
    - Falling F&G = bearish momentum = negative score (supports SHORT)
    - Rising F&G = bullish momentum = positive score (supports LONG)
    - Absolute level adds context but doesn't override momentum

    Returns: dict with momentum_score, level_score, and final_score
    """
    fg_change = fg_current - fg_yesterday

    # Momentum score based on direction and magnitude of change
    if fg_change <= -10:
        momentum_score = -80  # Rapidly falling = strong bearish momentum
    elif fg_change <= -5:
        momentum_score = -50
    elif fg_change <= -2:
        momentum_score = -25
    elif fg_change >= 10:
        momentum_score = 80   # Rapidly rising = strong bullish momentum
    elif fg_change >= 5:
        momentum_score = 50
    elif fg_change >= 2:
        momentum_score = 25
    else:
        momentum_score = 0    # Stable = neutral

    # Extreme level adds small context boost/drag
    if fg_current <= 15:
        level_score = -20  # Extreme fear = slight bearish lean (capitulation risk)
    elif fg_current >= 85:
        level_score = 20   # Extreme greed = slight bullish lean (FOMO phase)
    else:
        level_score = 0

    # Combined — momentum drives, level confirms
    final_score = momentum_score + level_score

    return {
        'momentum_score': momentum_score,
        'level_score': level_score,
        'final_score': final_score,
        'change': fg_change
    }


def analyze(pair: str, config) -> dict:
    """
    Analyze on-chain data and market sentiment

    Args:
        pair: Trading pair (e.g., BTCUSDT)
        config: Config object (not used anymore, kept for compatibility)

    Returns:
        Dict with score -100 to +100 and signal breakdown
    """
    try:
        signals = {}
        weighted_score = 0
        total_weight = 0

        # ==================== FEAR & GREED INDEX ====================
        try:
            response = requests.get("https://api.alternative.me/fng/?limit=2", timeout=10)
            response.raise_for_status()
            fng_data = response.json()

            if 'data' in fng_data and len(fng_data['data']) >= 2:
                today = fng_data['data'][0]
                yesterday = fng_data['data'][1]

                fng_current = int(today['value'])
                fng_yesterday = int(yesterday['value'])
                fng_classification = today['value_classification']

                # Use momentum-based scoring
                fg_result = _score_fear_greed_momentum(fng_current, fng_yesterday)
                fng_score = fg_result['final_score']
                fng_change = fg_result['change']
                momentum_score = fg_result['momentum_score']
                level_score = fg_result['level_score']

                # Signal classification based on final score
                if fng_score >= 60:
                    fng_signal = "STRONG_BULLISH_MOMENTUM"
                elif fng_score >= 30:
                    fng_signal = "BULLISH_MOMENTUM"
                elif fng_score >= 10:
                    fng_signal = "SLIGHT_BULLISH"
                elif fng_score <= -60:
                    fng_signal = "STRONG_BEARISH_MOMENTUM"
                elif fng_score <= -30:
                    fng_signal = "BEARISH_MOMENTUM"
                elif fng_score <= -10:
                    fng_signal = "SLIGHT_BEARISH"
                else:
                    fng_signal = "NEUTRAL"

                signals["fear_greed"] = {
                    "value": fng_current,
                    "classification": fng_classification,
                    "change_24h": fng_change,
                    "momentum_score": momentum_score,
                    "level_score": level_score,
                    "signal": fng_signal,
                    "score": fng_score,
                    "weight": 0.7
                }

                weighted_score += fng_score * 0.7
                total_weight += 0.7

                logger.info(f"[ONCHAIN] Fear & Greed: {fng_current} ({fng_classification}) | "
                           f"Change: {fng_change:+d} | Momentum: {momentum_score:+d} | Signal: {fng_signal}")
            elif 'data' in fng_data and len(fng_data['data']) == 1:
                # Fallback if we don't have yesterday's data - use neutral
                logger.warning(f"[ONCHAIN] Only 1 day of F&G data - using neutral score")
                signals["fear_greed"] = {"value": int(fng_data['data'][0]['value']), "score": 0, "weight": 0}

        except Exception as e:
            logger.warning(f"[ONCHAIN] Failed to fetch Fear & Greed Index: {e}")
            signals["fear_greed"] = {"error": str(e), "score": 0, "weight": 0}

        # ==================== BTC DOMINANCE ====================
        try:
            # Fetch BTC dominance from CoinGecko (with 10-minute cache)
            current_time = time.time()
            cache_age = current_time - _coingecko_cache['timestamp']

            # Use cache if valid (not expired or recently failed with 429)
            if _coingecko_cache['data'] is not None and cache_age <= 600:
                # Cache hit - use cached data
                global_data = _coingecko_cache['data']
                logger.debug(f"[ONCHAIN] Using cached CoinGecko data ({cache_age:.0f}s old)")
            else:
                # Cache miss or expired - try to fetch fresh data
                try:
                    response = requests.get("https://api.coingecko.com/api/v3/global", timeout=10)
                    response.raise_for_status()
                    global_data = response.json()
                    _coingecko_cache['data'] = global_data
                    _coingecko_cache['timestamp'] = current_time
                    logger.info(f"[ONCHAIN] CoinGecko data refreshed (cache was {cache_age:.0f}s old)")
                except requests.exceptions.HTTPError as e:
                    if e.response.status_code == 429:
                        # Rate limited - extend cache timestamp to avoid hammering API
                        _coingecko_cache['timestamp'] = current_time
                        logger.warning(f"[ONCHAIN] Rate limited (429), will retry in 10 minutes")
                        # If we have stale data, use it
                        if _coingecko_cache['data'] is not None:
                            global_data = _coingecko_cache['data']
                            logger.info(f"[ONCHAIN] Using stale cached data due to rate limit")
                        else:
                            raise  # No cached data available, propagate error
                    else:
                        raise

            if 'data' in global_data and 'market_cap_percentage' in global_data['data']:
                btc_dominance = global_data['data']['market_cap_percentage'].get('btc', 50)

                # For altcoins: rising BTC dominance is bearish
                # For BTC: doesn't matter as much
                is_btc = "BTC" in pair and pair != "BTCUSDT"
                is_altcoin = "BTC" not in pair or pair == "BTCUSDT"

                if is_altcoin and btc_dominance > 55:
                    # High BTC dominance = bad for altcoins
                    dom_signal = "HIGH_BTC_DOM_ALTCOIN_WEAK"
                    dom_score = -60
                elif is_altcoin and btc_dominance < 45:
                    # Low BTC dominance = altcoin season
                    dom_signal = "LOW_BTC_DOM_ALTCOIN_STRONG"
                    dom_score = 60
                else:
                    # Neutral or BTC pair
                    dom_signal = "NEUTRAL"
                    dom_score = 0

                signals["btc_dominance"] = {
                    "value": round(btc_dominance, 2),
                    "signal": dom_signal,
                    "score": dom_score,
                    "weight": 0.3
                }

                weighted_score += dom_score * 0.3
                total_weight += 0.3

                logger.info(f"[ONCHAIN] BTC Dominance: {btc_dominance:.2f}% | Signal: {dom_signal}")

        except Exception as e:
            logger.warning(f"[ONCHAIN] Failed to fetch BTC dominance: {e}")
            signals["btc_dominance"] = {"error": str(e), "score": 0, "weight": 0}

        # ==================== CALCULATE FINAL SCORE ====================
        if total_weight > 0:
            final_score = int(weighted_score / total_weight)
        else:
            final_score = 0

        direction = "BULLISH" if final_score > 15 else "BEARISH" if final_score < -15 else "NEUTRAL"

        logger.info(f"[ONCHAIN] {pair} | Final Score: {final_score} | Direction: {direction}")

        return {
            "score": final_score,
            "direction": direction,
            "signals": signals,
            "raw": {
                "total_weight": total_weight,
                "weighted_score": weighted_score
            }
        }

    except Exception as e:
        logger.error(f"[ONCHAIN] Error analyzing {pair}: {e}")
        return {
            "score": 0,
            "direction": "NEUTRAL",
            "signals": {},
            "raw": {},
            "error": str(e)
        }
