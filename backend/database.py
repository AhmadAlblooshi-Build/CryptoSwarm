"""
Swarm Database
Manages all swarm data: bots, trades, signals, performance, capital allocations, macro signals.
"""

import sqlite3
import json
from datetime import datetime, date
from contextlib import contextmanager
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class Database:
    def __init__(self, db_path="swarm.db"):
        # Strip SQLAlchemy URL prefix if present
        if db_path.startswith("sqlite:///"):
            db_path = db_path.replace("sqlite:///", "")
        self.db_path = db_path
        self.create_tables()

    @contextmanager
    def get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    def create_tables(self):
        """Create all swarm tables"""
        with self.get_connection() as conn:
            cursor = conn.cursor()

            # Bots table - one row per bot
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS bots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    pair TEXT UNIQUE NOT NULL,
                    status TEXT NOT NULL DEFAULT 'RUNNING',
                    capital_allocated REAL NOT NULL,
                    capital_current REAL NOT NULL,
                    capital_peak REAL NOT NULL,
                    win_rate REAL DEFAULT 0,
                    total_trades INTEGER DEFAULT 0,
                    winning_trades INTEGER DEFAULT 0,
                    total_pnl_usd REAL DEFAULT 0,
                    total_pnl_pct REAL DEFAULT 0,
                    sharpe_ratio REAL DEFAULT 0,
                    current_signal TEXT DEFAULT 'HOLD',
                    current_confidence INTEGER DEFAULT 0,
                    agent_weights TEXT DEFAULT '{"technical":0.30,"orderbook":0.20,"onchain":0.20,"sentiment":0.15,"macro":0.15}',
                    weeks_active INTEGER DEFAULT 0,
                    backtest_win_rate REAL DEFAULT 0,
                    is_priority BOOLEAN DEFAULT 0,
                    leverage REAL DEFAULT 1.0,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    last_active DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Trades table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    bot_pair TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    entry_price REAL NOT NULL,
                    exit_price REAL,
                    quantity REAL NOT NULL,
                    position_size_usd REAL NOT NULL,
                    pnl_usd REAL DEFAULT 0,
                    pnl_pct REAL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'OPEN',
                    stop_loss REAL,
                    take_profit REAL,
                    confidence INTEGER,
                    close_reason TEXT,
                    duration_minutes INTEGER,
                    timestamp_open DATETIME DEFAULT CURRENT_TIMESTAMP,
                    timestamp_close DATETIME
                )
            """)

            # Signals table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS signals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    bot_pair TEXT NOT NULL,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    technical_score REAL DEFAULT 0,
                    orderbook_score REAL DEFAULT 0,
                    onchain_score REAL DEFAULT 0,
                    sentiment_score REAL DEFAULT 0,
                    macro_score REAL DEFAULT 0,
                    master_score REAL DEFAULT 0,
                    confidence INTEGER DEFAULT 0,
                    decision TEXT DEFAULT 'HOLD',
                    raw_data TEXT
                )
            """)

            # Daily performance per bot
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS daily_performance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    bot_pair TEXT NOT NULL,
                    date DATE NOT NULL,
                    trades_total INTEGER DEFAULT 0,
                    trades_won INTEGER DEFAULT 0,
                    pnl_usd REAL DEFAULT 0,
                    pnl_pct REAL DEFAULT 0,
                    win_rate REAL DEFAULT 0,
                    capital_end REAL DEFAULT 0,
                    max_drawdown REAL DEFAULT 0,
                    UNIQUE(bot_pair, date)
                )
            """)

            # Capital allocations history
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS capital_allocations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    allocations TEXT NOT NULL,
                    total_capital REAL,
                    reason TEXT
                )
            """)

            # Macro signals
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS macro_signals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    direction TEXT NOT NULL,
                    agreement_pct REAL NOT NULL,
                    bots_agreeing INTEGER,
                    bots_total INTEGER,
                    action_taken TEXT
                )
            """)

            # Model versions
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS model_versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    bot_pair TEXT NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    version INTEGER DEFAULT 1,
                    old_weights TEXT,
                    new_weights TEXT,
                    win_rate_before REAL,
                    trades_analyzed INTEGER,
                    notes TEXT
                )
            """)

            # Backtest results
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS backtest_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    pair TEXT NOT NULL,
                    total_trades INTEGER,
                    win_rate REAL,
                    total_pnl REAL,
                    sharpe_ratio REAL,
                    max_drawdown REAL,
                    profit_factor REAL,
                    best_weights TEXT,
                    UNIQUE(pair)
                )
            """)

            # Reinforcement Learning Memory
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS reinforcement_memory (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trade_id INTEGER UNIQUE NOT NULL,
                    context TEXT,
                    reward REAL,
                    pnl_usd REAL,
                    hold_minutes INTEGER,
                    close_reason TEXT,
                    processed INTEGER DEFAULT 0,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (trade_id) REFERENCES trades(id)
                )
            """)

            # Add new columns to existing bots table (for existing databases)
            try:
                cursor.execute("ALTER TABLE bots ADD COLUMN backtest_win_rate REAL DEFAULT 0")
            except sqlite3.OperationalError:
                pass  # Column already exists

            try:
                cursor.execute("ALTER TABLE bots ADD COLUMN is_priority BOOLEAN DEFAULT 0")
            except sqlite3.OperationalError:
                pass  # Column already exists

        logger.info("[DB] All tables created successfully")

    # ==================== BOT OPERATIONS ====================

    def create_bot(self, pair, capital):
        """Create a new bot"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO bots (pair, capital_allocated, capital_current, capital_peak)
                VALUES (?, ?, ?, ?)
            """, (pair, capital, capital, capital))
            logger.info(f"[DB] Bot created: {pair} with ${capital:.2f}")

    def update_bot(self, pair, **kwargs):
        """Update bot fields"""
        if not kwargs:
            return

        with self.get_connection() as conn:
            cursor = conn.cursor()
            set_clause = ", ".join([f"{k} = ?" for k in kwargs.keys()])
            values = list(kwargs.values()) + [pair]
            cursor.execute(f"UPDATE bots SET {set_clause} WHERE pair = ?", values)

    def get_bot(self, pair):
        """Get bot by pair"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM bots WHERE pair = ?", (pair,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_all_bots(self):
        """Get all bots"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM bots ORDER BY total_pnl_usd DESC")
            return [dict(row) for row in cursor.fetchall()]

    def kill_bot(self, pair, reason):
        """Mark bot as killed"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE bots SET status = 'KILLED', last_active = ? WHERE pair = ?
            """, (datetime.now().isoformat(), pair))
            logger.warning(f"[DB] Bot killed: {pair} - Reason: {reason}")

    # ==================== TRADE OPERATIONS ====================

    def open_trade(self, **kwargs):
        """Open a new trade"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO trades (
                    bot_pair, mode, direction, entry_price, quantity,
                    position_size_usd, stop_loss, take_profit, confidence
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                kwargs['bot_pair'], kwargs['mode'], kwargs['direction'],
                kwargs['entry_price'], kwargs['quantity'], kwargs['position_size_usd'],
                kwargs['stop_loss'], kwargs['take_profit'], kwargs.get('confidence', 0)
            ))
            return cursor.lastrowid

    def close_trade(self, trade_id, exit_price, pnl_usd, pnl_pct, reason):
        """Close a trade"""
        with self.get_connection() as conn:
            cursor = conn.cursor()

            # Get trade open time to calculate duration
            cursor.execute("SELECT timestamp_open FROM trades WHERE id = ?", (trade_id,))
            row = cursor.fetchone()
            if row:
                open_time = datetime.fromisoformat(row['timestamp_open'])
                duration = int((datetime.now() - open_time).total_seconds() / 60)
            else:
                duration = 0

            cursor.execute("""
                UPDATE trades SET
                    exit_price = ?,
                    pnl_usd = ?,
                    pnl_pct = ?,
                    status = 'CLOSED',
                    close_reason = ?,
                    duration_minutes = ?,
                    timestamp_close = ?
                WHERE id = ?
            """, (exit_price, pnl_usd, pnl_pct, reason, duration, datetime.now().isoformat(), trade_id))

    def get_open_trades(self, pair=None):
        """Get open trades, optionally filtered by pair"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            if pair:
                cursor.execute("SELECT * FROM trades WHERE bot_pair = ? AND status = 'OPEN'", (pair,))
            else:
                cursor.execute("SELECT * FROM trades WHERE status = 'OPEN'")
            return [dict(row) for row in cursor.fetchall()]

    def get_trade_history(self, pair=None, limit=100, include_open=False):
        """Get trade history (closed by default, or include open if specified)"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            if include_open:
                # Return ALL trades (both OPEN and CLOSED)
                if pair:
                    cursor.execute("""
                        SELECT * FROM trades WHERE bot_pair = ?
                        ORDER BY timestamp_open DESC LIMIT ?
                    """, (pair, limit))
                else:
                    cursor.execute("""
                        SELECT * FROM trades
                        ORDER BY timestamp_open DESC LIMIT ?
                    """, (limit,))
            else:
                # Return only CLOSED trades
                if pair:
                    cursor.execute("""
                        SELECT * FROM trades WHERE bot_pair = ? AND status = 'CLOSED'
                        ORDER BY timestamp_close DESC LIMIT ?
                    """, (pair, limit))
                else:
                    cursor.execute("""
                        SELECT * FROM trades WHERE status = 'CLOSED'
                        ORDER BY timestamp_close DESC LIMIT ?
                    """, (limit,))
            return [dict(row) for row in cursor.fetchall()]

    # ==================== SIGNAL OPERATIONS ====================

    def save_signal(self, **kwargs):
        """Save signal snapshot"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO signals (
                    bot_pair, technical_score, orderbook_score, onchain_score,
                    sentiment_score, macro_score, master_score, confidence, decision, raw_data
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                kwargs['bot_pair'],
                kwargs.get('technical_score', 0),
                kwargs.get('orderbook_score', 0),
                kwargs.get('onchain_score', 0),
                kwargs.get('sentiment_score', 0),
                kwargs.get('macro_score', 0),
                kwargs.get('master_score', 0),
                kwargs.get('confidence', 0),
                kwargs.get('decision', 'HOLD'),
                kwargs.get('raw_data', '{}')
            ))

    def get_latest_signals(self):
        """Get latest signal for each bot"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM signals
                WHERE id IN (
                    SELECT MAX(id) FROM signals GROUP BY bot_pair
                )
            """)
            return [dict(row) for row in cursor.fetchall()]

    # ==================== PERFORMANCE OPERATIONS ====================

    def update_daily_performance(self, pair, perf_date, **kwargs):
        """Update or insert daily performance"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO daily_performance (
                    bot_pair, date, trades_total, trades_won, pnl_usd, pnl_pct, win_rate, capital_end, max_drawdown
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(bot_pair, date) DO UPDATE SET
                    trades_total = excluded.trades_total,
                    trades_won = excluded.trades_won,
                    pnl_usd = excluded.pnl_usd,
                    pnl_pct = excluded.pnl_pct,
                    win_rate = excluded.win_rate,
                    capital_end = excluded.capital_end,
                    max_drawdown = excluded.max_drawdown
            """, (
                pair, perf_date,
                kwargs.get('trades_total', 0),
                kwargs.get('trades_won', 0),
                kwargs.get('pnl_usd', 0),
                kwargs.get('pnl_pct', 0),
                kwargs.get('win_rate', 0),
                kwargs.get('capital_end', 0),
                kwargs.get('max_drawdown', 0)
            ))

    def get_daily_performance(self, pair, days=7):
        """Get daily performance for a bot"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM daily_performance
                WHERE bot_pair = ?
                ORDER BY date DESC
                LIMIT ?
            """, (pair, days))
            return [dict(row) for row in cursor.fetchall()]

    def get_swarm_summary(self):
        """Get summary stats for entire swarm"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT
                    COUNT(*) as total_bots,
                    SUM(capital_current) as total_capital,
                    SUM(total_pnl_usd) as total_pnl,
                    AVG(win_rate) as avg_win_rate,
                    SUM(total_trades) as total_trades
                FROM bots
                WHERE status = 'RUNNING'
            """)
            row = cursor.fetchone()
            return dict(row) if row else {}

    # ==================== CAPITAL OPERATIONS ====================

    def save_allocation(self, allocations, total, reason):
        """Save capital allocation snapshot"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO capital_allocations (allocations, total_capital, reason)
                VALUES (?, ?, ?)
            """, (json.dumps(allocations), total, reason))

    def get_latest_allocation(self):
        """Get most recent capital allocation"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM capital_allocations
                ORDER BY timestamp DESC
                LIMIT 1
            """)
            row = cursor.fetchone()
            if row:
                result = dict(row)
                result['allocations'] = json.loads(result['allocations'])
                return result
            return None

    # ==================== MACRO SIGNAL OPERATIONS ====================

    def save_macro_signal(self, direction, agreement_pct, bots_agreeing, bots_total, action):
        """Save cross-swarm macro signal"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO macro_signals (direction, agreement_pct, bots_agreeing, bots_total, action_taken)
                VALUES (?, ?, ?, ?, ?)
            """, (direction, agreement_pct, bots_agreeing, bots_total, action))

    def get_recent_macro_signals(self, hours=24):
        """Get recent macro signals"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM macro_signals
                WHERE timestamp >= datetime('now', '-' || ? || ' hours')
                ORDER BY timestamp DESC
            """, (hours,))
            return [dict(row) for row in cursor.fetchall()]

    # ==================== ADDITIONAL QUERY METHODS ====================

    def get_weekly_trades(self, pair):
        """Get trades from last 7 days for a specific pair"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM trades
                WHERE bot_pair = ? AND timestamp_close >= datetime('now', '-7 days')
                ORDER BY timestamp_close DESC
            """, (pair,))
            return [dict(row) for row in cursor.fetchall()]

    def get_signal_at_time(self, pair, timestamp):
        """Get signal snapshot at a specific time"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM signals
                WHERE bot_pair = ? AND timestamp <= ?
                ORDER BY timestamp DESC
                LIMIT 1
            """, (pair, timestamp))
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_trade_by_id(self, trade_id):
        """Get a specific trade by ID"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM trades WHERE id = ?", (trade_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_trade_hold_minutes(self, trade_id):
        """Get the hold time in minutes for a trade"""
        trade = self.get_trade_by_id(trade_id)
        if trade and trade.get('duration_minutes'):
            return trade['duration_minutes']
        return 0

    def get_today_pnl(self, pair):
        """Get today's P&L for a specific pair"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT COALESCE(SUM(pnl_usd), 0) as today_pnl
                FROM trades
                WHERE bot_pair = ? AND date(timestamp_close) = date('now')
            """, (pair,))
            row = cursor.fetchone()
            return row['today_pnl'] if row else 0

    def get_latest_signals(self):
        """Get latest signal for each pair"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM signals s1
                WHERE timestamp = (
                    SELECT MAX(timestamp) FROM signals s2
                    WHERE s2.bot_pair = s1.bot_pair
                )
                ORDER BY bot_pair
            """)
            return [dict(row) for row in cursor.fetchall()]

    def get_recent_signals(self, pair=None, hours=24):
        """Get recent signals within time period"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            if pair:
                cursor.execute("""
                    SELECT * FROM signals
                    WHERE bot_pair = ? AND timestamp >= datetime('now', '-' || ? || ' hours')
                    ORDER BY timestamp DESC
                """, (pair, hours))
            else:
                cursor.execute("""
                    SELECT * FROM signals
                    WHERE timestamp >= datetime('now', '-' || ? || ' hours')
                    ORDER BY timestamp DESC
                """, (hours,))
            return [dict(row) for row in cursor.fetchall()]

    # ==================== MODEL VERSION OPERATIONS ====================

    def save_model_version(self, pair, version, old_weights, new_weights, win_rate, trades, notes):
        """Save model version update"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO model_versions (
                    bot_pair, version, old_weights, new_weights, win_rate_before, trades_analyzed, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (pair, version, json.dumps(old_weights), json.dumps(new_weights), win_rate, trades, notes))

    # ==================== BACKTEST OPERATIONS ====================

    def save_backtest_results(self, results: dict):
        """Save backtest results per pair"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            for pair, r in results.items():
                cursor.execute("""
                    INSERT INTO backtest_results (
                        pair, total_trades, win_rate, total_pnl, sharpe_ratio,
                        max_drawdown, profit_factor, best_weights
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(pair) DO UPDATE SET
                        run_at = CURRENT_TIMESTAMP,
                        total_trades = excluded.total_trades,
                        win_rate = excluded.win_rate,
                        total_pnl = excluded.total_pnl,
                        sharpe_ratio = excluded.sharpe_ratio,
                        max_drawdown = excluded.max_drawdown,
                        profit_factor = excluded.profit_factor,
                        best_weights = excluded.best_weights
                """, (
                    pair,
                    r.get('total_trades', 0),
                    r.get('win_rate', 0),
                    r.get('total_pnl', 0),
                    r.get('sharpe_ratio', 0),
                    r.get('max_drawdown', 0),
                    r.get('profit_factor', 0),
                    json.dumps(r.get('best_agent_weights', {}))
                ))
        logger.info(f"[DB] Saved backtest results for {len(results)} pairs")

    def get_backtest_results(self) -> list:
        """Fetch all backtest results for dashboard display"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM backtest_results
                ORDER BY win_rate DESC
            """)
            results = [dict(row) for row in cursor.fetchall()]
            # Parse JSON best_weights back to dict
            for r in results:
                if r.get('best_weights'):
                    r['best_weights'] = json.loads(r['best_weights'])
            return results

    # ==================== COS OPERATIONS ====================

    def get_cos_trades(self, days: int = 1) -> list:
        """Get COS trades from last N days"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM trades
                WHERE bot_pair LIKE 'COS_%'
                  AND timestamp_open >= datetime('now', '-' || ? || ' days')
                  AND status = 'CLOSED'
                ORDER BY timestamp_open DESC
            """, (days,))
            return [dict(row) for row in cursor.fetchall()]

    def get_cos_status(self) -> dict:
        """Get COS performance summary for today"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT
                    COUNT(*) as total_trades,
                    SUM(CASE WHEN pnl_usd > 0 THEN 1 ELSE 0 END) as wins,
                    SUM(pnl_usd) as total_pnl,
                    AVG(pnl_usd) as avg_pnl
                FROM trades
                WHERE bot_pair LIKE 'COS_%'
                  AND status = 'CLOSED'
                  AND date(timestamp_open) = date('now')
            """)
            row = cursor.fetchone()
            if row:
                result = dict(row)
                # Handle None values
                result['total_trades'] = result['total_trades'] or 0
                result['wins'] = result['wins'] or 0
                result['total_pnl'] = round(result['total_pnl'] or 0, 2)
                result['avg_pnl'] = round(result['avg_pnl'] or 0, 2)
                result['win_rate'] = round(result['wins'] / max(result['total_trades'], 1), 4)
                return result
            return {'total_trades': 0, 'wins': 0, 'total_pnl': 0, 'avg_pnl': 0, 'win_rate': 0}

    # ==================== REINFORCEMENT LEARNING OPERATIONS ====================

    def save_rl_context(self, trade_id: int, context_json: str):
        """Save RL context snapshot when trade opens"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO reinforcement_memory (trade_id, context, reward, processed)
                VALUES (?, ?, NULL, 0)
            """, (trade_id, context_json))

    def update_rl_context(self, trade_id: int, reward: float, pnl_usd: float,
                           hold_minutes: int, close_reason: str):
        """Update RL record when trade closes"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE reinforcement_memory
                SET reward = ?, pnl_usd = ?, hold_minutes = ?,
                    close_reason = ?, processed = 1
                WHERE trade_id = ?
            """, (reward, pnl_usd, hold_minutes, close_reason, trade_id))

    def get_rl_experiences(self, pair: str = None, days: int = 30) -> list:
        """Get RL experiences for analysis"""
        with self.get_connection() as conn:
            cursor = conn.cursor()

            if pair:
                cursor.execute("""
                    SELECT rm.*, t.bot_pair, t.direction, t.pnl_usd
                    FROM reinforcement_memory rm
                    JOIN trades t ON rm.trade_id = t.id
                    WHERE rm.processed = 1
                      AND rm.reward IS NOT NULL
                      AND t.timestamp_close >= datetime('now', '-' || ? || ' days')
                      AND t.bot_pair = ?
                    ORDER BY t.timestamp_close DESC
                """, (days, pair))
            else:
                cursor.execute("""
                    SELECT rm.*, t.bot_pair, t.direction, t.pnl_usd
                    FROM reinforcement_memory rm
                    JOIN trades t ON rm.trade_id = t.id
                    WHERE rm.processed = 1
                      AND rm.reward IS NOT NULL
                      AND t.timestamp_close >= datetime('now', '-' || ? || ' days')
                    ORDER BY t.timestamp_close DESC
                """, (days,))

            return [dict(row) for row in cursor.fetchall()]
