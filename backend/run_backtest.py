"""
Run backtest with all-market-conditions logic
Tests BOTH LONG and SHORT signals at confidence threshold 35
"""

import sys
import os

# Add backend to path
sys.path.insert(0, os.path.dirname(__file__))

from config import Config
from database import Database
from backtester import Backtester
from binance.client import Client

def main():
    print("\n" + "=" * 100)
    print("RUNNING BACKTEST WITH ALL-MARKET-CONDITIONS LOGIC")
    print("=" * 100)
    print("Testing: BTCUSDT, ETHUSDT, AVAXUSDT")
    print("Confidence Threshold: 42%")
    print("Trade Directions: BOTH LONG and SHORT")
    print("=" * 100 + "\n")

    # Initialize
    config = Config()
    db = Database(config.DATABASE_URL)
    client = Client(config.BINANCE_API_KEY, config.BINANCE_API_SECRET)
    backtester = Backtester(config, db, client, None)

    # Fetch Fear & Greed history
    print("[BACKTEST] Fetching Fear & Greed history...")
    backtester.fg_history = backtester._fetch_fear_greed_history()
    print(f"[BACKTEST] Fear & Greed data loaded: {len(backtester.fg_history)} days\n")

    # Run backtest on specified pairs
    pairs = ['BTCUSDT', 'ETHUSDT', 'AVAXUSDT']
    results = {}

    for pair in pairs:
        print(f"[BACKTEST] Testing {pair} at 42% confidence...")
        try:
            result = backtester._backtest_pair(
                pair,
                backtester.fg_history,
                min_confidence=42,  # User-specified threshold
                min_consensus=1      # Enable SHORT - only need 1 agent consensus
            )
            results[pair] = result

            # Print immediate results
            total_trades = result.get('total_trades', 0)
            wr = result.get('win_rate', 0) * 100
            long_trades = result.get('long_trades', 0)
            short_trades = result.get('short_trades', 0)
            long_wr = result.get('long_win_rate', 0) * 100
            short_wr = result.get('short_win_rate', 0) * 100
            pnl = result.get('total_pnl', 0)
            sharpe = result.get('sharpe_ratio', 0)

            print(f"[BACKTEST] OK {pair}: {total_trades} trades | Overall WR: {wr:.1f}%")
            print(f"           LONG:  {long_trades} trades | WR: {long_wr:.1f}%")
            print(f"           SHORT: {short_trades} trades | WR: {short_wr:.1f}%")
            print(f"           P&L: ${pnl:+.2f} | Sharpe: {sharpe:.2f}\n")

        except Exception as e:
            print(f"[BACKTEST] FAIL {pair}: {e}\n")
            results[pair] = None

    # Print summary report
    print("\n" + "=" * 100)
    print("BACKTEST SUMMARY - ALL-MARKET-CONDITIONS (LONG + SHORT)")
    print("=" * 100)
    print(f"{'Pair':<12} {'Total':>7} {'Win%':>7} {'LONG':>7} {'L-WR%':>7} {'SHORT':>7} {'S-WR%':>7} {'P&L $':>12} {'Sharpe':>8}")
    print("-" * 100)

    total_long_all = 0
    total_short_all = 0
    total_trades_all = 0
    total_pnl_all = 0

    for pair in pairs:
        if not results.get(pair):
            continue

        r = results[pair]
        total_trades = r.get('total_trades', 0)
        wr = r.get('win_rate', 0) * 100
        long_trades = r.get('long_trades', 0)
        short_trades = r.get('short_trades', 0)
        long_wr = r.get('long_win_rate', 0) * 100
        short_wr = r.get('short_win_rate', 0) * 100
        pnl = r.get('total_pnl', 0)
        sharpe = r.get('sharpe_ratio', 0)

        total_trades_all += total_trades
        total_long_all += long_trades
        total_short_all += short_trades
        total_pnl_all += pnl

        print(f"{pair:<12} {total_trades:>7,} {wr:>6.1f}% {long_trades:>7,} {long_wr:>6.1f}% {short_trades:>7,} {short_wr:>6.1f}% ${pnl:>+11.2f} {sharpe:>8.2f}")

    print("-" * 100)
    print(f"{'TOTAL':<12} {total_trades_all:>7,} {'':>7} {total_long_all:>7,} {'':>7} {total_short_all:>7,} {'':>7} ${total_pnl_all:>+11.2f}")

    print("\n" + "=" * 100)
    print("INTERPRETATION:")
    print("=" * 100)

    if total_long_all > 0 and total_short_all > 0:
        print(f">> System is trading in BOTH directions!")
        print(f"   - LONG trades:  {total_long_all:,}")
        print(f"   - SHORT trades: {total_short_all:,}")
        print(f"\nThis confirms all-market-conditions logic is working.")
    else:
        print(f"!! WARNING: System only traded one direction!")
        print(f"   - LONG trades:  {total_long_all:,}")
        print(f"   - SHORT trades: {total_short_all:,}")

    print("\nHistorical Edge Analysis:")
    if total_long_all > 0:
        avg_long_wr = sum(r.get('long_win_rate', 0) * r.get('long_trades', 0) for r in results.values() if r) / total_long_all
        print(f"   - Average LONG win rate:  {avg_long_wr * 100:.1f}%")
    if total_short_all > 0:
        avg_short_wr = sum(r.get('short_win_rate', 0) * r.get('short_trades', 0) for r in results.values() if r) / total_short_all
        print(f"   - Average SHORT win rate: {avg_short_wr * 100:.1f}%")

    print("\n" + "=" * 100)
    print("NEXT STEPS:")
    print("=" * 100)
    print("If SHORT win rate > 50%:")
    print("  -> SHORT logic has historical edge [PASS]")
    print("  -> Continue with current all-market-conditions setup")
    print("\nIf SHORT win rate < 45%:")
    print("  -> SHORT logic needs refinement")
    print("  -> Consider adjusting agent weights or thresholds")
    print("=" * 100 + "\n")

if __name__ == "__main__":
    main()
