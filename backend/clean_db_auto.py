"""
Automatic Database Cleanup Script
Resets all trading data without prompts.
"""

import sqlite3
import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from config import config

db_path = config.DATABASE_URL.replace('sqlite:///./', '')

print("\n" + "="*80)
print("DATABASE CLEANUP - CLEAN SLATE FOR ALL 10 DOCUMENTS")
print("="*80)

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

    cursor.execute("SELECT COUNT(*) FROM bots")
    bots_count = cursor.fetchone()[0]
    print(f"  - Bots (will be preserved): {bots_count}")

    print("\n[DELETE] Deleting trading data...")

    # Delete all trading data
    cursor.execute("DELETE FROM trades")
    print("  OK Trades deleted")

    cursor.execute("DELETE FROM signals")
    print("  OK Signals deleted")

    try:
        cursor.execute("DELETE FROM daily_performance")
        print("  OK Daily performance deleted")
    except:
        pass

    try:
        cursor.execute("DELETE FROM reinforcement_memory")
        print("  OK Reinforcement learning memory deleted")
    except:
        pass

    try:
        cursor.execute("DELETE FROM capital_allocations")
        print("  OK Capital allocations deleted")
    except:
        pass

    try:
        cursor.execute("DELETE FROM macro_signals")
        print("  OK Macro signals deleted")
    except:
        pass

    print("\n[RESET] Resetting bot statistics...")

    # Reset bot statistics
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
    print("\nSystem has a clean slate - ready to start with all 10 documents!")
    print("="*80 + "\n")

    conn.close()

except Exception as e:
    print(f"\n[X] Error during cleanup: {e}")
    if conn:
        conn.rollback()
        conn.close()
