"""
Crypto Swarm - Main Orchestrator
Initializes and coordinates the entire swarm system
"""

import os
import sys
import logging
import asyncio
import signal
from datetime import datetime
from apscheduler.triggers.cron import CronTrigger

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from config import Config
from database import Database
from swarm_manager import SwarmManager
from master_coordinator import MasterCoordinator
from learning_loop import LearningLoop
from reinforcement_learner import ReinforcementLearner
from paper_trading import PaperTradingEngine
from backtester import Backtester
from cos_bot import COSBot
from cos_analyzer import COSAnalyzer
from api_server import app, init_api, init_cos, ws_manager
import api_server
import uvicorn
from binance.client import Client

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


class CryptoSwarm:
    def __init__(self):
        self.config = None
        self.db = None
        self.client = None
        self.paper_engine = None
        self.swarm_manager = None
        self.coordinator = None
        self.learning_loop = None
        self.api_server = None

        logger.info("="*80)
        logger.info("🚀 CRYPTO SWARM INITIALIZING")
        logger.info("="*80)

    def initialize(self):
        """Initialize all components"""

        # 1. Load configuration
        logger.info("[INIT] Loading configuration...")
        self.config = Config()
        logger.info(f"[INIT] ✓ Config loaded | Total capital: ${self.config.TOTAL_CAPITAL} | Pairs: {len(self.config.TRADING_PAIRS)}")

        # 2. Initialize database
        logger.info("[INIT] Initializing database...")
        self.db = Database(self.config.DATABASE_URL)
        logger.info("[INIT] ✓ Database connected")

        # 3. Initialize Binance client
        logger.info("[INIT] Connecting to Binance...")
        if self.config.BINANCE_TESTNET:
            self.client = Client(
                self.config.BINANCE_API_KEY,
                self.config.BINANCE_API_SECRET,
                testnet=True
            )
            logger.info("[INIT] ✓ Binance TESTNET connected")
        else:
            self.client = Client(
                self.config.BINANCE_API_KEY,
                self.config.BINANCE_API_SECRET
            )
            logger.info("[INIT] ✓ Binance MAINNET connected")

        # 4. Initialize paper trading engine
        logger.info("[INIT] Initializing paper trading engine...")
        self.paper_engine = PaperTradingEngine(self.config, self.db)
        logger.info("[INIT] ✓ Paper trading engine ready")

        # 5. Initialize swarm manager
        logger.info("[INIT] Initializing swarm manager...")
        self.swarm_manager = SwarmManager(
            self.config,
            self.db,
            self.client,
            self.paper_engine,
            ws_manager
        )
        self.swarm_manager.initialize()
        logger.info(f"[INIT] ✓ Swarm manager ready | {len(self.swarm_manager.bots)} bots spawned")

        # 6. Initialize master coordinator
        logger.info("[INIT] Initializing master coordinator...")
        self.coordinator = MasterCoordinator(
            self.swarm_manager,
            self.db,
            self.config,
            ws_manager
        )
        logger.info("[INIT] ✓ Master coordinator ready")

        # 7. Initialize learning loop
        logger.info("[INIT] Initializing learning loop...")
        self.learning_loop = LearningLoop(self.db, self.config)
        logger.info("[INIT] ✓ Learning loop ready")

        # 7b. Initialize Reinforcement Learning layer
        logger.info("[INIT] Initializing reinforcement learning layer...")
        self.rl_learner = ReinforcementLearner(self.db)

        # Give RL learner to each bot
        for pair, bot in self.swarm_manager.bots.items():
            bot.rl_learner = self.rl_learner

        logger.info("[INIT] ✓ Reinforcement learning layer initialized")

        # 8. Initialize API server
        logger.info("[INIT] Initializing API server...")
        init_api(self.swarm_manager, self.db, self.config)
        logger.info(f"[INIT] ✓ API server ready on port {self.config.API_PORT}")

        # 9. Initialize and start backtester with threshold analysis
        logger.info("[INIT] Initializing threshold analysis backtester...")
        backtester = Backtester(self.config, self.db, self.client, ws_manager)

        # Run threshold analysis on top 3 pairs at 50%, 55%, 60% confidence
        # This runs in background thread
        import threading
        def run_threshold_backtest():
            test_pairs = ['BTCUSDT', 'ETHUSDT', 'AVAXUSDT']
            test_thresholds = [50, 55, 60]
            backtester.run_threshold_analysis(test_pairs, test_thresholds, self.swarm_manager)

        thread = threading.Thread(target=run_threshold_backtest, daemon=True)
        thread.start()
        logger.info("[INIT] ✓ Threshold analysis backtester started in background")
        logger.info("[INIT]    Testing BTCUSDT, ETHUSDT, AVAXUSDT at 50%, 55%, 60% confidence")

        # 10. Initialize BTC Scalper (COS)
        logger.info("[INIT] Initializing BTC Scalper (COS)...")
        self.cos_bot = COSBot(self.config, self.db, self.client, self.paper_engine, ws_manager)
        self.cos_analyzer = COSAnalyzer(self.db, self.cos_bot)

        # Initialize COS in API server
        init_cos(self.cos_bot)

        # Start COS bot
        self.cos_bot.start()
        logger.info("[INIT] ✓ BTC Scalper (COS) started")

        logger.info("="*80)
        logger.info("✅ ALL SYSTEMS INITIALIZED")
        logger.info("="*80)

    def setup_schedulers(self):
        """Setup all scheduled tasks"""
        logger.info("\n" + "="*80)
        logger.info("⏰ SETTING UP SCHEDULERS")
        logger.info("="*80)

        # Start swarm manager scheduler (15min cycles, hourly kill checks, etc.)
        self.swarm_manager.start_scheduler()

        # Add weekly rebalance (Sunday 00:00 UTC)
        self.swarm_manager.scheduler.add_job(
            self.coordinator.weekly_rebalance,
            CronTrigger(day_of_week='sun', hour=0, minute=0),
            id='weekly_rebalance'
        )
        logger.info("[SCHEDULER] ✓ Weekly capital rebalance scheduled (Sunday 00:00 UTC)")

        # Accelerated learning loop during PAPER mode
        if self.config.IS_PAPER:
            # Run learning loop every 6 hours during paper mode
            self.swarm_manager.scheduler.add_job(
                self.learning_loop.run_for_all_bots,
                'interval',
                hours=6,
                id='learning_6h'
            )
            logger.info("[SCHEDULER] ✓ PAPER MODE: Learning loop set to run every 6 hours")

            # Run RL analysis every 6 hours, offset by 30 minutes
            self.swarm_manager.scheduler.add_job(
                lambda: self.rl_learner.run_for_swarm(self.swarm_manager),
                'interval',
                hours=6,
                minutes=30,
                id='rl_analysis'
            )
            logger.info("[SCHEDULER] ✓ PAPER MODE: RL analysis set to run every 6 hours (offset 30 mins)")
        else:
            # Weekly learning loop for live mode
            self.swarm_manager.scheduler.add_job(
                self.learning_loop.run_for_all_bots,
                CronTrigger(day_of_week='sun', hour=1),
                id='weekly_learning'
            )
            logger.info("[SCHEDULER] ✓ Weekly learning loop scheduled (Sunday 01:00 UTC)")

            # Run RL analysis every 6 hours, offset by 30 minutes
            self.swarm_manager.scheduler.add_job(
                lambda: self.rl_learner.run_for_swarm(self.swarm_manager),
                'interval',
                hours=6,
                minutes=30,
                id='rl_analysis'
            )
            logger.info("[SCHEDULER] ✓ RL analysis set to run every 6 hours (offset 30 mins)")

        # Add weekly report (Sunday 01:00 UTC)
        self.swarm_manager.scheduler.add_job(
            self.coordinator.generate_weekly_report,
            CronTrigger(day_of_week='sun', hour=1, minute=0),
            id='weekly_report'
        )
        logger.info("[SCHEDULER] ✓ Weekly report scheduled (Sunday 01:00 UTC)")

        # Add cross-swarm signal check (every hour)
        self.swarm_manager.scheduler.add_job(
            self.coordinator.check_cross_swarm_signal,
            'interval',
            hours=1,
            id='cross_swarm_check'
        )
        logger.info("[SCHEDULER] ✓ Cross-swarm signal check scheduled (every 1 hour)")

        # COS daily analyzer (runs at 00:30 UTC)
        self.swarm_manager.scheduler.add_job(
            self.cos_analyzer.run_daily_analysis,
            'cron',
            hour=0,
            minute=30,
            id='cos_daily_analysis'
        )
        logger.info("[SCHEDULER] ✓ COS daily analyzer scheduled (00:30 UTC)")

        logger.info("="*80)
        logger.info("✅ ALL SCHEDULERS ACTIVE")
        logger.info("="*80 + "\n")

    def start_api_server(self):
        """Start the FastAPI server"""
        logger.info("\n" + "="*80)
        logger.info("🌐 STARTING API SERVER")
        logger.info("="*80)

        config = uvicorn.Config(
            app,
            host="0.0.0.0",
            port=self.config.API_PORT,
            log_level="info"
        )
        server = uvicorn.Server(config)

        logger.info(f"[API] Server starting on http://0.0.0.0:{self.config.API_PORT}")
        logger.info(f"[API] WebSocket endpoint: ws://0.0.0.0:{self.config.API_PORT}/ws")
        logger.info(f"[API] Dashboard should run on port {self.config.DASHBOARD_PORT}")
        logger.info("="*80 + "\n")

        # Run server (blocking)
        server.run()

    def shutdown(self, signum=None, frame=None):
        """Gracefully shutdown the swarm"""
        logger.info("\n" + "="*80)
        logger.info("🛑 SHUTTING DOWN SWARM")
        logger.info("="*80)

        if hasattr(self, 'cos_bot') and self.cos_bot:
            self.cos_bot.stop()
            logger.info("[SHUTDOWN] COS bot stopped")

        if self.swarm_manager:
            self.swarm_manager.shutdown()

        logger.info("="*80)
        logger.info("✅ SWARM SHUTDOWN COMPLETE")
        logger.info("="*80 + "\n")

        sys.exit(0)

    def run(self):
        """Main entry point"""

        # Setup signal handlers for graceful shutdown
        signal.signal(signal.SIGINT, self.shutdown)
        signal.signal(signal.SIGTERM, self.shutdown)

        try:
            # Initialize all components
            self.initialize()

            # Setup schedulers
            self.setup_schedulers()

            # Print welcome message
            self.print_welcome()

            # Start API server (blocking)
            self.start_api_server()

        except KeyboardInterrupt:
            logger.info("\n[MAIN] Received keyboard interrupt")
            self.shutdown()

        except Exception as e:
            logger.error(f"[MAIN] Fatal error: {e}", exc_info=True)
            self.shutdown()

    def print_welcome(self):
        """Print welcome message with system status"""
        logger.info("\n" + "="*80)
        logger.info("🐝 CRYPTO SWARM IS LIVE")
        logger.info("="*80)
        logger.info(f"Total Bots: {len(self.swarm_manager.bots)}")
        logger.info(f"Total Capital: ${self.config.TOTAL_CAPITAL}")
        logger.info(f"Capital per Bot: ${self.config.capital_per_bot:.2f}")
        logger.info(f"Trading Mode: {self.config.TRADING_MODE}")
        logger.info(f"Cross-Swarm Threshold: {self.config.CROSS_SWARM_THRESHOLD:.0%}")
        logger.info("")
        logger.info("📊 Trading Pairs:")
        for pair in self.config.TRADING_PAIRS:
            logger.info(f"   • {pair}")
        logger.info("")
        logger.info("⏱️  Schedule:")
        logger.info("   • Trading Cycle: Every 3 minutes (3m candles)")
        logger.info("   • Candle Interval: 3m")
        daily_decisions_per_bot = 480  # 24 hours * 60 minutes / 3 minutes
        total_daily_decisions = len(self.config.TRADING_PAIRS) * daily_decisions_per_bot
        logger.info(f"   • Daily Decisions: {total_daily_decisions:,} (per bot: {daily_decisions_per_bot})")
        logger.info("   • Kill Check: Every 1 hour")
        logger.info("   • Health Check: Every 30 minutes")
        logger.info("   • Capital Rebalance: Weekly (Sunday 00:00 UTC)")
        logger.info("   • Learning Loop: Weekly (Sunday 00:30 UTC)")
        logger.info("   • Performance Report: Weekly (Sunday 01:00 UTC)")
        logger.info("")
        logger.info("🎯 Risk Settings:")
        logger.info(f"   • Max Position Size: {self.config.MAX_POSITION_SIZE_PCT:.1%}")
        logger.info(f"   • Max Daily Loss: {self.config.MAX_DAILY_LOSS_PCT:.1%}")
        logger.info(f"   • Max Drawdown: {self.config.MAX_DRAWDOWN_PCT:.1%}")
        logger.info(f"   • Stop Loss: {self.config.STOP_LOSS_PCT:.1%}")
        logger.info(f"   • Take Profit: {self.config.TAKE_PROFIT_PCT:.1%}")
        logger.info(f"   • Min Signal Confidence: {self.config.MIN_SIGNAL_CONFIDENCE}%")
        logger.info("")
        logger.info("🎯 BTC Scalper (COS):")
        logger.info(f"   • BTC Scalper: ACTIVE (96 candles/day)")
        logger.info(f"   • COS Capital: ${self.cos_bot.CAPITAL}")
        logger.info(f"   • COS Dashboard: http://localhost:{self.config.DASHBOARD_PORT} -> BTC SCALPER tab")
        logger.info("")
        logger.info("🔗 Endpoints:")
        logger.info(f"   • API: http://localhost:{self.config.API_PORT}")
        logger.info(f"   • WebSocket: ws://localhost:{self.config.API_PORT}/ws")
        logger.info(f"   • Dashboard: http://localhost:{self.config.DASHBOARD_PORT}")
        logger.info("")
        logger.info("🎮 Control:")
        logger.info("   • Ctrl+C to shutdown gracefully")
        logger.info("="*80 + "\n")


def main():
    """Entry point"""
    swarm = CryptoSwarm()
    swarm.run()


if __name__ == "__main__":
    main()
