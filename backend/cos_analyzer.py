"""
COS Daily Analyzer
Runs every 24 hours to optimize COS parameters based on real results.

Analyzes:
- Which hours produced best win rates (optimize TIME_QUALITY)
- What order flow threshold worked best (optimize ORDER_FLOW_THRESHOLD)
- What time exit duration was optimal (optimize TIME_EXIT_SECONDS)
- Whether HTF trend alignment improved results

Adapts parameters gradually - max 10% change per day.
"""

from datetime import datetime, timedelta


class COSAnalyzer:
    def __init__(self, db, cos_bot):
        self.db = db
        self.cos_bot = cos_bot

    def run_daily_analysis(self):
        """Run after each trading day"""
        print("\n[COS ANALYZER] Starting daily analysis...")

        # Fetch yesterday's COS trades
        trades = self.db.get_cos_trades(days=1)

        if len(trades) < 10:
            print(f"[COS ANALYZER] Not enough trades ({len(trades)}) for analysis")
            return

        # Analyze time of day performance
        self._analyze_time_performance(trades)

        # Analyze confidence threshold
        self._analyze_confidence_threshold(trades)

        # Analyze exit timing
        self._analyze_exit_timing(trades)

        total_trades = len(trades)
        wins = sum(1 for t in trades if (t.get('pnl_usd') or 0) > 0)
        win_rate = wins / total_trades
        total_pnl = sum(t.get('pnl_usd') or 0 for t in trades)

        print(f"[COS ANALYZER] Yesterday: {total_trades} trades | {win_rate:.1%} WR | ${total_pnl:.2f} P&L")
        print("[COS ANALYZER] Daily analysis complete\n")

    def _analyze_time_performance(self, trades: list):
        """Find which hours produce best results"""
        hour_stats = {}

        for trade in trades:
            try:
                open_time = datetime.fromisoformat(trade['timestamp_open'])
                hour = open_time.hour
                pnl = trade.get('pnl_usd') or 0

                if hour not in hour_stats:
                    hour_stats[hour] = {'wins': 0, 'losses': 0, 'pnl': 0}

                if pnl > 0:
                    hour_stats[hour]['wins'] += 1
                else:
                    hour_stats[hour]['losses'] += 1
                hour_stats[hour]['pnl'] += pnl
            except:
                continue

        # Update TIME_QUALITY based on results
        for hour, stats in hour_stats.items():
            total = stats['wins'] + stats['losses']
            if total >= 3:
                win_rate = stats['wins'] / total
                # Gradually adjust time quality (max 10% change)
                current = self.cos_bot.TIME_QUALITY.get(hour, 0.7)
                if win_rate > 0.65:
                    new_quality = min(1.0, current * 1.05)
                elif win_rate < 0.45:
                    new_quality = max(0.3, current * 0.95)
                else:
                    new_quality = current

                self.cos_bot.TIME_QUALITY[hour] = round(new_quality, 3)

        print(f"[COS ANALYZER] Time quality updated for {len(hour_stats)} hours")

    def _analyze_confidence_threshold(self, trades: list):
        """Find optimal confidence threshold"""
        threshold_stats = {}

        for trade in trades:
            conf = trade.get('confidence') or 0
            conf_bucket = round(conf / 5) * 5  # Round to nearest 5
            pnl = trade.get('pnl_usd') or 0

            if conf_bucket not in threshold_stats:
                threshold_stats[conf_bucket] = {'wins': 0, 'losses': 0}

            if pnl > 0:
                threshold_stats[conf_bucket]['wins'] += 1
            else:
                threshold_stats[conf_bucket]['losses'] += 1

        # Find minimum confidence that produces 55%+ win rate
        best_threshold = self.cos_bot.ORDER_FLOW_THRESHOLD

        for threshold in sorted(threshold_stats.keys()):
            stats = threshold_stats[threshold]
            total = stats['wins'] + stats['losses']
            if total >= 5:
                wr = stats['wins'] / total
                if wr >= 0.55:
                    # This threshold is profitable
                    new_threshold = threshold / 100.0
                    # Gradually adjust (max 2% change)
                    current = self.cos_bot.ORDER_FLOW_THRESHOLD
                    self.cos_bot.ORDER_FLOW_THRESHOLD = round(
                        current + (new_threshold - current) * 0.2, 3
                    )
                    break

        print(f"[COS ANALYZER] Confidence threshold: {self.cos_bot.ORDER_FLOW_THRESHOLD:.3f}")

    def _analyze_exit_timing(self, trades: list):
        """Find optimal exit timing"""
        timing_stats = {
            'TP_HIT': {'wins': 0, 'losses': 0, 'pnl': 0},
            'SL_HIT': {'wins': 0, 'losses': 0, 'pnl': 0},
            'TIME_EXIT': {'wins': 0, 'losses': 0, 'pnl': 0},
        }

        for trade in trades:
            reason = trade.get('close_reason') or 'UNKNOWN'
            pnl = trade.get('pnl_usd') or 0

            if reason in timing_stats:
                if pnl > 0:
                    timing_stats[reason]['wins'] += 1
                else:
                    timing_stats[reason]['losses'] += 1
                timing_stats[reason]['pnl'] += pnl

        for reason, stats in timing_stats.items():
            total = stats['wins'] + stats['losses']
            if total > 0:
                wr = stats['wins'] / total
                print(f"[COS ANALYZER] {reason}: {total} trades | {wr:.1%} WR | ${stats['pnl']:.2f}")
