"""
Macro & Market Structure Agent
Signals:
1. Funding rate (perpetual futures) — from Binance API
   - Positive funding → longs paying shorts → market overleveraged long → mean reversion risk
   - Very positive (>0.05%) → strong sell signal (squeeze incoming)
   - Very negative (<-0.03%) → strong buy signal (short squeeze incoming)

2. Open Interest change
   - Rising price + rising OI → strong trend confirmation
   - Rising price + falling OI → weak move, likely reversal
   - Falling price + rising OI → strong downtrend
   - Falling price + falling OI → capitulation, possible bottom

3. BTC Dominance trend (fetch from CoinGecko free API)
   - Rising BTC dominance → bad for altcoins
   - Falling BTC dominance → altcoin season

4. Long/Short Ratio from Binance
   - client.futures_global_long_short_account_ratio
   - Extreme long ratio (>0.7) → contrarian bearish
   - Extreme short ratio (>0.7) → contrarian bullish

5. Liquidation data
   - Large liquidations happened recently → volatility spike, wait
   - No liquidations → market stable

Implementation weights:
- Funding rate: 35%
- Open interest: 25%
- Long/short ratio: 25%
- BTC dominance: 15%

Returns: score -100 to +100 with full breakdown
"""

from binance.client import Client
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


def analyze(pair: str, client: Client, config) -> dict:
    """
    Analyze macro market structure

    Args:
        pair: Trading pair (e.g., BTCUSDT)
        client: Binance client
        config: Config object

    Returns:
        Dict with score -100 to +100 and breakdown
    """
    try:
        signals = {}
        weighted_score = 0

        # ==================== FUNDING RATE ====================
        try:
            funding_rate_data = client.futures_funding_rate(symbol=pair, limit=1)

            if funding_rate_data and len(funding_rate_data) > 0:
                funding_rate = float(funding_rate_data[0]['fundingRate']) * 100  # Convert to percentage

                # PHASE1 FIX: More aggressive funding rate scoring
                if funding_rate > 0.08:
                    funding_score = -100  # Extremely overleveraged long — squeeze incoming
                    funding_signal = "EXTREME_OVERLEVERAGED_SELL"
                elif funding_rate > 0.04:
                    funding_score = -70
                    funding_signal = "OVERLEVERAGED_SELL"
                elif funding_rate > 0.01:
                    funding_score = -30
                    funding_signal = "POSITIVE_FUNDING_SELL"
                elif funding_rate < -0.06:
                    funding_score = 100   # Extremely overleveraged short — squeeze incoming
                    funding_signal = "EXTREME_SHORT_SQUEEZE_BUY"
                elif funding_rate < -0.03:
                    funding_score = 70
                    funding_signal = "SHORT_SQUEEZE_BUY"
                elif funding_rate < -0.01:
                    funding_score = 30
                    funding_signal = "NEGATIVE_FUNDING_BUY"
                else:
                    funding_score = 0     # Balanced — neutral
                    funding_signal = "NEUTRAL"

                signals["funding_rate"] = {
                    "value": round(funding_rate, 4),
                    "signal": funding_signal,
                    "score": funding_score,
                    "weight": 0.35
                }

                weighted_score += funding_score * 0.35

                logger.info(f"[MACRO] Funding Rate: {funding_rate:.4f}% | Signal: {funding_signal}")

        except Exception as e:
            logger.warning(f"[MACRO] Failed to fetch funding rate: {e}")
            signals["funding_rate"] = {"error": str(e), "score": 0, "weight": 0.35}

        # ==================== OPEN INTEREST ====================
        try:
            # Get current open interest
            oi_data = client.futures_open_interest(symbol=pair)
            current_oi = float(oi_data['openInterest'])

            # Get historical OI to compare (simple approach: compare with recent candles)
            oi_hist = client.futures_open_interest_hist(symbol=pair, period='5m', limit=10)

            if len(oi_hist) > 5:
                prev_oi = float(oi_hist[-5]['sumOpenInterest'])
                oi_change_pct = ((current_oi - prev_oi) / prev_oi) * 100 if prev_oi > 0 else 0

                # Get price change
                recent_klines = client.futures_klines(symbol=pair, interval='3m', limit=5)
                old_price = float(recent_klines[0][4])  # Close price 5 candles ago
                current_price = float(recent_klines[-1][4])
                price_change_pct = ((current_price - old_price) / old_price) * 100

                # PHASE1 FIX: More aggressive OI divergence scoring
                if price_change_pct > 0.5 and oi_change_pct > 0.5:
                    oi_score = 60    # Strong bullish — price AND OI rising with conviction
                    oi_signal = "TREND_CONFIRMATION_BUY"
                elif price_change_pct > 0 and oi_change_pct > 0:
                    oi_score = 30    # Mild bullish
                    oi_signal = "BULLISH_MOMENTUM"
                elif price_change_pct > 0 and oi_change_pct < 0:
                    oi_score = -30   # Weak move — price up but OI falling
                    oi_signal = "WEAK_RALLY_SELL"
                elif price_change_pct < -0.5 and oi_change_pct > 0.5:
                    oi_score = -80   # STRONG BEARISH — price falling AND OI rising with conviction
                    oi_signal = "STRONG_DOWNTREND_SELL"
                elif price_change_pct < 0 and oi_change_pct > 0:
                    oi_score = -50   # Bearish momentum building
                    oi_signal = "BEARISH_MOMENTUM"
                elif price_change_pct < 0 and oi_change_pct < 0:
                    oi_score = 30    # Capitulation — potential bottom
                    oi_signal = "CAPITULATION_BUY"
                else:
                    oi_score = 0
                    oi_signal = "NEUTRAL"

                signals["open_interest"] = {
                    "current_oi": current_oi,
                    "oi_change_pct": round(oi_change_pct, 2),
                    "price_change_pct": round(price_change_pct, 2),
                    "signal": oi_signal,
                    "score": oi_score,
                    "weight": 0.25
                }

                weighted_score += oi_score * 0.25

                logger.info(f"[MACRO] OI Change: {oi_change_pct:+.2f}% | Price Change: {price_change_pct:+.2f}% | "
                           f"Signal: {oi_signal}")

        except Exception as e:
            logger.warning(f"[MACRO] Failed to fetch open interest: {e}")
            signals["open_interest"] = {"error": str(e), "score": 0, "weight": 0.25}

        # ==================== LONG/SHORT RATIO ====================
        # Note: Binance client doesn't support futures_global_long_short_account_ratio
        # Using neutral score for this signal
        try:
            ls_ratio = 1.0  # Neutral - method not available
            ls_signal = "NEUTRAL"
            ls_score = 0

            # Disabled - API method not available in python-binance
            if False:
                ls_ratio_data = client.futures_global_long_short_account_ratio(symbol=pair, period='5m', limit=1)

                if ls_ratio_data and len(ls_ratio_data) > 0:
                    long_account = float(ls_ratio_data[0]['longAccount'])
                    short_account = float(ls_ratio_data[0]['shortAccount'])
                    ls_ratio = float(ls_ratio_data[0]['longShortRatio'])

                # PHASE1 FIX: More aggressive long/short ratio scoring
                long_pct = ls_ratio / (1 + ls_ratio)

                if long_pct > 0.70:
                    ls_score = -100  # Crowd massively long = contrarian strong sell
                    ls_signal = "EXTREME_OVERLEVERAGED_LONG_SELL"
                elif long_pct > 0.62:
                    ls_score = -70
                    ls_signal = "OVERLEVERAGED_LONG_SELL"
                elif long_pct > 0.55:
                    ls_score = -40
                    ls_signal = "HIGH_LONG_CAUTION"
                elif long_pct < 0.30:
                    ls_score = 100   # Crowd massively short = contrarian strong buy
                    ls_signal = "EXTREME_OVERLEVERAGED_SHORT_BUY"
                elif long_pct < 0.38:
                    ls_score = 70
                    ls_signal = "OVERLEVERAGED_SHORT_BUY"
                elif long_pct < 0.45:
                    ls_score = 40
                    ls_signal = "HIGH_SHORT_BUY"
                else:
                    ls_score = 0
                    ls_signal = "BALANCED"

                signals["long_short_ratio"] = {
                    "ratio": round(ls_ratio, 3),
                    "long_account": round(long_account, 3),
                    "short_account": round(short_account, 3),
                    "signal": ls_signal,
                    "score": ls_score,
                    "weight": 0.25
                }

                weighted_score += ls_score * 0.25

                logger.info(f"[MACRO] Long/Short Ratio: {ls_ratio:.3f} | Signal: {ls_signal}")

        except Exception as e:
            logger.warning(f"[MACRO] Failed to fetch long/short ratio: {e}")
            signals["long_short_ratio"] = {"error": str(e), "score": 0, "weight": 0.25}

        # ==================== BTC DOMINANCE ====================
        try:
            # Fetch BTC dominance from CoinGecko (with 10-minute cache)
            current_time = time.time()
            cache_age = current_time - _coingecko_cache['timestamp']

            # Use cache if valid (not expired or recently failed with 429)
            if _coingecko_cache['data'] is not None and cache_age <= 600:
                # Cache hit - use cached data
                global_data = _coingecko_cache['data']
                logger.debug(f"[MACRO] Using cached CoinGecko data ({cache_age:.0f}s old)")
            else:
                # Cache miss or expired - try to fetch fresh data
                try:
                    response = requests.get("https://api.coingecko.com/api/v3/global", timeout=10)
                    response.raise_for_status()
                    global_data = response.json()
                    _coingecko_cache['data'] = global_data
                    _coingecko_cache['timestamp'] = current_time
                    logger.info(f"[MACRO] CoinGecko data refreshed (cache was {cache_age:.0f}s old)")
                except requests.exceptions.HTTPError as e:
                    if e.response.status_code == 429:
                        # Rate limited - extend cache timestamp to avoid hammering API
                        _coingecko_cache['timestamp'] = current_time
                        logger.warning(f"[MACRO] Rate limited (429), will retry in 10 minutes")
                        # If we have stale data, use it
                        if _coingecko_cache['data'] is not None:
                            global_data = _coingecko_cache['data']
                            logger.info(f"[MACRO] Using stale cached data due to rate limit")
                        else:
                            raise  # No cached data available, propagate error
                    else:
                        raise

            if 'data' in global_data and 'market_cap_percentage' in global_data['data']:
                btc_dominance = global_data['data']['market_cap_percentage'].get('btc', 50)

                # For altcoins: rising BTC dominance is bearish
                # For BTC: doesn't matter as much
                is_altcoin = "BTC" not in pair or pair == "BTCUSDT"

                if is_altcoin and btc_dominance > 55:
                    # High BTC dominance = bad for altcoins
                    dom_signal = "HIGH_BTC_DOM_ALTCOIN_WEAK"
                    dom_score = -40
                elif is_altcoin and btc_dominance < 45:
                    # Low BTC dominance = altcoin season
                    dom_signal = "LOW_BTC_DOM_ALTCOIN_STRONG"
                    dom_score = 40
                else:
                    # Neutral
                    dom_signal = "NEUTRAL"
                    dom_score = 0

                signals["btc_dominance"] = {
                    "value": round(btc_dominance, 2),
                    "signal": dom_signal,
                    "score": dom_score,
                    "weight": 0.15
                }

                weighted_score += dom_score * 0.15

                logger.info(f"[MACRO] BTC Dominance: {btc_dominance:.2f}% | Signal: {dom_signal}")

                # PHASE1 FIX: Add BTC correlation for altcoins
                if pair != 'BTCUSDT':
                    try:
                        btc_klines = client.futures_klines(symbol='BTCUSDT', interval='3m', limit=10)
                        btc_chg = (float(btc_klines[-1][4]) - float(btc_klines[0][4])) / float(btc_klines[0][4])

                        if btc_chg > 0.015:
                            btc_corr_score = 60
                            btc_corr_signal = "BTC_PUMPING_ALTCOIN_BOOST"
                        elif btc_chg > 0.007:
                            btc_corr_score = 35
                            btc_corr_signal = "BTC_UP_ALTCOIN_UP"
                        elif btc_chg > 0.002:
                            btc_corr_score = 15
                            btc_corr_signal = "BTC_SLIGHTLY_UP"
                        elif btc_chg < -0.015:
                            btc_corr_score = -60   # BTC dumping hard = alts dump harder
                            btc_corr_signal = "BTC_DUMPING_ALTCOIN_CRASH"
                        elif btc_chg < -0.007:
                            btc_corr_score = -35
                            btc_corr_signal = "BTC_DOWN_ALTCOIN_DOWN"
                        elif btc_chg < -0.002:
                            btc_corr_score = -15
                            btc_corr_signal = "BTC_SLIGHTLY_DOWN"
                        else:
                            btc_corr_score = 0
                            btc_corr_signal = "BTC_NEUTRAL"

                        signals["btc_correlation"] = {
                            "btc_change_pct": round(btc_chg * 100, 2),
                            "signal": btc_corr_signal,
                            "score": btc_corr_score,
                            "weight": 0.20
                        }
                        weighted_score += btc_corr_score * 0.20
                        logger.info(f"[MACRO] BTC Correlation: {btc_chg*100:.2f}% | Signal: {btc_corr_signal}")
                    except Exception as btc_err:
                        logger.warning(f"[MACRO] Failed to fetch BTC correlation: {btc_err}")
                        signals["btc_correlation"] = {"error": str(btc_err), "score": 0, "weight": 0}

        except Exception as e:
            logger.warning(f"[MACRO] Failed to fetch BTC dominance: {e}")
            signals["btc_dominance"] = {"error": str(e), "score": 0, "weight": 0.15}

        # ==================== LIQUIDATION DATA ====================
        # Check for recent liquidations - high liquidations = volatility spike
        try:
            # Get recent forced liquidation orders from Binance futures
            liq_data = client.futures_income_history(symbol=pair, incomeType='REALIZED_PNL', limit=50)

            # Alternative: Use force orders endpoint
            try:
                force_orders = client.futures_force_orders(symbol=pair, limit=20)

                if force_orders and len(force_orders) > 0:
                    # Calculate total liquidation volume in last 20 orders
                    total_liq_volume = sum(float(order.get('origQty', 0)) for order in force_orders)

                    # Count liquidations by side
                    long_liqs = sum(1 for order in force_orders if order.get('side') == 'SELL')  # Long liquidations
                    short_liqs = sum(1 for order in force_orders if order.get('side') == 'BUY')  # Short liquidations

                    liq_score = 0
                    liq_signal = "NO_LIQUIDATIONS"

                    # High liquidation activity = volatility spike, wait
                    if len(force_orders) > 10:
                        liq_signal = "HIGH_VOLATILITY_WAIT"
                        liq_score = 0  # Neutral/wait signal
                    elif long_liqs > short_liqs * 2:
                        # Mostly long liquidations = was bullish, now bearish
                        liq_signal = "LONG_SQUEEZE"
                        liq_score = -30
                    elif short_liqs > long_liqs * 2:
                        # Mostly short liquidations = was bearish, now bullish
                        liq_signal = "SHORT_SQUEEZE"
                        liq_score = 30
                    else:
                        liq_signal = "BALANCED_LIQUIDATIONS"
                        liq_score = 0

                    signals["liquidations"] = {
                        "total_orders": len(force_orders),
                        "long_liqs": long_liqs,
                        "short_liqs": short_liqs,
                        "signal": liq_signal,
                        "score": liq_score
                    }

                    # Add liquidation score to weighted total (small weight - informational)
                    weighted_score += liq_score * 0.05

                    logger.info(f"[MACRO] Liquidations: {len(force_orders)} orders | "
                               f"Long: {long_liqs} | Short: {short_liqs} | Signal: {liq_signal}")
                else:
                    signals["liquidations"] = {"signal": "NO_DATA", "score": 0}

            except Exception as e:
                # Liquidation endpoint might not be available for all pairs
                logger.debug(f"[MACRO] Force orders not available: {e}")
                signals["liquidations"] = {"error": "not_available", "score": 0}

        except Exception as e:
            logger.warning(f"[MACRO] Failed to fetch liquidation data: {e}")
            signals["liquidations"] = {"error": str(e), "score": 0}

        # ==================== CALCULATE FINAL SCORE ====================
        final_score = int(weighted_score)
        direction = "BULLISH" if final_score > 15 else "BEARISH" if final_score < -15 else "NEUTRAL"

        logger.info(f"[MACRO] {pair} | Final Score: {final_score} | Direction: {direction}")

        return {
            "score": final_score,
            "direction": direction,
            "signals": signals,
            "raw": {
                "weighted_score": weighted_score
            }
        }

    except Exception as e:
        logger.error(f"[MACRO] Error analyzing {pair}: {e}")
        return {
            "score": 0,
            "direction": "NEUTRAL",
            "signals": {},
            "raw": {},
            "error": str(e)
        }
