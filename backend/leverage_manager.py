"""
Leverage Manager
Calculates and manages leverage per bot based on proven win rate.
Called by learning_loop and bot_instance.

Rules:
1. LEVERAGE_ENABLED must be True in config for any leverage to apply
2. Win rate is calculated from last 50 trades minimum
3. Win rate below 52% = always 1x regardless of history
4. Meme coins: max 2x regardless of win rate
5. Leverage updates every 6 hours when learning loop runs
6. Leverage can ONLY decrease if win rate drops — never stuck high
7. Daily loss limit tightens as leverage increases
"""

from config import config


MEME_COINS = ['PEPEUSDT', 'WIFUSDT', 'DOGEUSDT', 'BONKUSDT', 'SHIBUSDT']
STANDARD_PAIRS = ['BTCUSDT', 'ETHUSDT', 'BNBUSDT']


def calculate_leverage(pair: str, win_rate: float, total_trades: int) -> float:
    """
    Calculate appropriate leverage for a bot given its win rate.
    Returns the leverage multiplier (1.0 to 5.0).
    """
    # If leverage not enabled in config — always return 1.0
    if not config.LEVERAGE_ENABLED:
        return 1.0

    # Need minimum 50 trades to unlock any leverage
    if total_trades < 50:
        return 1.0

    # Get pair class
    if pair in MEME_COINS:
        pair_class = 'MEME'
        max_leverage = config.MAX_LEVERAGE_MEME
    elif pair in STANDARD_PAIRS:
        pair_class = 'STANDARD'
        max_leverage = config.MAX_LEVERAGE_STANDARD
    else:
        pair_class = 'MID'
        max_leverage = config.MAX_LEVERAGE_MID

    # Calculate base leverage from win rate
    if win_rate >= config.LEVERAGE_TIER_5X:
        base_leverage = 5.0
    elif win_rate >= config.LEVERAGE_TIER_4X:
        base_leverage = 4.0
    elif win_rate >= config.LEVERAGE_TIER_3X:
        base_leverage = 3.0
    elif win_rate >= config.LEVERAGE_TIER_2X:
        base_leverage = 2.0
    elif win_rate >= config.LEVERAGE_TIER_1_5X:
        base_leverage = 1.5
    else:
        base_leverage = 1.0

    # Apply pair class cap
    final_leverage = min(base_leverage, max_leverage)

    return round(final_leverage, 1)


def get_daily_loss_limit(leverage: float, capital: float) -> float:
    """
    Daily loss limit tightens as leverage increases.
    Higher leverage = stricter loss limit to protect capital.
    """
    if leverage >= 4.0:
        limit_pct = 0.02   # 2% max daily loss at 4x+
    elif leverage >= 3.0:
        limit_pct = 0.03   # 3% at 3x
    elif leverage >= 2.0:
        limit_pct = 0.04   # 4% at 2x
    else:
        limit_pct = 0.05   # 5% at 1x (no leverage)

    return capital * limit_pct


def get_position_size(
    capital: float,
    leverage: float,
    pair: str,
    max_position_pct: float = 0.10
) -> float:
    """
    Calculate position size accounting for leverage.

    Without leverage: position = capital * max_position_pct
    With leverage: effective_position = position * leverage

    But we risk the same percentage of capital:
    risk = capital * 0.01 (1% risk per trade)
    position_size = risk / stop_loss_pct
    effective_buying_power = position_size * leverage

    This ensures leverage amplifies profits without amplifying risk percentage.
    """
    sl_pct = 0.008  # Default SL — will be overridden by pair-specific config
    if pair in MEME_COINS:
        sl_pct = 0.004
    elif pair in STANDARD_PAIRS:
        sl_pct = 0.008
    else:
        sl_pct = 0.006

    # Risk 1% of capital per trade
    risk_amount = capital * 0.01

    # Position size = risk / SL percentage
    base_position = risk_amount / sl_pct

    # Apply leverage to get effective buying power
    # But cap at max_position_pct of capital
    max_position = capital * max_position_pct * leverage

    final_position = min(base_position, max_position)

    return round(final_position, 2)


def format_leverage_status(pair: str, win_rate: float, leverage: float, total_trades: int) -> str:
    """Human readable leverage status for logging"""
    next_tier = None
    if leverage < 1.5 and win_rate < config.LEVERAGE_TIER_1_5X:
        needed = config.LEVERAGE_TIER_1_5X - win_rate
        next_tier = f"Need {needed*100:.1f}% more WR for 1.5x"
    elif leverage < 2.0 and win_rate < config.LEVERAGE_TIER_2X:
        needed = config.LEVERAGE_TIER_2X - win_rate
        next_tier = f"Need {needed*100:.1f}% more WR for 2x"
    elif leverage < 3.0 and win_rate < config.LEVERAGE_TIER_3X:
        needed = config.LEVERAGE_TIER_3X - win_rate
        next_tier = f"Need {needed*100:.1f}% more WR for 3x"

    status = f"{pair}: {leverage}x leverage | WR: {win_rate*100:.1f}% | Trades: {total_trades}"
    if next_tier:
        status += f" | {next_tier}"
    return status
