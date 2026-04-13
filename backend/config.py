import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # Binance
    BINANCE_API_KEY = os.getenv("BINANCE_API_KEY")
    BINANCE_API_SECRET = os.getenv("BINANCE_API_SECRET")
    BINANCE_TESTNET = os.getenv("BINANCE_TESTNET", "false").lower() == "true"

    # Trading Mode
    TRADING_MODE = os.getenv("TRADING_MODE", "PAPER")
    IS_PAPER = TRADING_MODE == "PAPER"

    # Capital
    TOTAL_CAPITAL = float(os.getenv("TOTAL_CAPITAL", 5000))
    TRADING_PAIRS = os.getenv(
        "TRADING_PAIRS",
        "BTCUSDT,ETHUSDT,BNBUSDT,SOLUSDT,ADAUSDT,AVAXUSDT,DOTUSDT,LINKUSDT,MATICUSDT,XRPUSDT,NEARUSDT,ATOMUSDT,ARBUSDT,OPUSDT,INJUSDT,SUIUSDT,APTUSDT,SEIUSDT,TIAUSDT,FETUSDT"
    ).split(",")

    # Risk Settings
    MAX_POSITION_SIZE_PCT = float(os.getenv("MAX_POSITION_SIZE_PCT", 0.10))
    MAX_DAILY_LOSS_PCT = float(os.getenv("MAX_DAILY_LOSS_PCT", 0.03))
    MAX_DRAWDOWN_PCT = float(os.getenv("MAX_DRAWDOWN_PCT", 0.15))
    STOP_LOSS_PCT = float(os.getenv("STOP_LOSS_PCT", 0.015))
    TAKE_PROFIT_PCT = float(os.getenv("TAKE_PROFIT_PCT", 0.03))
    MIN_SIGNAL_CONFIDENCE = int(os.getenv("MIN_SIGNAL_CONFIDENCE", 65))

    # Swarm Settings
    MIN_BOT_WIN_RATE = float(os.getenv("MIN_BOT_WIN_RATE", 0.45))
    MAX_CAPITAL_PER_BOT_PCT = float(os.getenv("MAX_CAPITAL_PER_BOT_PCT", 0.20))
    MIN_CAPITAL_PER_BOT_PCT = float(os.getenv("MIN_CAPITAL_PER_BOT_PCT", 0.02))
    CROSS_SWARM_THRESHOLD = float(os.getenv("CROSS_SWARM_THRESHOLD", 0.65))

    # Cycle & Candle Settings
    CANDLE_INTERVAL = os.getenv("CANDLE_INTERVAL", "3m")
    CANDLE_LIMIT = int(os.getenv("CANDLE_LIMIT", 200))

    # Server
    API_PORT = int(os.getenv("API_PORT", 8000))
    DASHBOARD_PORT = int(os.getenv("DASHBOARD_PORT", 5173))
    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./swarm.db")

    # Scalping TP/SL per asset class
    STANDARD_STOP_LOSS_PCT = float(os.getenv("STANDARD_STOP_LOSS_PCT", 0.008))
    STANDARD_TAKE_PROFIT_PCT = float(os.getenv("STANDARD_TAKE_PROFIT_PCT", 0.016))
    MID_STOP_LOSS_PCT = float(os.getenv("MID_STOP_LOSS_PCT", 0.006))
    MID_TAKE_PROFIT_PCT = float(os.getenv("MID_TAKE_PROFIT_PCT", 0.012))
    MEME_STOP_LOSS_PCT = float(os.getenv("MEME_STOP_LOSS_PCT", 0.004))
    MEME_TAKE_PROFIT_PCT = float(os.getenv("MEME_TAKE_PROFIT_PCT", 0.010))
    MAX_HOLD_MINUTES = int(os.getenv("MAX_HOLD_MINUTES", 15))

    # Asset Classification
    STANDARD_PAIRS = ['BTCUSDT', 'ETHUSDT', 'BNBUSDT']

    MID_PAIRS = [
        'SOLUSDT', 'AVAXUSDT', 'DOTUSDT', 'LINKUSDT', 'MATICUSDT',
        'XRPUSDT', 'NEARUSDT', 'ATOMUSDT', 'ARBUSDT', 'OPUSDT',
        'INJUSDT', 'SUIUSDT', 'APTUSDT', 'SEIUSDT', 'TIAUSDT',
        'FETUSDT', 'UNIUSDT', 'LDOUSDT', 'AAVEUSDT', 'RUNEUSDT',
        'RENDERUSDT', 'TAOUSDT', 'WLDUSDT', 'SANDUSDT', 'AXSUSDT',
        'GMTUSDT', 'CRVUSDT', 'MKRUSDT', 'HBARUSDT', 'ICPUSDT',
        'EGLDUSDT', 'ALGOUSDT', 'KASUSDT'
    ]

    MEME_PAIRS = ['PEPEUSDT', 'WIFUSDT', 'DOGEUSDT', 'BONKUSDT', 'SHIBUSDT']

    # Leverage settings
    LEVERAGE_ENABLED = os.getenv("LEVERAGE_ENABLED", "false").lower() == "true"
    MAX_LEVERAGE_STANDARD = float(os.getenv("MAX_LEVERAGE_STANDARD", 5.0))
    MAX_LEVERAGE_MID = float(os.getenv("MAX_LEVERAGE_MID", 3.0))
    MAX_LEVERAGE_MEME = float(os.getenv("MAX_LEVERAGE_MEME", 2.0))

    LEVERAGE_TIER_1_5X = float(os.getenv("LEVERAGE_TIER_1_5X_WINRATE", 0.52))
    LEVERAGE_TIER_2X = float(os.getenv("LEVERAGE_TIER_2X_WINRATE", 0.55))
    LEVERAGE_TIER_3X = float(os.getenv("LEVERAGE_TIER_3X_WINRATE", 0.60))
    LEVERAGE_TIER_4X = float(os.getenv("LEVERAGE_TIER_4X_WINRATE", 0.65))
    LEVERAGE_TIER_5X = float(os.getenv("LEVERAGE_TIER_5X_WINRATE", 0.70))

    @staticmethod
    def get_pair_class(pair: str) -> str:
        """Returns asset class: STANDARD, MEME, or MID"""
        if pair in Config.STANDARD_PAIRS:
            return 'STANDARD'
        elif pair in Config.MEME_PAIRS:
            return 'MEME'
        else:
            return 'MID'

    @staticmethod
    def get_sl_tp(pair: str) -> tuple:
        """Returns (stop_loss_pct, take_profit_pct) for the pair"""
        pair_class = Config.get_pair_class(pair)
        if pair_class == 'STANDARD':
            return (Config.STANDARD_STOP_LOSS_PCT, Config.STANDARD_TAKE_PROFIT_PCT)
        elif pair_class == 'MEME':
            return (Config.MEME_STOP_LOSS_PCT, Config.MEME_TAKE_PROFIT_PCT)
        else:
            return (Config.MID_STOP_LOSS_PCT, Config.MID_TAKE_PROFIT_PCT)

    @property
    def capital_per_bot(self):
        """Equal distribution at start"""
        return self.TOTAL_CAPITAL / len(self.TRADING_PAIRS)

    @property
    def cycle_interval_minutes(self):
        """3 minutes always — no more paper/live distinction"""
        return int(os.getenv("CYCLE_INTERVAL_MINUTES", 3))

config = Config()
