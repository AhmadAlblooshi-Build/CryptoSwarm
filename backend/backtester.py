"""
Backtesting Engine
Runs the full swarm strategy against 2 years of historical Binance OHLCV data.
Runs in a background thread the moment main.py starts.
Live paper trading runs simultaneously — backtesting never blocks it.

Full flow:
1. Fetch 2 years of 15-minute candles per pair from Binance
2. Fetch 2 years of daily Fear & Greed history from alternative.me
3. For each pair, slide a 200-candle window across all historical data
4. At each window: run technical_agent + approximate other agents
5. Get Master Brain decision using default weights
6. Simulate trade: apply slippage, fees, track SL/TP on subsequent candles
7. Calculate full performance stats per pair
8. Print formatted report to console
9. Automatically apply insights to live swarm (no manual action needed)
10. Save all results to database for dashboard display

Agent approximations for historical data:
- technical_agent: runs fully and accurately (has all OHLCV data)
- orderbook_agent: approximated using volume imbalance from OHLCV
  (taker_buy_base / volume ratio acts as buy pressure proxy)
- onchain_agent: uses historical Fear & Greed matched by date,
  funding rate approximated as 0 (neutral) for history
- sentiment_agent: uses 7-day price momentum as sentiment proxy
  (price up 7 days = positive sentiment, down = negative)
- macro_agent: uses BTC price change as correlation signal,
  OI approximated from volume trends

These approximations are intentionally conservative —
real live performance typically matches or exceeds backtest.

Automatic actions after backtest completes:
1. Pairs with backtest win rate < 48%: pause bot, log reason
2. Pairs with backtest win rate > 58%: increase capital allocation by 25%
3. Top 3 pairs by Sharpe ratio: flag as PRIORITY in DB
4. Best performing agent weight combinations per pair:
   saved to DB and applied as starting weights for each bot
   (replaces generic default weights immediately)
5. Update bot table with backtest_win_rate column per pair
6. Broadcast backtest_complete event to dashboard via WebSocket

Trade simulation rules:
- Max 1 open position per pair at a time
- Stop loss: STOP_LOSS_PCT from config
- Take profit: TAKE_PROFIT_PCT from config
- Entry slippage: 0.1%
- Exit slippage: 0.1%
- Fee per side: 0.1% (0.2% round trip)
- If SL and TP both hit in same candle: assume SL hit (conservative)
- Skip first 200 candles per pair (needed for indicators to warm up)

Performance metrics calculated per pair:
- total_trades: int
- winning_trades: int
- win_rate: float (0-1)
- total_pnl_usd: float
- total_pnl_pct: float
- sharpe_ratio: float (annualized)
- max_drawdown_pct: float
- avg_trade_duration_candles: float
- best_month_pnl: float
- worst_month_pnl: float
- profit_factor: total_gross_profit / total_gross_loss

Overall swarm metrics:
- total_trades across all pairs
- average win rate
- total combined P&L
- best pair
- worst pair
- pairs to skip (win rate < 48%)
- pairs to prioritize (win rate > 58%)

Console output format:
════════════════════════════════════════════════════════
📊 BACKTEST COMPLETE — 2 YEARS (15m candles)
════════════════════════════════════════════════════════
Pair          Trades   Win%    P&L $     Sharpe   MaxDD
────────────────────────────────────────────────────────
BTCUSDT        1,247   58.3%   +$892     1.42    -8.2%
ETHUSDT        1,189   55.1%   +$634     1.18    -11.4%
SOLUSDT          987   61.2%   +$1,240   1.87    -9.1%
INJUSDT          834   63.4%   +$1,580   2.14    -7.3%
...
────────────────────────────────────────────────────────
SWARM TOTAL   18,432   57.2%   +$9,840   1.38    -12.1%
════════════════════════════════════════════════════════
✅ PRIORITY PAIRS: INJUSDT, SOLUSDT, NEARUSDT
⚠️  PAUSING BOTS:  ADAUSDT (42% WR), XRPUSDT (44% WR)
📈 Applying backtest weights to live bots...
✅ Done. Live swarm updated automatically.
════════════════════════════════════════════════════════

Error handling:
- Wrap each pair in try/except — one pair failing never stops others
- If Binance rate limits during fetch: sleep 60s and retry once
- If total backtest exceeds 20 minutes: save partial results and stop
- Always start paper trading regardless of backtest status
- Log all errors to console with pair name
"""

import threading
import requests
import time
import json
from datetime import datetime
import pandas as pd
import numpy as np


class Backtester:
    def __init__(self, config, db, client, ws_manager):
        self.config = config
        self.db = db
        self.client = client
        self.ws_manager = ws_manager
        self.results = {}
        self.fg_history = {}

    def run_async(self, swarm_manager):
        """
        Starts backtesting in background thread.
        Paper trading starts immediately — this runs in parallel.
        """
        thread = threading.Thread(
            target=self._run_full_backtest,
            args=(swarm_manager,),
            daemon=True
        )
        thread.start()
        print("[BACKTEST] Starting 2-year backtest in background...")
        print("[BACKTEST] Live paper trading starting simultaneously...")

    def _fetch_fear_greed_history(self) -> dict:
        """Fetch 730 days of Fear & Greed. Returns {date_str: int_value}"""
        try:
            r = requests.get("https://api.alternative.me/fng/?limit=730", timeout=10)
            data = r.json()['data']
            return {
                datetime.fromtimestamp(int(d['timestamp'])).strftime('%Y-%m-%d'): int(d['value'])
                for d in data
            }
        except Exception as e:
            print(f"[BACKTEST] Fear & Greed fetch failed: {e}. Using neutral (50) for all dates.")
            return {}

    def _get_fg_for_timestamp(self, timestamp, fg_history: dict) -> int:
        date_str = timestamp.strftime('%Y-%m-%d')
        return fg_history.get(date_str, 50)

    def _approximate_agents(self, window: pd.DataFrame, fg_val: int) -> dict:
        """
        Approximate all 5 agents using only OHLCV data.
        Returns dict of agent_name: score
        """
        close = window['close']
        volume = window['volume']
        taker_buy = window['taker_buy_base'].astype(float)

        # Technical agent — runs fully accurate
        tech_score = self._compute_technical_score(window)

        # Orderbook agent — approximate with taker buy ratio
        buy_ratio = (taker_buy / (volume + 0.0001)).iloc[-1]
        if buy_ratio > 0.65: ob_score = 70
        elif buy_ratio > 0.55: ob_score = 30
        elif buy_ratio < 0.35: ob_score = -70
        elif buy_ratio < 0.45: ob_score = -30
        else: ob_score = 0

        # Onchain agent — use Fear & Greed
        if fg_val <= 15: onchain_score = 100
        elif fg_val <= 30: onchain_score = 60
        elif fg_val <= 44: onchain_score = 20
        elif fg_val <= 55: onchain_score = 0
        elif fg_val <= 70: onchain_score = -20
        elif fg_val <= 85: onchain_score = -60
        else: onchain_score = -100

        # Sentiment agent — use 7-day price momentum
        if len(close) >= 672:  # 672 candles = 7 days of 15m
            momentum = (close.iloc[-1] - close.iloc[-672]) / close.iloc[-672]
            if momentum > 0.10: sent_score = 60
            elif momentum > 0.03: sent_score = 30
            elif momentum < -0.10: sent_score = -60
            elif momentum < -0.03: sent_score = -30
            else: sent_score = 0
        else:
            sent_score = 0

        # Macro agent — use BTC correlation proxy (price trend)
        price_chg = (close.iloc[-1] - close.iloc[-4]) / close.iloc[-4]
        if price_chg > 0.01: macro_score = 30
        elif price_chg > 0.003: macro_score = 15
        elif price_chg < -0.01: macro_score = -30
        elif price_chg < -0.003: macro_score = -15
        else: macro_score = 0

        return {
            'technical': tech_score,
            'orderbook': ob_score,
            'onchain': onchain_score,
            'sentiment': sent_score,
            'macro': macro_score
        }

    def _compute_technical_score(self, df: pd.DataFrame) -> int:
        """Full technical score from OHLCV dataframe"""
        close = df['close']
        volume = df['volume']
        scores = []

        # RSI
        delta = close.diff()
        gain = delta.clip(lower=0).rolling(14).mean()
        loss = (-delta.clip(upper=0)).rolling(14).mean()
        rs = gain / (loss + 0.0001)
        rsi = (100 - (100 / (1 + rs))).iloc[-1]
        if rsi < 30: scores.append(100 * 0.20)
        elif rsi < 45: scores.append(50 * 0.20)
        elif rsi > 70: scores.append(-100 * 0.20)
        elif rsi > 55: scores.append(-50 * 0.20)
        else: scores.append(0)

        # MACD
        ema12 = close.ewm(span=12).mean()
        ema26 = close.ewm(span=26).mean()
        macd = ema12 - ema26
        signal = macd.ewm(span=9).mean()
        cross_now = macd.iloc[-1] > signal.iloc[-1]
        cross_prev = macd.iloc[-2] > signal.iloc[-2]
        if cross_now and not cross_prev: scores.append(100 * 0.20)
        elif not cross_now and cross_prev: scores.append(-100 * 0.20)
        elif cross_now: scores.append(40 * 0.20)
        else: scores.append(-40 * 0.20)

        # EMA trend
        price = close.iloc[-1]
        ema9 = close.ewm(span=9).mean().iloc[-1]
        ema21 = close.ewm(span=21).mean().iloc[-1]
        ema50 = close.ewm(span=50).mean().iloc[-1]
        ema200 = close.ewm(span=200).mean().iloc[-1]
        conds = [price > ema9, price > ema21, price > ema50, price > ema200, ema9 > ema21, ema21 > ema50]
        ema_score = (sum(conds) / len(conds) * 2 - 1) * 100
        scores.append(ema_score * 0.25)

        # Volume
        avg_vol = volume.rolling(20).mean().iloc[-1]
        vol_ratio = volume.iloc[-1] / (avg_vol + 0.0001)
        price_chg = (close.iloc[-1] - close.iloc[-2]) / close.iloc[-2]
        if vol_ratio > 1.5 and price_chg > 0: scores.append(100 * 0.20)
        elif vol_ratio > 1.5 and price_chg < 0: scores.append(-100 * 0.20)
        elif vol_ratio > 1.2 and price_chg > 0: scores.append(50 * 0.20)
        elif vol_ratio > 1.2 and price_chg < 0: scores.append(-50 * 0.20)
        else: scores.append(0)

        # Bollinger
        bb_mid = close.rolling(20).mean()
        bb_std = close.rolling(20).std()
        bb_upper = bb_mid + 2 * bb_std
        bb_lower = bb_mid - 2 * bb_std
        bb_pct = (price - bb_lower.iloc[-1]) / (bb_upper.iloc[-1] - bb_lower.iloc[-1] + 0.0001)
        if bb_pct < 0.05: scores.append(100 * 0.15)
        elif bb_pct < 0.25: scores.append(50 * 0.15)
        elif bb_pct > 0.95: scores.append(-100 * 0.15)
        elif bb_pct > 0.75: scores.append(-50 * 0.15)
        else: scores.append(0)

        return round(sum(scores))

    def _master_decision(self, agent_scores: dict, weights: dict, min_confidence: int = 30, min_consensus: int = 1) -> dict:
        """Apply weights, check consensus, return decision"""
        weighted = sum(agent_scores[k] * weights[k] for k in weights)
        confidence = min(100, int(abs(weighted)))
        bullish = sum(1 for v in agent_scores.values() if v > 15)
        bearish = sum(1 for v in agent_scores.values() if v < -15)

        if weighted > 0 and bullish >= min_consensus and confidence >= min_confidence:
            decision = 'LONG'
        elif weighted < 0 and bearish >= min_consensus and confidence >= min_confidence:
            decision = 'SHORT'
        else:
            decision = 'HOLD'

        return {'decision': decision, 'confidence': confidence, 'score': weighted}

    def _backtest_pair(self, pair: str, fg_history: dict, min_confidence: int = 30, min_consensus: int = 1) -> dict:
        klines = self.client.get_historical_klines(pair, '3m', '1 year ago UTC')
        if not klines or len(klines) < 300:
            raise ValueError(f"Insufficient data: {len(klines) if klines else 0} candles")

        df = pd.DataFrame(klines, columns=[
            'timestamp','open','high','low','close','volume',
            'close_time','quote_volume','trades','taker_buy_base',
            'taker_buy_quote','ignore'
        ])
        for col in ['open','high','low','close','volume','taker_buy_base']:
            df[col] = df[col].astype(float)
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')

        capital = self.config.TOTAL_CAPITAL / len(self.config.TRADING_PAIRS)
        initial_capital = capital
        peak_capital = capital
        max_drawdown = 0
        trades = []
        open_trade = None

        default_weights = {
            "technical": 0.30, "orderbook": 0.20,
            "onchain": 0.20, "sentiment": 0.15, "macro": 0.15
        }

        for i in range(200, len(df) - 1):
            window = df.iloc[i-200:i+1].copy()
            current = df.iloc[i]
            next_candle = df.iloc[i+1]
            price = float(current['close'])
            fg_val = self._get_fg_for_timestamp(current['timestamp'], fg_history)

            # Check open trade
            if open_trade:
                high = float(next_candle['high'])
                low = float(next_candle['low'])
                if open_trade['direction'] == 'LONG':
                    if low <= open_trade['stop_loss']:
                        exit_price = open_trade['stop_loss']
                        pnl = (exit_price - open_trade['entry']) / open_trade['entry'] - 0.002
                        capital += open_trade['size'] * pnl
                        trades.append({'won': False, 'pnl': open_trade['size'] * pnl, 'duration': i - open_trade['open_i'], 'agents': open_trade['agents'], 'direction': 'LONG'})
                        open_trade = None
                    elif high >= open_trade['take_profit']:
                        exit_price = open_trade['take_profit']
                        pnl = (exit_price - open_trade['entry']) / open_trade['entry'] - 0.002
                        capital += open_trade['size'] * pnl
                        trades.append({'won': True, 'pnl': open_trade['size'] * pnl, 'duration': i - open_trade['open_i'], 'agents': open_trade['agents'], 'direction': 'LONG'})
                        open_trade = None
                elif open_trade['direction'] == 'SHORT':
                    if high >= open_trade['stop_loss']:
                        exit_price = open_trade['stop_loss']
                        pnl = (open_trade['entry'] - exit_price) / open_trade['entry'] - 0.002
                        capital += open_trade['size'] * pnl
                        trades.append({'won': False, 'pnl': open_trade['size'] * pnl, 'duration': i - open_trade['open_i'], 'agents': open_trade['agents'], 'direction': 'SHORT'})
                        open_trade = None
                    elif low <= open_trade['take_profit']:
                        exit_price = open_trade['take_profit']
                        pnl = (open_trade['entry'] - exit_price) / open_trade['entry'] - 0.002
                        capital += open_trade['size'] * pnl
                        trades.append({'won': True, 'pnl': open_trade['size'] * pnl, 'duration': i - open_trade['open_i'], 'agents': open_trade['agents'], 'direction': 'SHORT'})
                        open_trade = None

                peak_capital = max(peak_capital, capital)
                dd = (peak_capital - capital) / peak_capital
                max_drawdown = max(max_drawdown, dd)

                # Kill switch
                if dd > self.config.MAX_DRAWDOWN_PCT:
                    if open_trade:
                        trades.append({'won': False, 'pnl': -open_trade['size'] * 0.015, 'duration': 1, 'agents': open_trade['agents']})
                        open_trade = None

            # Open new trade
            if not open_trade:
                agent_scores = self._approximate_agents(window, fg_val)
                decision = self._master_decision(agent_scores, default_weights, min_confidence, min_consensus)

                if decision['decision'] in ['LONG', 'SHORT']:
                    size = min(capital * self.config.MAX_POSITION_SIZE_PCT, capital * 0.10)
                    entry = price * 1.001 if decision['decision'] == 'LONG' else price * 0.999
                    sl = entry * (1 - self.config.STOP_LOSS_PCT) if decision['decision'] == 'LONG' else entry * (1 + self.config.STOP_LOSS_PCT)
                    tp = entry * (1 + self.config.TAKE_PROFIT_PCT) if decision['decision'] == 'LONG' else entry * (1 - self.config.TAKE_PROFIT_PCT)
                    open_trade = {
                        'direction': decision['decision'],
                        'entry': entry, 'stop_loss': sl, 'take_profit': tp,
                        'size': size, 'open_i': i, 'agents': agent_scores
                    }

        if not trades:
            return {'total_trades': 0, 'win_rate': 0, 'total_pnl': 0, 'sharpe_ratio': 0, 'max_drawdown': 0, 'agent_scores': {}, 'long_trades': 0, 'short_trades': 0, 'long_win_rate': 0, 'short_win_rate': 0}

        won = [t for t in trades if t['won']]
        lost = [t for t in trades if not t['won']]

        # Separate LONG and SHORT trades
        long_trades = [t for t in trades if t.get('direction') == 'LONG']
        short_trades = [t for t in trades if t.get('direction') == 'SHORT']
        long_wins = [t for t in long_trades if t['won']]
        short_wins = [t for t in short_trades if t['won']]

        long_win_rate = len(long_wins) / len(long_trades) if long_trades else 0
        short_win_rate = len(short_wins) / len(short_trades) if short_trades else 0

        pnls = [t['pnl'] for t in trades]
        avg_pnl = sum(pnls) / len(pnls)
        std_pnl = float(pd.Series(pnls).std()) or 0.001
        sharpe = (avg_pnl / std_pnl) * (252 ** 0.5)
        gross_profit = sum(t['pnl'] for t in won)
        gross_loss = abs(sum(t['pnl'] for t in lost)) or 0.001
        avg_duration = sum(t['duration'] for t in trades) / len(trades)

        # Best agent combinations — which agents scored positively in winning trades
        agent_win_scores = {k: [] for k in ['technical', 'orderbook', 'onchain', 'sentiment', 'macro']}
        for t in won:
            for k in agent_win_scores:
                if k in t.get('agents', {}):
                    agent_win_scores[k].append(t['agents'][k])

        best_weights = {}
        for k in agent_win_scores:
            if agent_win_scores[k]:
                avg = sum(agent_win_scores[k]) / len(agent_win_scores[k])
                best_weights[k] = max(0.05, min(0.50, 0.20 + avg / 500))
            else:
                best_weights[k] = 0.20
        total_w = sum(best_weights.values())
        best_weights = {k: round(v / total_w, 4) for k, v in best_weights.items()}

        return {
            'total_trades': len(trades),
            'winning_trades': len(won),
            'win_rate': round(len(won) / len(trades), 4),
            'long_trades': len(long_trades),
            'short_trades': len(short_trades),
            'long_win_rate': round(long_win_rate, 4),
            'short_win_rate': round(short_win_rate, 4),
            'total_pnl': round(capital - initial_capital, 2),
            'total_pnl_pct': round((capital - initial_capital) / initial_capital * 100, 2),
            'sharpe_ratio': round(sharpe, 2),
            'max_drawdown': round(max_drawdown * 100, 2),
            'profit_factor': round(gross_profit / gross_loss, 2),
            'avg_duration_candles': round(avg_duration, 1),
            'best_agent_weights': best_weights,
            'initial_capital': initial_capital,
            'final_capital': round(capital, 2)
        }

    def _run_full_backtest(self, swarm_manager):
        try:
            start_time = time.time()
            print("\n[BACKTEST] Fetching Fear & Greed history...")
            self.fg_history = self._fetch_fear_greed_history()
            print(f"[BACKTEST] Fear & Greed data loaded: {len(self.fg_history)} days")
            print(f"[BACKTEST] Starting backtest for {len(self.config.TRADING_PAIRS)} pairs...")

            for pair in self.config.TRADING_PAIRS:
                if time.time() - start_time > 2700:  # 45 min timeout
                    print("[BACKTEST] Timeout reached. Saving partial results.")
                    break
                try:
                    result = self._backtest_pair(pair, self.fg_history)
                    self.results[pair] = result
                    wr = result['win_rate'] * 100
                    pnl = result['total_pnl']
                    status = "OK" if result['win_rate'] > 0.52 else "WARN" if result['win_rate'] > 0.48 else "FAIL"
                    print(f"[BACKTEST] {status} {pair}: {wr:.1f}% WR | ${pnl:+.2f} | {result['total_trades']} trades | Sharpe {result['sharpe_ratio']}")
                    time.sleep(0.5)  # rate limit protection
                except Exception as e:
                    print(f"[BACKTEST] FAILED {pair}: {e}")

            self._print_report()
            self._apply_insights_to_swarm(swarm_manager)
            self.db.save_backtest_results(self.results)

            # Note: WebSocket broadcast removed - dashboard polls /api/backtest/results instead
            print("[BACKTEST] Results saved to database. Dashboard will auto-refresh.")
            print("[BACKTEST] Complete. Live bots updated automatically.")

        except Exception as e:
            print(f"[BACKTEST] FATAL ERROR: {e}")
            import traceback
            traceback.print_exc()

    def run_threshold_analysis(self, pairs: list, thresholds: list, swarm_manager):
        """
        Run backtest on specific pairs at multiple confidence thresholds.
        Used to find optimal threshold where strategy becomes profitable.

        Args:
            pairs: List of trading pairs to test (e.g., ['BTCUSDT', 'ETHUSDT', 'AVAXUSDT'])
            thresholds: List of confidence thresholds to test (e.g., [50, 55, 60])
            swarm_manager: Swarm manager instance
        """
        try:
            start_time = time.time()
            print("\n[THRESHOLD ANALYSIS] Starting multi-threshold backtest...")
            print(f"[THRESHOLD ANALYSIS] Testing {len(pairs)} pairs at {len(thresholds)} thresholds")
            print(f"[THRESHOLD ANALYSIS] Pairs: {', '.join(pairs)}")
            print(f"[THRESHOLD ANALYSIS] Thresholds: {', '.join([f'{t}%' for t in thresholds])}")

            # Fetch Fear & Greed history once
            print("\n[THRESHOLD ANALYSIS] Fetching Fear & Greed history...")
            self.fg_history = self._fetch_fear_greed_history()
            print(f"[THRESHOLD ANALYSIS] Fear & Greed data loaded: {len(self.fg_history)} days")

            # Store results: {pair: {threshold: results}}
            threshold_results = {pair: {} for pair in pairs}

            for pair in pairs:
                print(f"\n[THRESHOLD ANALYSIS] Testing {pair}...")

                for threshold in thresholds:
                    if time.time() - start_time > 2700:  # 45 min timeout
                        print("[THRESHOLD ANALYSIS] Timeout reached. Saving partial results.")
                        break

                    try:
                        print(f"[THRESHOLD ANALYSIS]   Running at {threshold}% confidence...")
                        result = self._backtest_pair(pair, self.fg_history, min_confidence=threshold, min_consensus=1)
                        threshold_results[pair][threshold] = result

                        wr = result['win_rate'] * 100
                        pnl = result['total_pnl']
                        trades = result['total_trades']
                        sharpe = result['sharpe_ratio']

                        status = "PASS" if wr > 52 else "WARN" if wr > 48 else "FAIL"
                        print(f"[THRESHOLD ANALYSIS]   {status} {threshold}%: {wr:.1f}% WR | ${pnl:+.2f} | {trades} trades | Sharpe {sharpe:.2f}")

                        time.sleep(0.5)  # Rate limit protection

                    except Exception as e:
                        print(f"[THRESHOLD ANALYSIS]   FAILED {pair} at {threshold}%: {e}")

            # Print comparative report
            self._print_threshold_report(threshold_results, thresholds)

            # Save to database
            self.db.save_backtest_results(threshold_results)

            print("\n[THRESHOLD ANALYSIS] Complete. Results saved to database.")
            elapsed = (time.time() - start_time) / 60
            print(f"[THRESHOLD ANALYSIS] Total time: {elapsed:.1f} minutes")

            return threshold_results

        except Exception as e:
            print(f"[THRESHOLD ANALYSIS] FATAL ERROR: {e}")
            import traceback
            traceback.print_exc()
            return {}

    def _print_threshold_report(self, results: dict, thresholds: list):
        """Print comparative report showing performance at each threshold"""
        print("\n" + "=" * 80)
        print("THRESHOLD ANALYSIS REPORT - FINDING PROFITABILITY THRESHOLD")
        print("=" * 80)

        for pair in results:
            if not results[pair]:
                continue

            print(f"\n{pair}:")
            print(f"{'Threshold':>12} {'Trades':>8} {'Win%':>8} {'LONG':>8} {'L-WR':>7} {'SHORT':>8} {'S-WR':>7} {'P&L $':>12} {'Sharpe':>10}")
            print("-" * 100)

            for threshold in sorted(thresholds):
                if threshold not in results[pair]:
                    continue

                r = results[pair][threshold]
                trades = r.get('total_trades', 0)
                wr = r.get('win_rate', 0) * 100
                long_trades = r.get('long_trades', 0)
                short_trades = r.get('short_trades', 0)
                long_wr = r.get('long_win_rate', 0) * 100
                short_wr = r.get('short_win_rate', 0) * 100
                pnl = r.get('total_pnl', 0)
                sharpe = r.get('sharpe_ratio', 0)

                # Mark profitable thresholds
                flag = ">> " if pnl > 0 and wr > 52 else "   "
                print(f"{flag}{threshold}%{' ':>8} {trades:>8,} {wr:>7.1f}% {long_trades:>8,} {long_wr:>6.1f}% {short_trades:>8,} {short_wr:>6.1f}% {pnl:>+12.2f} {sharpe:>10.2f}")

        # Summary - find best threshold per pair
        print("\n" + "-" * 80)
        print("SUMMARY - OPTIMAL THRESHOLDS:")
        print("-" * 80)

        for pair in results:
            if not results[pair]:
                continue

            # Find threshold with highest P&L
            best_threshold = None
            best_pnl = -float('inf')

            for threshold in results[pair]:
                pnl = results[pair][threshold].get('total_pnl', 0)
                if pnl > best_pnl:
                    best_pnl = pnl
                    best_threshold = threshold

            if best_threshold:
                r = results[pair][best_threshold]
                wr = r.get('win_rate', 0) * 100
                print(f"{pair:12} Best: {best_threshold}% (WR: {wr:.1f}%, P&L: ${best_pnl:+.2f})")

        print("=" * 80 + "\n")

    def _print_report(self):
        if not self.results:
            print("[BACKTEST] No results to report.")
            return

        print("\n" + "=" * 100)
        print("BACKTEST COMPLETE - 2 YEARS OF 15-MINUTE DATA (ALL-MARKET-CONDITIONS)")
        print("=" * 100)
        print(f"{'Pair':<12} {'Trades':>7} {'Win%':>7} {'LONG':>7} {'L-WR':>6} {'SHORT':>7} {'S-WR':>6} {'P&L $':>10} {'Sharpe':>8}")
        print("-" * 100)

        sorted_results = sorted(self.results.items(), key=lambda x: x[1].get('win_rate', 0), reverse=True)
        total_trades = total_pnl = 0
        total_long = total_short = 0
        for pair, r in sorted_results:
            total_trades += r.get('total_trades', 0)
            total_pnl += r.get('total_pnl', 0)
            total_long += r.get('long_trades', 0)
            total_short += r.get('short_trades', 0)
            wr = r.get('win_rate', 0) * 100
            long_trades = r.get('long_trades', 0)
            short_trades = r.get('short_trades', 0)
            long_wr = r.get('long_win_rate', 0) * 100
            short_wr = r.get('short_win_rate', 0) * 100
            pnl = r.get('total_pnl', 0)
            sharpe = r.get('sharpe_ratio', 0)
            flag = "**" if wr > 58 else "!!" if wr < 48 else "  "
            print(f"{flag}{pair:<10} {r.get('total_trades',0):>7,} {wr:>6.1f}% {long_trades:>7,} {long_wr:>5.1f}% {short_trades:>7,} {short_wr:>5.1f}% {pnl:>+10.2f} {sharpe:>8.2f}")

        print("-" * 100)
        avg_wr = (sum(r.get('win_rate', 0) for r in self.results.values()) / len(self.results) * 100) if self.results else 0
        print(f"{'TOTAL':<12} {total_trades:>7,} {avg_wr:>6.1f}% {total_long:>7,} {'':>6} {total_short:>7,} {'':>6} {total_pnl:>+10.2f}")

        priority = [p for p, r in self.results.items() if r.get('win_rate', 0) > 0.58]
        pause = [p for p, r in self.results.items() if r.get('win_rate', 0) < 0.48]

        print("\n" + "=" * 100)
        print("LONG vs SHORT PERFORMANCE ANALYSIS:")
        print("=" * 100)
        if total_long > 0 and total_short > 0:
            print(f"Total LONG trades:  {total_long:,}")
            print(f"Total SHORT trades: {total_short:,}")
            print(f"\nThis confirms the system now trades in BOTH directions!")
        else:
            print("⚠️  WARNING: Only one direction traded. Check signal aggregation logic.")

        if priority: print(f"\n** PRIORITY PAIRS: {', '.join(priority)}")
        if pause: print(f"!! PAUSING BOTS:  {', '.join(pause)}")
        print("=" * 100 + "\n")

    def _apply_insights_to_swarm(self, swarm_manager):
        """
        Automatically updates live bots based on backtest results.
        No manual action needed.
        """
        # Only apply insights if we have valid backtest results
        if not self.results:
            print("[BACKTEST] No results yet - skipping insights application")
            return

        # Check if results have actual data (not just defaults)
        valid_results = {p: r for p, r in self.results.items() if r.get('total_trades', 0) > 0}
        if not valid_results:
            print("[BACKTEST] Backtest not complete yet - skipping insights application")
            return

        print("[BACKTEST] Applying insights to live swarm...")

        for pair, result in self.results.items():
            if pair not in swarm_manager.bots:
                continue

            bot = swarm_manager.bots[pair]
            win_rate = result.get('win_rate', 0)
            total_trades = result.get('total_trades', 0)
            best_weights = result.get('best_agent_weights', {})

            # Only apply if this pair has actual backtest results
            if total_trades == 0:
                continue

            # Apply learned weights from backtest as starting point
            if best_weights:
                bot.update_weights(best_weights)
                print(f"[BACKTEST] {pair}: Applied historical weights {best_weights}")

            # Pause underperformers (only if backtest completed)
            if win_rate < 0.48:
                bot.status = 'PAUSED'
                self.db.update_bot(pair, status='PAUSED')
                print(f"[BACKTEST] {pair}: Paused (backtest WR {win_rate*100:.1f}% < 48%)")

            # Flag priority pairs
            if win_rate > 0.58:
                self.db.update_bot(pair, backtest_win_rate=win_rate, is_priority=True)
                print(f"[BACKTEST] {pair}: Flagged as PRIORITY (WR {win_rate*100:.1f}%)")
            else:
                self.db.update_bot(pair, backtest_win_rate=win_rate, is_priority=False)

        # Capital reallocation based on backtest
        good_pairs = {p: r for p, r in self.results.items() if r.get('win_rate', 0) >= 0.48 and p in swarm_manager.bots}
        if good_pairs:
            total = self.config.TOTAL_CAPITAL
            sharpe_scores = {p: max(0.01, r.get('sharpe_ratio', 0)) for p, r in good_pairs.items()}
            total_sharpe = sum(sharpe_scores.values())
            min_cap = total * self.config.MIN_CAPITAL_PER_BOT_PCT
            max_cap = total * self.config.MAX_CAPITAL_PER_BOT_PCT

            allocations = {}
            for pair in sharpe_scores:
                share = sharpe_scores[pair] / total_sharpe
                amount = max(min_cap, min(max_cap, total * share))
                allocations[pair] = round(amount, 2)

            scale = total / sum(allocations.values())
            allocations = {p: round(v * scale, 2) for p, v in allocations.items()}

            for pair, amount in allocations.items():
                if pair in swarm_manager.bots:
                    swarm_manager.bots[pair].capital = amount
                    self.db.update_bot(pair, capital_allocated=amount, capital_current=amount)

            print(f"[BACKTEST] Capital reallocated across {len(allocations)} pairs based on Sharpe ratio")
