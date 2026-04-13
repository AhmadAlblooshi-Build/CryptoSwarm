"""
Database Cleanup Script
Resets all trading data to give the fully-implemented system a clean slate.
Run this AFTER all 10 documents are implemented, BEFORE first restart.

Deletes:
- All trades
- All signals
- All daily performance records
- All reinforcement learning memory
- All capital allocations
- All macro signals

Preserves:
- Bot configurations (pairs, weights, leverage settings)
- Resets bot stats to initial state (capital, trades, win rate)
"""

import sqlite3
import sys
import os

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from config import config

def clean_database():
    """Clean all trading data while preserving bot configurations"""

    db_path = config.DATABASE_URL.replace('sqlite:///./', '')

    print("\n" + "="*80)
    print("DATABASE CLEANUP - CLEAN SLATE FOR ALL 10 DOCUMENTS")
    print("="*80)
    print("\nThis will DELETE all trading data but preserve bot configurations.")
    print("\nThe following tables will be cleared:")
    print("  - trades")
    print("  - signals")
    print("  - daily_performance")
    print("  - reinforcement_memory")
    print("  - capital_allocations")
    print("  - macro_signals")
    print("\nBot stats will be reset to:")
    print("  - capital_current = capital_allocated")
    print("  - capital_peak = capital_allocated")
    print("  - win_rate = 0")
    print("  - total_trades = 0")
    print("  - winning_trades = 0")
    print("  - total_pnl_usd = 0")
    print("  - total_pnl_pct = 0")
    print("  - sharpe_ratio = 0")
    print("\n" + "="*80)

    response = input("\nAre you sure you want to proceed? (yes/no): ").strip().lower()

    if response != 'yes':
        print("\n[X] Cleanup cancelled.")
        return

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Get counts before deletion
        print("\n[STATS] Current database state:")
        cursor.execute("SELECT COUNT(*) FROM trades")
        trades_count = cursor.fetchone()[0]
        print(f"  - Trades: {trades_count}")

        cursor.execute("SELECT COUNT(*) FROM signals")
        signals_count = cursor.fetchone()[0]
        print(f"  - Signals: {signals_count}")

        cursor.execute("SELECT COUNT(*) FROM reinforcement_memory")
        rl_count = cursor.fetchone()[0]
        print(f"  - RL Memories: {rl_count}")

        cursor.execute("SELECT COUNT(*) FROM bots")
        bots_count = cursor.fetchone()[0]
        print(f"  - Bots (will be preserved): {bots_count}")

        print("\n[DELETE]  Deleting trading data...")

        # Delete all trading data
        cursor.execute("DELETE FROM trades")
        print("  OK Trades deleted")

        cursor.execute("DELETE FROM signals")
        print("  OK Signals deleted")

        cursor.execute("DELETE FROM daily_performance")
        print("  OK Daily performance deleted")

        cursor.execute("DELETE FROM reinforcement_memory")
        print("  OK Reinforcement learning memory deleted")

        cursor.execute("DELETE FROM capital_allocations")
        print("  OK Capital allocations deleted")

        cursor.execute("DELETE FROM macro_signals")
        print("  OK Macro signals deleted")

        print("\n[RESET] Resetting bot statistics...")

        # Reset bot statistics while preserving configurations
        cursor.execute("""
            UPDATE bots
            SET capital_current = capital_allocated,
                capital_peak = capital_allocated,
                win_rate = 0,
                total_trades = 0,
                winning_trades = 0,
                total_pnl_usd = 0,
                total_pnl_pct = 0,
                sharpe_ratio = 0
        """)
        print(f"  OK Reset statistics for {bots_count} bots")

        # Commit changes
        conn.commit()

        print("\n" + "="*80)
        print("[SUCCESS] DATABASE CLEANUP COMPLETE")
        print("="*80)
        print("\nThe system now has a clean slate with:")
        print("  OK All 10 implementation documents applied")
        print("  OK Bot configurations preserved (pairs, weights, leverage)")
        print("  OK No historical trading data")
        print("  OK Ready to learn from scratch")
        print("\nNext steps:")
        print("  1. Restart the backend: python main.py")
        print("  2. Watch the system learn in real-time")
        print("  3. Monitor RL insights after 100+ trades")
        print("\n[READY] Ready to start fresh!")
        print("="*80 + "\n")

        conn.close()

    except Exception as e:
        print(f"\n[X] Error during cleanup: {e}")
        print("Database cleanup failed. Please check the error and try again.")
        if conn:
            conn.rollback()
            conn.close()

if __name__ == "__main__":
    clean_database()
