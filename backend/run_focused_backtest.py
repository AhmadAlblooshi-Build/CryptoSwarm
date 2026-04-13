"""
Focused Backtest — 10 High-Priority Pairs
Runs backtest on selected pairs with detailed LONG/SHORT breakdown
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from config import Config
from database import Database
from binance.client import Client
from backtester import Backtester
import threading
import time


def print_results(results: dict):
    """Print formatted backtest results"""
    print("\n" + "="*100)
    print("FOCUSED BACKTEST RESULTS - 1 YEAR (3m candles, 42% confidence)")
    print("="*100)
    print(f"{'Pair':<12} {'Trades':<8} {'Win%':<8} {'LONG':<12} {'SHORT':<12} {'P&L $':<12} {'Sharpe':<8}")
    print("-"*100)

    total_trades = 0
    total_wins = 0
    total_long_trades = 0
    total_long_wins = 0
    total_short_trades = 0
    total_short_wins = 0
    total_pnl = 0
    sharpes = []

    for pair in sorted(results.keys()):
        r = results[pair]
        total_trades += r['total_trades']
        total_wins += r['winning_trades']
        total_long_trades += r['long_trades']
        total_long_wins += int(r['long_trades'] * r['long_win_rate'])
        total_short_trades += r['short_trades']
        total_short_wins += int(r['short_trades'] * r['short_win_rate'])
        total_pnl += r['total_pnl']
        if r['sharpe_ratio'] != 0:
            sharpes.append(r['sharpe_ratio'])

        long_str = f"{r['long_trades']} ({r['long_win_rate']*100:.1f}%)" if r['long_trades'] > 0 else "0 (0%)"
        short_str = f"{r['short_trades']} ({r['short_win_rate']*100:.1f}%)" if r['short_trades'] > 0 else "0 (0%)"
        pnl_str = f"+${r['total_pnl']:.0f}" if r['total_pnl'] > 0 else f"${r['total_pnl']:.0f}"

        print(f"{pair:<12} {r['total_trades']:<8} {r['win_rate']*100:<7.1f}% "
              f"{long_str:<12} {short_str:<12} {pnl_str:<12} {r['sharpe_ratio']:<8.2f}")

    print("-"*100)

    # Overall stats
    overall_win_rate = (total_wins / total_trades * 100) if total_trades > 0 else 0
    long_overall_win_rate = (total_long_wins / total_long_trades * 100) if total_long_trades > 0 else 0
    short_overall_win_rate = (total_short_wins / total_short_trades * 100) if total_short_trades > 0 else 0
    avg_sharpe = sum(sharpes) / len(sharpes) if sharpes else 0

    print(f"{'TOTAL':<12} {total_trades:<8} {overall_win_rate:<7.1f}% "
          f"{total_long_trades} ({long_overall_win_rate:.1f}%){' ':<2} "
          f"{total_short_trades} ({short_overall_win_rate:.1f}%){' ':<2} "
          f"+${total_pnl:.0f}{' ':<6} {avg_sharpe:<8.2f}")

    print("="*100)
    print("\nKEY INSIGHTS:")
    print(f"   - Overall Win Rate: {overall_win_rate:.1f}%")
    print(f"   - LONG Win Rate:    {long_overall_win_rate:.1f}% ({total_long_trades} trades)")
    print(f"   - SHORT Win Rate:   {short_overall_win_rate:.1f}% ({total_short_trades} trades)")
    print(f"   - Total P&L:        ${total_pnl:,.0f}")
    print(f"   - Avg Sharpe:       {avg_sharpe:.2f}")
    print(f"   - Long/Short Ratio: {total_long_trades}:{total_short_trades}")

    # Best and worst performers
    best_pair = max(results.keys(), key=lambda p: results[p]['total_pnl'])
    worst_pair = min(results.keys(), key=lambda p: results[p]['total_pnl'])

    print(f"\nBest Performer:  {best_pair} (${results[best_pair]['total_pnl']:,.0f})")
    print(f"Worst Performer: {worst_pair} (${results[worst_pair]['total_pnl']:,.0f})")

    print("="*100 + "\n")


def run_backtest_async():
    """Run backtest in background thread"""
    print("\n[BACKTEST] Starting focused backtest in background thread...")
    print("[BACKTEST] This will not affect live paper trading...")

    # Initialize
    config = Config()
    db = Database(config.DATABASE_URL)
    client = Client(config.BINANCE_API_KEY, config.BINANCE_API_SECRET)
    backtester = Backtester(config, db, client, None)

    # 10 high-priority pairs
    focus_pairs = [
        'BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'WIFUSDT', 'PEPEUSDT',
        'INJUSDT', 'TAOUSDT', 'RENDERUSDT', 'KASUSDT', 'AVAXUSDT'
    ]

    print(f"[BACKTEST] Testing {len(focus_pairs)} pairs:")
    for pair in focus_pairs:
        print(f"   • {pair}")
    print(f"[BACKTEST] Confidence threshold: 42%")
    print(f"[BACKTEST] Historical data: 1 year, 3-minute candles")
    print(f"[BACKTEST] Fetching Fear & Greed history...\n")

    try:
        start_time = time.time()

        # Fetch F&G history
        fg_history = backtester._fetch_fear_greed_history()
        print(f"[BACKTEST] Fear & Greed loaded: {len(fg_history)} days\n")

        results = {}

        for i, pair in enumerate(focus_pairs, 1):
            try:
                print(f"[BACKTEST] [{i}/{len(focus_pairs)}] Testing {pair}...", end=' ', flush=True)

                # Run backtest with 42% confidence threshold
                result = backtester._backtest_pair(
                    pair=pair,
                    fg_history=fg_history,
                    min_confidence=42,  # 42% confidence threshold
                    min_consensus=1
                )

                results[pair] = result
                print(f"OK ({result['total_trades']} trades, {result['win_rate']*100:.1f}% WR, ${result['total_pnl']:.0f} P&L)")

                # Small delay to avoid rate limits
                time.sleep(0.5)

            except Exception as e:
                print(f"FAIL: {e}")
                results[pair] = {
                    'total_trades': 0, 'winning_trades': 0, 'win_rate': 0,
                    'long_trades': 0, 'short_trades': 0,
                    'long_win_rate': 0, 'short_win_rate': 0,
                    'total_pnl': 0, 'sharpe_ratio': 0
                }

        elapsed = time.time() - start_time
        print(f"\n[BACKTEST] All backtests complete in {elapsed/60:.1f} minutes")

        # Print formatted results
        print_results(results)

    except Exception as e:
        print(f"\n[BACKTEST] FATAL ERROR: {e}")
        import traceback
        traceback.print_exc()


def main():
    """Entry point"""
    # Run in background thread so it doesn't block
    thread = threading.Thread(target=run_backtest_async, daemon=True)
    thread.start()

    print("\nBacktest thread started. Paper trading continues normally.")
    print("Results will print to terminal when complete (~10-15 minutes).\n")

    # Keep main thread alive to see results
    thread.join()


if __name__ == "__main__":
    main()
