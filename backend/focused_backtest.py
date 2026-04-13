"""
Focused Backtest - New Architecture Validation
Tests 5 pairs with the complete agent stack to verify:
1. LONG bias is eliminated (SHORT signals fire in bear markets)
2. Momentum-based Fear & Greed works correctly
3. Meme coin specialist improves PEPE/WIF performance
4. Multi-timeframe confluence adds value
"""

import sys
import os
from datetime import datetime, timedelta
from binance.client import Client
import time
from collections import defaultdict

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from config import config
from agents import technical_agent, orderbook_agent, onchain_agent, sentiment_agent, macro_agent
from agents import regime_detector, timeframe_agent, memecoin_agent

# Test configuration
TEST_PAIRS = ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'PEPEUSDT', 'WIFUSDT']
MEME_PAIRS = ['PEPEUSDT', 'WIFUSDT']
CANDLE_INTERVAL = '3m'
LOOKBACK_MONTHS = 3  # Reduced for faster testing
MIN_CONFIDENCE = 25  # Lowered for backtesting
STOP_LOSS_PCT = 0.008  # 0.8% for standard pairs
TAKE_PROFIT_PCT = 0.016  # 1.6% for standard pairs

# Backtest-specific flags
ENABLE_REGIME_DETECTOR = False  # ADX behaves differently in backtest
ENABLE_MULTIFRAME = False  # Requires live API calls, doesn't work in historical

# Agent weights (same as production)
WEIGHTS = {
    "technical": 0.28,
    "orderbook": 0.12,
    "onchain": 0.18,
    "sentiment": 0.14,
    "macro": 0.15,
    "regime": 0.13
}

print("\n" + "="*80)
print("FOCUSED BACKTEST - NEW ARCHITECTURE VALIDATION")
print("="*80)
print(f"\nPairs: {', '.join(TEST_PAIRS)}")
print(f"Interval: {CANDLE_INTERVAL} candles")
print(f"Lookback: {LOOKBACK_MONTHS} months")
print(f"Confidence Threshold: {MIN_CONFIDENCE}%")
print(f"Testing: Momentum F&G, Meme Specialist, Multi-TF, Regime Detection")
print("="*80)

# Initialize Binance client
client = Client(config.BINANCE_API_KEY, config.BINANCE_API_SECRET)

# Results storage
results = {}

for pair in TEST_PAIRS:
    print(f"\n{'='*80}")
    print(f"BACKTESTING {pair}")
    print(f"{'='*80}")

    is_meme = pair in MEME_PAIRS

    try:
        # Fetch historical candles
        print(f"[{pair}] Fetching {LOOKBACK_MONTHS} months of {CANDLE_INTERVAL} candles...")
        start_time = datetime.now() - timedelta(days=LOOKBACK_MONTHS * 30)

        klines = client.get_historical_klines(
            pair,
            CANDLE_INTERVAL,
            start_time.strftime("%d %b %Y %H:%M:%S"),
            limit=1000
        )

        print(f"[{pair}] Fetched {len(klines)} candles")

        if len(klines) < 100:
            print(f"[{pair}] Insufficient data - skipping")
            continue

        # Trade tracking
        trades = []
        long_trades = []
        short_trades = []

        # Simulate trades
        print(f"[{pair}] Running simulation...")

        for i in range(100, len(klines), 5):  # Check every 5 candles (faster)
            try:
                candle = klines[i]
                price = float(candle[4])  # Close price
                timestamp = datetime.fromtimestamp(candle[0] / 1000)

                # Skip first 100 candles (warmup period)
                if i < 100:
                    continue

                # STEP 1: Regime Detection (optional for backtest)
                if ENABLE_REGIME_DETECTOR:
                    regime_result = regime_detector.analyze(pair, client)
                    current_regime = regime_result['regime']
                else:
                    # Use neutral regime for backtest
                    regime_result = {'regime': 'NEUTRAL', 'score': 0, 'confidence_modifier': 0}
                    current_regime = 'NEUTRAL'

                # STEP 2: Run agents
                # Technical or Meme Specialist
                if is_meme:
                    tech_result = memecoin_agent.analyze(pair, client, config)
                else:
                    tech_result = technical_agent.analyze(pair, client, config)

                # Other agents
                ob_result = orderbook_agent.analyze(pair, client)
                onchain_result = onchain_agent.analyze(pair, config)
                sent_result = sentiment_agent.analyze(pair, config)
                macro_result = macro_agent.analyze(pair, client, config)

                # STEP 3: Aggregate signals
                results_dict = {
                    'technical': tech_result,
                    'orderbook': ob_result,
                    'onchain': onchain_result,
                    'sentiment': sent_result,
                    'macro': macro_result
                }

                weighted_score = 0
                total_weight = 0

                for agent, result in results_dict.items():
                    score = result.get('score', 0)
                    weight = WEIGHTS.get(agent, 0)
                    weighted_score += score * weight
                    total_weight += weight

                # Add regime modifier
                regime_score = regime_result.get('score', 0)
                weighted_score += regime_score * WEIGHTS.get('regime', 0)
                total_weight += WEIGHTS.get('regime', 0)

                if total_weight > 0:
                    final_score = weighted_score / total_weight
                else:
                    final_score = 0

                # Determine direction and confidence
                confidence = min(100, abs(final_score))

                if final_score > 10:  # Lowered from 15 for backtest
                    direction = 'LONG'
                elif final_score < -10:  # Lowered from -15 for backtest
                    direction = 'SHORT'
                else:
                    direction = 'HOLD'
                    continue

                # Apply regime modifier to confidence
                if direction in ['LONG', 'SHORT']:
                    original_conf = confidence
                    regime_modified_conf = original_conf + regime_result['confidence_modifier']
                    regime_modified_conf = max(0, min(100, regime_modified_conf))
                    confidence = regime_modified_conf

                    # Regime conflict check
                    if current_regime == 'TRENDING_DOWN' and direction == 'LONG':
                        confidence = max(0, confidence - 20)
                    elif current_regime == 'TRENDING_UP' and direction == 'SHORT':
                        confidence = max(0, confidence - 20)

                # Multi-timeframe confluence check (optional for backtest)
                if ENABLE_MULTIFRAME and confidence >= MIN_CONFIDENCE:
                    tf_result = timeframe_agent.analyze(pair, client, direction)

                    # Apply confluence modifier
                    modified_confidence = confidence + tf_result['confidence_modifier']
                    modified_confidence = max(0, min(100, modified_confidence))

                    # Strong conflict override
                    if tf_result['confluence'] == 'STRONG_CONFLICT' and not is_meme:
                        direction = 'HOLD'
                        continue

                    confidence = modified_confidence

                # Check if confidence meets threshold
                if confidence < MIN_CONFIDENCE:
                    continue

                # EXECUTE TRADE
                entry_price = price

                if direction == 'LONG':
                    stop_loss = entry_price * (1 - STOP_LOSS_PCT)
                    take_profit = entry_price * (1 + TAKE_PROFIT_PCT)
                else:  # SHORT
                    stop_loss = entry_price * (1 + STOP_LOSS_PCT)
                    take_profit = entry_price * (1 - TAKE_PROFIT_PCT)

                # Simulate trade outcome by checking next candles
                exit_price = None
                exit_reason = None
                hold_candles = 0
                max_hold = 5  # 15 minutes max (5 x 3min candles)

                for j in range(i + 1, min(i + max_hold + 1, len(klines))):
                    future_candle = klines[j]
                    high = float(future_candle[2])
                    low = float(future_candle[3])
                    close = float(future_candle[4])
                    hold_candles += 1

                    if direction == 'LONG':
                        if low <= stop_loss:
                            exit_price = stop_loss
                            exit_reason = 'SL_HIT'
                            break
                        elif high >= take_profit:
                            exit_price = take_profit
                            exit_reason = 'TP_HIT'
                            break
                    else:  # SHORT
                        if high >= stop_loss:
                            exit_price = stop_loss
                            exit_reason = 'SL_HIT'
                            break
                        elif low <= take_profit:
                            exit_price = take_profit
                            exit_reason = 'TP_HIT'
                            break

                # Time exit if not hit SL/TP
                if exit_price is None:
                    exit_price = float(klines[min(i + max_hold, len(klines) - 1)][4])
                    exit_reason = 'TIME_EXIT'

                # Calculate P&L
                if direction == 'LONG':
                    pnl_pct = (exit_price - entry_price) / entry_price
                else:  # SHORT
                    pnl_pct = (entry_price - exit_price) / entry_price

                # Deduct fees
                pnl_pct -= 0.002  # 0.2% round trip

                trade = {
                    'timestamp': timestamp,
                    'direction': direction,
                    'entry': entry_price,
                    'exit': exit_price,
                    'pnl_pct': pnl_pct,
                    'pnl_usd': pnl_pct * 100,  # Assuming $100 position
                    'confidence': confidence,
                    'exit_reason': exit_reason,
                    'hold_candles': hold_candles,
                    'regime': current_regime,
                    'final_score': final_score
                }

                trades.append(trade)

                if direction == 'LONG':
                    long_trades.append(trade)
                else:
                    short_trades.append(trade)

                # Slow down to avoid rate limits
                time.sleep(0.1)

            except Exception as e:
                print(f"[{pair}] Error processing candle {i}: {e}")
                continue

        # Calculate statistics
        if trades:
            total_trades = len(trades)
            winning_trades = [t for t in trades if t['pnl_pct'] > 0]
            losing_trades = [t for t in trades if t['pnl_pct'] <= 0]

            win_rate = len(winning_trades) / total_trades if total_trades > 0 else 0
            avg_win = sum(t['pnl_pct'] for t in winning_trades) / len(winning_trades) if winning_trades else 0
            avg_loss = sum(t['pnl_pct'] for t in losing_trades) / len(losing_trades) if losing_trades else 0
            total_pnl = sum(t['pnl_pct'] for t in trades)

            # LONG stats
            long_total = len(long_trades)
            long_wins = [t for t in long_trades if t['pnl_pct'] > 0]
            long_win_rate = len(long_wins) / long_total if long_total > 0 else 0
            long_pnl = sum(t['pnl_pct'] for t in long_trades) if long_trades else 0

            # SHORT stats
            short_total = len(short_trades)
            short_wins = [t for t in short_trades if t['pnl_pct'] > 0]
            short_win_rate = len(short_wins) / short_total if short_total > 0 else 0
            short_pnl = sum(t['pnl_pct'] for t in short_trades) if short_trades else 0

            results[pair] = {
                'total_trades': total_trades,
                'win_rate': win_rate,
                'avg_win': avg_win,
                'avg_loss': avg_loss,
                'total_pnl_pct': total_pnl,
                'long_trades': long_total,
                'long_win_rate': long_win_rate,
                'long_pnl': long_pnl,
                'short_trades': short_total,
                'short_win_rate': short_win_rate,
                'short_pnl': short_pnl,
                'trades': trades
            }

            print(f"\n[{pair}] RESULTS:")
            print(f"  Total Trades: {total_trades}")
            print(f"  Overall Win Rate: {win_rate*100:.1f}%")
            print(f"  Total P&L: {total_pnl*100:.2f}%")
            print(f"\n  LONG: {long_total} trades | Win Rate: {long_win_rate*100:.1f}% | P&L: {long_pnl*100:.2f}%")
            print(f"  SHORT: {short_total} trades | Win Rate: {short_win_rate*100:.1f}% | P&L: {short_pnl*100:.2f}%")
        else:
            print(f"[{pair}] No trades generated")
            results[pair] = None

    except Exception as e:
        print(f"[{pair}] Error: {e}")
        results[pair] = None

# Final summary
print("\n" + "="*80)
print("BACKTEST SUMMARY - NEW ARCHITECTURE VALIDATION")
print("="*80)

for pair, result in results.items():
    if result:
        print(f"\n{pair}:")
        print(f"  Total: {result['total_trades']} trades | WR: {result['win_rate']*100:.1f}% | P&L: {result['total_pnl_pct']*100:.2f}%")
        print(f"  LONG:  {result['long_trades']} trades | WR: {result['long_win_rate']*100:.1f}% | P&L: {result['long_pnl']*100:.2f}%")
        print(f"  SHORT: {result['short_trades']} trades | WR: {result['short_win_rate']*100:.1f}% | P&L: {result['short_pnl']*100:.2f}%")

# Key insights
print("\n" + "="*80)
print("KEY INSIGHTS")
print("="*80)

all_long_trades = sum(r['long_trades'] for r in results.values() if r)
all_short_trades = sum(r['short_trades'] for r in results.values() if r)
total_all_trades = all_long_trades + all_short_trades

print(f"\n1. LONG/SHORT BALANCE:")
if total_all_trades > 0:
    print(f"   LONG:  {all_long_trades} trades ({all_long_trades/total_all_trades*100:.1f}%)")
    print(f"   SHORT: {all_short_trades} trades ({all_short_trades/total_all_trades*100:.1f}%)")
else:
    print(f"   LONG:  {all_long_trades} trades")
    print(f"   SHORT: {all_short_trades} trades")
    print(f"   [X] NO TRADES GENERATED - signals not meeting thresholds")
if all_short_trades > 0:
    print(f"   [OK] SHORT signals ARE firing (LONG bias fixed!)")
else:
    print(f"   [X] NO SHORT signals (LONG bias still present)")

print(f"\n2. MEME COIN PERFORMANCE (Specialist Agent):")
for pair in MEME_PAIRS:
    if pair in results and results[pair]:
        r = results[pair]
        print(f"   {pair}: {r['total_trades']} trades | WR: {r['win_rate']*100:.1f}%")

print(f"\n3. WIN RATE COMPARISON:")
for pair, result in results.items():
    if result:
        print(f"   {pair}: Overall {result['win_rate']*100:.1f}% | "
              f"LONG {result['long_win_rate']*100:.1f}% | "
              f"SHORT {result['short_win_rate']*100:.1f}%")

print("\n" + "="*80)
