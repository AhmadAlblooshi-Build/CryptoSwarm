"""
Upgraded Sentiment Agent
Sources:
1. Fear & Greed Index — macro sentiment backdrop (free, no key)
2. Fear & Greed 7-day trend — is sentiment improving or deteriorating?
3. CoinGecko trending — which coins are hot right now (free, no key)
4. Market cap momentum — is total market growing or shrinking?
5. Pair-specific momentum — is THIS coin gaining momentum vs the market?

All sources are free with no API keys required.
CoinGecko has a 30 req/min limit — use caching aggressively.

For meme coins:
- Check if pair appears in CoinGecko trending list
- Trending meme coin = strong bullish signal
- Falling out of trending = bearish signal
"""

import requests
import time

_cache = {}


def _cached_get(url: str, cache_seconds: int = 300) -> dict:
    now = time.time()
    if url in _cache and now - _cache[url]['time'] < cache_seconds:
        return _cache[url]['data']
    try:
        r = requests.get(url, timeout=8, headers={'User-Agent': 'CryptoSwarmBot/1.0'})
        if r.status_code == 200:
            data = r.json()
            _cache[url] = {'data': data, 'time': now}
            return data
        return None
    except:
        return None


def _get_fear_greed() -> dict:
    """Returns current and 7-day Fear & Greed data"""
    data = _cached_get("https://api.alternative.me/fng/?limit=7", cache_seconds=3600)
    if not data or 'data' not in data:
        return {"current": 50, "week_ago": 50, "trend": 0}

    values = [int(d['value']) for d in data['data']]
    current = values[0] if values else 50
    week_ago = values[-1] if len(values) >= 7 else current
    trend = current - week_ago  # Positive = improving sentiment

    return {"current": current, "week_ago": week_ago, "trend": trend}


def _get_trending_coins() -> list:
    """Returns list of currently trending coin symbols from CoinGecko"""
    data = _cached_get("https://api.coingecko.com/api/v3/search/trending", cache_seconds=300)
    if not data or 'coins' not in data:
        return []

    trending_symbols = []
    for coin in data['coins']:
        item = coin.get('item', {})
        symbol = item.get('symbol', '').upper()
        trending_symbols.append(symbol)

    return trending_symbols


def _get_global_market() -> dict:
    """Returns global market data"""
    data = _cached_get("https://api.coingecko.com/api/v3/global", cache_seconds=300)
    if not data or 'data' not in data:
        return {"market_cap_change_24h": 0, "btc_dominance": 50}

    return {
        "market_cap_change_24h": data['data'].get('market_cap_change_percentage_24h_usd', 0),
        "btc_dominance": data['data'].get('market_cap_percentage', {}).get('btc', 50),
        "total_market_cap": data['data'].get('total_market_cap', {}).get('usd', 0),
        "total_volume_24h": data['data'].get('total_volume', {}).get('usd', 0)
    }


def _get_pair_coingecko_data(pair: str) -> dict:
    """Get pair-specific data from CoinGecko"""
    # Map Binance pair to CoinGecko ID
    COIN_MAP = {
        'BTCUSDT': 'bitcoin',
        'ETHUSDT': 'ethereum',
        'BNBUSDT': 'binancecoin',
        'SOLUSDT': 'solana',
        'ADAUSDT': 'cardano',
        'AVAXUSDT': 'avalanche-2',
        'DOTUSDT': 'polkadot',
        'LINKUSDT': 'chainlink',
        'MATICUSDT': 'matic-network',
        'XRPUSDT': 'ripple',
        'NEARUSDT': 'near',
        'ATOMUSDT': 'cosmos',
        'DOGEUSDT': 'dogecoin',
        'PEPEUSDT': 'pepe',
        'WIFUSDT': 'dogwifcoin',
        'INJUSDT': 'injective-protocol',
        'SUIUSDT': 'sui',
        'APTUSDT': 'aptos',
        'ARBUSDT': 'arbitrum',
        'OPUSDT': 'optimism',
        'UNIUSDT': 'uniswap',
        'LDOUSDT': 'lido-dao',
        'AAVEUSDT': 'aave',
        'RUNEUSDT': 'thorchain',
        'RENDERUSDT': 'render-token',
        'TAOUSDT': 'bittensor',
        'KASUSDT': 'kaspa',
        'WLDUSDT': 'worldcoin-org',
        'SANDUSDT': 'the-sandbox',
        'AXSUSDT': 'axie-infinity',
        'GMTUSDT': 'stepn',
        'CRVUSDT': 'curve-dao-token',
        'MKRUSDT': 'maker',
        'HBARUSDT': 'hedera-hashgraph',
        'ICPUSDT': 'internet-computer',
        'EGLDUSDT': 'elrond-erd-2',
        'ALGOUSDT': 'algorand',
        'SEIUSDT': 'sei-network',
        'TIAUSDT': 'celestia',
        'FETUSDT': 'fetch-ai',
    }

    coin_id = COIN_MAP.get(pair)
    if not coin_id:
        return {}

    data = _cached_get(
        f"https://api.coingecko.com/api/v3/coins/{coin_id}?localization=false&tickers=false&market_data=true&community_data=false&developer_data=false",
        cache_seconds=300
    )

    if not data or 'market_data' not in data:
        return {}

    md = data['market_data']
    return {
        "price_change_1h": md.get('price_change_percentage_1h_in_currency', {}).get('usd', 0),
        "price_change_24h": md.get('price_change_percentage_24h', 0),
        "price_change_7d": md.get('price_change_percentage_7d', 0),
        "volume_24h": md.get('total_volume', {}).get('usd', 0),
        "market_cap_rank": data.get('market_cap_rank', 999),
    }


MEME_COINS = ['PEPEUSDT', 'WIFUSDT', 'DOGEUSDT', 'BONKUSDT', 'SHIBUSDT']


def analyze(pair: str, config) -> dict:
    try:
        scores = {}

        # ================================================================
        # Signal 1: Fear & Greed + Trend (30% weight)
        # ================================================================
        fg = _get_fear_greed()
        current_fg = fg['current']
        fg_trend = fg['trend']

        MEME = pair in MEME_COINS

        if MEME:
            # Meme coins: momentum mode — follow the sentiment
            if current_fg >= 75 and fg_trend > 5:
                fg_score = 80   # High greed + rising = meme coins pumping
                fg_sig = "EUPHORIA_BUY"
            elif current_fg >= 60:
                fg_score = 40
                fg_sig = "GREED_MOMENTUM"
            elif current_fg <= 20 and fg_trend < -5:
                fg_score = -80  # Extreme fear + falling = meme coins dumping
                fg_sig = "PANIC_SELL"
            elif current_fg <= 35:
                fg_score = -40
                fg_sig = "FEAR_MOMENTUM"
            else:
                fg_score = fg_trend * 2  # Trend-based score in neutral zone
                fg_sig = "NEUTRAL_MOMENTUM"
        else:
            # Standard pairs: contrarian mode
            if current_fg <= 15 and fg_trend < -10:
                fg_score = 100  # Extreme fear + rapidly falling = max contrarian buy
                fg_sig = "EXTREME_FEAR_BUY"
            elif current_fg <= 25:
                fg_score = 60
                fg_sig = "FEAR_BUY"
            elif current_fg <= 40:
                fg_score = 25
                fg_sig = "MILD_FEAR_BUY"
            elif current_fg >= 85 and fg_trend > 10:
                fg_score = -100  # Extreme greed + rapidly rising = max contrarian sell
                fg_sig = "EXTREME_GREED_SELL"
            elif current_fg >= 75:
                fg_score = -60
                fg_sig = "GREED_SELL"
            elif current_fg >= 60:
                fg_score = -25
                fg_sig = "MILD_GREED_SELL"
            else:
                fg_score = 0
                fg_sig = "NEUTRAL"

        scores['fear_greed'] = {
            "current": current_fg,
            "trend": fg_trend,
            "signal": fg_sig,
            "score": fg_score
        }

        # ================================================================
        # Signal 2: CoinGecko Trending (25% weight — meme coins only)
        # ================================================================
        trending_score = 0
        trending_sig = "NOT_TRENDING"

        if MEME:
            trending_coins = _get_trending_coins()
            # Extract the base coin symbol
            base_symbol = pair.replace('USDT', '').replace('BUSD', '')

            if base_symbol in trending_coins:
                position = trending_coins.index(base_symbol)
                if position <= 2:
                    trending_score = 80   # Top 3 trending = very bullish
                    trending_sig = "TOP_TRENDING"
                elif position <= 5:
                    trending_score = 50
                    trending_sig = "TRENDING"
                else:
                    trending_score = 25
                    trending_sig = "MILDLY_TRENDING"
            else:
                trending_score = -20    # Not trending = slight bearish for meme
                trending_sig = "NOT_TRENDING"
        else:
            # For non-meme coins — trending doesn't matter as much
            trending_coins = _get_trending_coins()
            base_symbol = pair.replace('USDT', '')
            if base_symbol in trending_coins:
                trending_score = 20
                trending_sig = "TRENDING"

        scores['trending'] = {
            "signal": trending_sig,
            "score": trending_score
        }

        # ================================================================
        # Signal 3: Global Market Momentum (25% weight)
        # ================================================================
        global_data = _get_global_market()
        mkt_chg = global_data.get('market_cap_change_24h', 0)
        btc_dom = global_data.get('btc_dominance', 50)

        # Market cap change score
        if mkt_chg > 8:
            mkt_score = 70
        elif mkt_chg > 4:
            mkt_score = 45
        elif mkt_chg > 2:
            mkt_score = 25
        elif mkt_chg > 0.5:
            mkt_score = 10
        elif mkt_chg < -8:
            mkt_score = -70
        elif mkt_chg < -4:
            mkt_score = -45
        elif mkt_chg < -2:
            mkt_score = -25
        elif mkt_chg < -0.5:
            mkt_score = -10
        else:
            mkt_score = 0

        # BTC dominance modifier — rising dominance = bad for alts
        if pair != 'BTCUSDT' and btc_dom > 58:
            mkt_score -= 15   # High BTC dominance = altcoins weak
        elif pair != 'BTCUSDT' and btc_dom < 42:
            mkt_score += 15   # Low BTC dominance = altcoin season

        scores['market_momentum'] = {
            "market_cap_change_24h": round(mkt_chg, 2),
            "btc_dominance": round(btc_dom, 1),
            "score": mkt_score
        }

        # ================================================================
        # Signal 4: Pair-Specific Momentum (20% weight)
        # ================================================================
        pair_data = _get_pair_coingecko_data(pair)
        pair_score = 0
        pair_sig = "NEUTRAL"

        if pair_data:
            chg_1h = pair_data.get('price_change_1h', 0)
            chg_24h = pair_data.get('price_change_24h', 0)

            # 1h momentum
            if chg_1h > 5:
                pair_score += 50
                pair_sig = "STRONG_1H_BULLISH"
            elif chg_1h > 2:
                pair_score += 30
                pair_sig = "1H_BULLISH"
            elif chg_1h > 0.5:
                pair_score += 10
                pair_sig = "MILD_1H_BULLISH"
            elif chg_1h < -5:
                pair_score -= 50
                pair_sig = "STRONG_1H_BEARISH"
            elif chg_1h < -2:
                pair_score -= 30
                pair_sig = "1H_BEARISH"
            elif chg_1h < -0.5:
                pair_score -= 10
                pair_sig = "MILD_1H_BEARISH"

            # 24h momentum adds context
            if chg_24h > 10:
                pair_score += 20
            elif chg_24h > 5:
                pair_score += 10
            elif chg_24h < -10:
                pair_score -= 20
            elif chg_24h < -5:
                pair_score -= 10

            pair_score = max(-100, min(100, pair_score))

        scores['pair_momentum'] = {
            "price_change_1h": pair_data.get('price_change_1h', 0),
            "price_change_24h": pair_data.get('price_change_24h', 0),
            "signal": pair_sig,
            "score": pair_score
        }

        # ================================================================
        # Final Weighted Score
        # ================================================================
        if MEME:
            # Meme coins: trending matters a lot
            weights = {
                'fear_greed': 0.25,
                'trending': 0.30,      # Trending is most important for meme coins
                'market_momentum': 0.20,
                'pair_momentum': 0.25,
            }
        else:
            weights = {
                'fear_greed': 0.35,
                'trending': 0.10,
                'market_momentum': 0.30,
                'pair_momentum': 0.25,
            }

        final_score = round(
            scores['fear_greed']['score'] * weights['fear_greed'] +
            scores['trending']['score'] * weights['trending'] +
            scores['market_momentum']['score'] * weights['market_momentum'] +
            scores['pair_momentum']['score'] * weights['pair_momentum']
        )

        final_score = max(-100, min(100, final_score))
        direction = "BULLISH" if final_score > 15 else "BEARISH" if final_score < -15 else "NEUTRAL"

        return {
            "score": final_score,
            "direction": direction,
            "signals": scores,
            "is_meme_coin": MEME
        }

    except Exception as e:
        return {
            "score": 0,
            "direction": "NEUTRAL",
            "signals": {},
            "error": str(e)
        }
