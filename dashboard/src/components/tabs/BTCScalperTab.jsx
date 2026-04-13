import { useState } from 'react';
import { useCOSData } from '../../hooks/useCOSData';
import { useWebSocket } from '../../hooks/useWebSocket';
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, ReferenceLine, AreaChart, Area } from 'recharts';

// ================================================================
// Candle Countdown Ring Component
// ================================================================
function CandleCountdown({ seconds, inEntryWindow }) {
  const total = 180;
  const pct = seconds / total;
  const radius = 54;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference * pct;

  const phase =
    seconds > 120 ? { label: 'READING', color: 'var(--text-dim)' } :
    seconds > 105 ? { label: 'ANALYZING', color: 'var(--yellow)' } :
    inEntryWindow ? { label: 'ENTRY WINDOW', color: 'var(--cyan)' } :
    seconds > 60 ? { label: 'MONITORING', color: 'var(--blue)' } :
    { label: 'EXITING', color: 'var(--red)' };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '8px' }}>
      <svg width="130" height="130" viewBox="0 0 130 130">
        {/* Background ring */}
        <circle
          cx="65" cy="65" r={radius}
          fill="none"
          stroke="var(--border-dim)"
          strokeWidth="8"
        />
        {/* Progress ring */}
        <circle
          cx="65" cy="65" r={radius}
          fill="none"
          stroke={inEntryWindow ? 'var(--cyan)' : 'var(--blue)'}
          strokeWidth="8"
          strokeDasharray={circumference}
          strokeDashoffset={strokeDashoffset}
          strokeLinecap="round"
          transform="rotate(-90 65 65)"
          style={{
            transition: 'stroke-dashoffset 1s linear',
            filter: inEntryWindow ? 'drop-shadow(0 0 6px var(--cyan))' : 'none'
          }}
        />
        {/* Center text */}
        <text x="65" y="58" textAnchor="middle" fill="var(--text-primary)"
          style={{ fontFamily: 'Share Tech Mono', fontSize: '22px', fontWeight: 700 }}>
          {String(Math.floor(seconds / 60)).padStart(2, '0')}:{String(seconds % 60).padStart(2, '0')}
        </text>
        <text x="65" y="76" textAnchor="middle" fill="var(--text-dim)"
          style={{ fontFamily: 'Rajdhani', fontSize: '10px', letterSpacing: '1px' }}>
          NEXT CANDLE
        </text>
      </svg>
      <div style={{
        fontFamily: 'var(--font-display)',
        fontSize: '11px',
        letterSpacing: '2px',
        color: phase.color,
        padding: '3px 12px',
        border: `1px solid ${phase.color}44`,
        borderRadius: '2px',
        background: `${phase.color}11`,
      }}>{phase.label}</div>
    </div>
  );
}

// ================================================================
// Order Flow Meter Component
// ================================================================
function OrderFlowMeter({ buyRatio }) {
  const buy = Math.round((buyRatio || 0.5) * 100);
  const sell = 100 - buy;
  const isBullish = buy > 62;
  const isBearish = sell > 62;

  return (
    <div style={{ width: '100%' }}>
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        marginBottom: '6px',
        fontFamily: 'var(--font-mono)',
        fontSize: '12px',
      }}>
        <span style={{ color: 'var(--green)', fontWeight: 700 }}>BUY {buy}%</span>
        <span style={{ color: 'var(--text-dim)', fontSize: '10px' }}>ORDER FLOW</span>
        <span style={{ color: 'var(--red)', fontWeight: 700 }}>SELL {sell}%</span>
      </div>

      {/* Flow bar */}
      <div style={{
        height: '20px',
        background: 'var(--border-dim)',
        borderRadius: '10px',
        overflow: 'hidden',
        display: 'flex',
        position: 'relative',
      }}>
        <div style={{
          width: `${buy}%`,
          background: isBullish
            ? 'linear-gradient(90deg, #00e676, #00c853)'
            : 'linear-gradient(90deg, #66bb6a, #43a047)',
          borderRadius: '10px 0 0 10px',
          transition: 'width 0.5s ease',
          boxShadow: isBullish ? '0 0 10px rgba(0,230,118,0.5)' : 'none',
        }} />
        <div style={{
          width: `${sell}%`,
          background: isBearish
            ? 'linear-gradient(90deg, #ef5350, #ff1744)'
            : 'linear-gradient(90deg, #ef9a9a, #ef5350)',
          borderRadius: '0 10px 10px 0',
          transition: 'width 0.5s ease',
          boxShadow: isBearish ? '0 0 10px rgba(255,23,68,0.5)' : 'none',
        }} />

        {/* Center line */}
        <div style={{
          position: 'absolute',
          left: '50%',
          top: 0,
          bottom: 0,
          width: '2px',
          background: 'var(--bg-void)',
          transform: 'translateX(-50%)',
        }} />
      </div>

      {/* Signal label */}
      <div style={{ textAlign: 'center', marginTop: '6px' }}>
        {isBullish && (
          <span style={{
            fontFamily: 'var(--font-display)',
            fontSize: '12px',
            fontWeight: 700,
            color: 'var(--green)',
            letterSpacing: '2px',
            textShadow: '0 0 10px rgba(0,230,118,0.5)',
          }}>&#9650; STRONG BUY PRESSURE</span>
        )}
        {isBearish && (
          <span style={{
            fontFamily: 'var(--font-display)',
            fontSize: '12px',
            fontWeight: 700,
            color: 'var(--red)',
            letterSpacing: '2px',
            textShadow: '0 0 10px rgba(255,23,68,0.5)',
          }}>&#9660; STRONG SELL PRESSURE</span>
        )}
        {!isBullish && !isBearish && (
          <span style={{
            fontFamily: 'var(--font-display)',
            fontSize: '12px',
            color: 'var(--text-dim)',
            letterSpacing: '2px',
          }}>&#9670; BALANCED — MONITORING</span>
        )}
      </div>
    </div>
  );
}

// ================================================================
// Live Trade Monitor
// ================================================================
function LiveTradeMonitor({ currentTradeId, status }) {
  if (!currentTradeId) {
    return (
      <div style={{
        background: 'var(--bg-raised)',
        border: '1px solid var(--border-dim)',
        borderRadius: '3px',
        padding: '20px',
        textAlign: 'center',
      }}>
        <div style={{ fontFamily: 'var(--font-mono)', fontSize: '12px', color: 'var(--text-dim)' }}>
          NO ACTIVE TRADE
        </div>
        <div style={{ fontFamily: 'var(--font-mono)', fontSize: '10px', color: 'var(--text-dim)', marginTop: '4px' }}>
          Waiting for next candle signal...
        </div>
      </div>
    );
  }

  return (
    <div style={{
      background: 'var(--bg-raised)',
      border: '1px solid var(--cyan)',
      borderRadius: '3px',
      padding: '16px',
      animation: 'pulse-green 2s infinite',
    }}>
      <div style={{
        fontFamily: 'var(--font-display)',
        fontSize: '11px',
        letterSpacing: '2px',
        color: 'var(--cyan)',
        marginBottom: '8px',
      }}>● TRADE ACTIVE</div>
      <div style={{
        fontFamily: 'var(--font-mono)',
        fontSize: '11px',
        color: 'var(--text-dim)',
      }}>Trade #{currentTradeId} monitoring...</div>
    </div>
  );
}

// ================================================================
// Stats Bar
// ================================================================
function COSStatsBar({ status }) {
  if (!status) return null;

  const pnl = status.pnl_today || 0;
  const winRate = status.win_rate || 0;
  const capital = status.capital || 500;
  const initialCapital = 500;
  const totalReturn = ((capital - initialCapital) / initialCapital * 100);

  const stats = [
    { label: 'CAPITAL', value: `$${capital.toFixed(2)}`, color: 'var(--text-primary)' },
    { label: 'TODAY P&L', value: `${pnl >= 0 ? '+' : ''}$${Math.abs(pnl).toFixed(2)}`, color: pnl >= 0 ? 'var(--green)' : 'var(--red)' },
    { label: 'WIN RATE', value: `${(winRate * 100).toFixed(1)}%`, color: winRate > 0.55 ? 'var(--green)' : winRate > 0.45 ? 'var(--yellow)' : 'var(--red)' },
    { label: 'TRADES TODAY', value: status.trades_today || 0, color: 'var(--cyan)' },
    { label: 'WINS', value: status.wins_today || 0, color: 'var(--green)' },
    { label: 'LOSSES', value: status.losses_today || 0, color: 'var(--red)' },
    { label: 'TOTAL RETURN', value: `${totalReturn >= 0 ? '+' : ''}${totalReturn.toFixed(2)}%`, color: totalReturn >= 0 ? 'var(--green)' : 'var(--red)' },
    { label: 'CANDLE #', value: status.candle_number || 0, color: 'var(--text-secondary)' },
  ];

  return (
    <div style={{
      display: 'grid',
      gridTemplateColumns: 'repeat(8, 1fr)',
      gap: '1px',
      background: 'var(--border-dim)',
      flexShrink: 0,
    }}>
      {stats.map((s, i) => (
        <div key={i} style={{
          background: 'var(--bg-surface)',
          padding: '12px 16px',
        }}>
          <div style={{ fontFamily: 'var(--font-display)', fontSize: '9px', color: 'var(--text-dim)', letterSpacing: '2px', marginBottom: '4px' }}>{s.label}</div>
          <div style={{ fontFamily: 'var(--font-mono)', fontSize: '18px', fontWeight: 600, color: s.color, lineHeight: 1 }}>{s.value}</div>
        </div>
      ))}
    </div>
  );
}

// ================================================================
// Compounding Chart
// ================================================================
function CompoundingChart({ history, currentCapital }) {
  const initial = 500;

  // Build chart data from trade history or just current state
  const chartData = history.length > 0
    ? history.map((h, i) => ({ trade: i + 1, capital: h.capital }))
    : [{ trade: 0, capital: initial }, { trade: 1, capital: currentCapital || initial }];

  const isUp = (currentCapital || initial) >= initial;

  // Projected growth (if current win rate continues)
  const dailyReturn = 0.0786; // 7.86% daily at 65% WR
  const projectedData = Array.from({ length: 30 }, (_, i) => ({
    day: i + 1,
    projected: Math.round(initial * Math.pow(1 + dailyReturn, i + 1) * 100) / 100,
  }));

  return (
    <div style={{
      background: 'var(--bg-surface)',
      border: '1px solid var(--border-dim)',
      borderRadius: '3px',
      padding: '16px',
      height: '100%',
    }}>
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        marginBottom: '12px',
      }}>
        <span style={{ fontFamily: 'var(--font-display)', fontSize: '11px', letterSpacing: '2px', color: 'var(--text-secondary)' }}>
          CAPITAL GROWTH
        </span>
        <div style={{ fontFamily: 'var(--font-mono)', fontSize: '10px', color: 'var(--text-dim)' }}>
          Start: $500 → Now: ${(currentCapital || initial).toFixed(2)}
        </div>
      </div>

      {chartData.length > 1 ? (
        <ResponsiveContainer width="100%" height={160}>
          <AreaChart data={chartData} margin={{ top: 5, right: 5, left: 0, bottom: 5 }}>
            <defs>
              <linearGradient id="cosGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={isUp ? '#00e676' : '#ff1744'} stopOpacity={0.3} />
                <stop offset="100%" stopColor={isUp ? '#00e676' : '#ff1744'} stopOpacity={0} />
              </linearGradient>
            </defs>
            <XAxis dataKey="trade" tick={{ fill: '#333355', fontSize: 9 }} axisLine={false} tickLine={false} label={{ value: 'Trade #', fill: '#333355', fontSize: 9, position: 'insideBottom' }} />
            <YAxis tick={{ fill: '#333355', fontSize: 9 }} axisLine={false} tickLine={false} width={50} />
            <Tooltip
              contentStyle={{ background: 'var(--bg-overlay)', border: '1px solid var(--border-mid)', borderRadius: '2px', fontSize: '11px' }}
              formatter={(val) => [`$${val.toFixed(2)}`, 'Capital']}
            />
            <ReferenceLine y={initial} stroke="var(--border-mid)" strokeDasharray="3 3" />
            <Area type="monotone" dataKey="capital" stroke={isUp ? 'var(--green)' : 'var(--red)'} strokeWidth={2} fill="url(#cosGrad)" dot={false} />
          </AreaChart>
        </ResponsiveContainer>
      ) : (
        <div style={{
          height: '160px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          fontFamily: 'var(--font-mono)',
          fontSize: '11px',
          color: 'var(--text-dim)',
        }}>
          Chart builds as trades execute...
        </div>
      )}

      {/* 30-day projection */}
      <div style={{ marginTop: '12px', paddingTop: '12px', borderTop: '1px solid var(--border-dim)' }}>
        <div style={{ fontFamily: 'var(--font-display)', fontSize: '10px', color: 'var(--text-dim)', letterSpacing: '2px', marginBottom: '8px' }}>
          30-DAY PROJECTION (AT 65% WIN RATE)
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: '6px' }}>
          {[1, 7, 14, 21, 30].map(day => {
            const proj = projectedData[day - 1];
            return (
              <div key={day} style={{
                background: 'var(--bg-raised)',
                borderRadius: '2px',
                padding: '6px 8px',
                textAlign: 'center',
              }}>
                <div style={{ fontFamily: 'var(--font-mono)', fontSize: '9px', color: 'var(--text-dim)', marginBottom: '2px' }}>DAY {day}</div>
                <div style={{ fontFamily: 'var(--font-mono)', fontSize: '12px', color: 'var(--green)', fontWeight: 600 }}>
                  ${proj?.projected?.toLocaleString() || '—'}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

// ================================================================
// Trade History
// ================================================================
function COSTradeHistory({ trades }) {
  if (!trades || trades.length === 0) {
    return (
      <div style={{
        background: 'var(--bg-surface)',
        border: '1px solid var(--border-dim)',
        borderRadius: '3px',
        padding: '20px',
        textAlign: 'center',
        fontFamily: 'var(--font-mono)',
        fontSize: '11px',
        color: 'var(--text-dim)',
      }}>
        No trades yet — first trade will appear here
      </div>
    );
  }

  return (
    <div style={{
      background: 'var(--bg-surface)',
      border: '1px solid var(--border-dim)',
      borderRadius: '3px',
      overflow: 'hidden',
      flex: 1,
    }}>
      <div style={{
        padding: '10px 16px',
        borderBottom: '1px solid var(--border-dim)',
        fontFamily: 'var(--font-display)',
        fontSize: '11px',
        letterSpacing: '2px',
        color: 'var(--text-secondary)',
      }}>SCALP HISTORY</div>

      <div style={{ overflowY: 'auto', maxHeight: '300px' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontFamily: 'var(--font-mono)', fontSize: '11px' }}>
          <thead style={{ position: 'sticky', top: 0, background: 'var(--bg-raised)' }}>
            <tr>
              {['TIME', 'DIR', 'ENTRY', 'EXIT', 'P&L', 'DURATION', 'REASON', 'CONF'].map(h => (
                <th key={h} style={{ padding: '6px 12px', textAlign: 'left', color: 'var(--text-dim)', fontSize: '9px', letterSpacing: '1px', fontWeight: 400, borderBottom: '1px solid var(--border-mid)' }}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {trades.map((trade, i) => {
              const won = (trade.pnl_usd || 0) > 0;
              const isOpen = trade.status === 'OPEN';
              return (
                <tr key={i} style={{
                  borderBottom: '1px solid var(--border-dim)',
                  background: isOpen ? 'rgba(0,229,255,0.03)' : won ? 'rgba(0,230,118,0.03)' : 'rgba(255,23,68,0.03)',
                }}>
                  <td style={{ padding: '5px 12px', color: 'var(--text-dim)', fontSize: '10px' }}>
                    {new Date(trade.timestamp_open).toLocaleTimeString('en-US', { hour12: false })}
                  </td>
                  <td style={{ padding: '5px 12px', color: trade.direction === 'LONG' ? 'var(--green)' : 'var(--red)', fontWeight: 700, fontSize: '11px' }}>
                    {trade.direction === 'LONG' ? '▲' : '▼'} {trade.direction}
                  </td>
                  <td style={{ padding: '5px 12px' }}>${(trade.entry_price || 0).toFixed(2)}</td>
                  <td style={{ padding: '5px 12px', color: 'var(--text-secondary)' }}>
                    {trade.exit_price ? `$${trade.exit_price.toFixed(2)}` : '—'}
                  </td>
                  <td style={{ padding: '5px 12px', fontWeight: 700, color: isOpen ? 'var(--cyan)' : won ? 'var(--green)' : 'var(--red)' }}>
                    {isOpen ? 'LIVE' : `${won ? '+' : ''}$${Math.abs(trade.pnl_usd || 0).toFixed(3)}`}
                  </td>
                  <td style={{ padding: '5px 12px', color: 'var(--text-dim)' }}>
                    {trade.duration_minutes ? `${trade.duration_minutes}m` : '—'}
                  </td>
                  <td style={{ padding: '5px 12px', color: 'var(--text-dim)', fontSize: '10px' }}>
                    {trade.close_reason || (isOpen ? 'ACTIVE' : '—')}
                  </td>
                  <td style={{ padding: '5px 12px', color: 'var(--yellow)' }}>{trade.confidence || 0}%</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ================================================================
// Main BTC SCALPER Tab
// ================================================================
export default function BTCScalperTab() {
  const { data: wsData } = useWebSocket('ws://localhost:8000/ws');
  const {
    cosStatus,
    cosTrades,
    lastCandle,
    candleCountdown,
    compoundingHistory,
  } = useCOSData(wsData);

  const isRunning = cosStatus?.running ?? false;
  const inEntryWindow = cosStatus?.in_entry_window ?? false;
  const buyRatio = lastCandle?.buy_ratio ?? 0.5;
  const currentCapital = cosStatus?.capital ?? 500;

  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>

      {/* Stats Bar */}
      <COSStatsBar status={cosStatus} />

      {/* Main Content */}
      <div style={{ flex: 1, overflow: 'hidden', padding: '16px', display: 'grid', gridTemplateColumns: '320px 1fr', gap: '16px' }}>

        {/* Left Panel: Candle Control Center */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', overflow: 'hidden' }}>

          {/* Status indicator */}
          <div style={{
            background: 'var(--bg-surface)',
            border: `1px solid ${isRunning ? 'rgba(0,230,118,0.3)' : 'var(--border-dim)'}`,
            borderRadius: '3px',
            padding: '12px 16px',
            display: 'flex',
            alignItems: 'center',
            gap: '10px',
          }}>
            <div style={{
              width: '8px', height: '8px', borderRadius: '50%',
              background: isRunning ? 'var(--green)' : 'var(--text-dim)',
              animation: isRunning ? 'pulse-green 1.5s infinite' : 'none',
            }} />
            <div>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: '14px', fontWeight: 700, letterSpacing: '2px', color: 'var(--text-primary)' }}>
                BTC SCALPER
              </div>
              <div style={{ fontFamily: 'var(--font-mono)', fontSize: '10px', color: 'var(--text-dim)' }}>
                {isRunning ? 'ACTIVE — Every 3-min candle' : 'STOPPED'}
              </div>
            </div>
            <div style={{ marginLeft: 'auto', fontFamily: 'var(--font-mono)', fontSize: '11px', color: 'var(--cyan)' }}>
              BTCUSDT
            </div>
          </div>

          {/* Candle Countdown */}
          <div style={{
            background: 'var(--bg-surface)',
            border: `1px solid ${inEntryWindow ? 'rgba(0,229,255,0.3)' : 'var(--border-dim)'}`,
            borderRadius: '3px',
            padding: '20px',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            gap: '16px',
          }}>
            <CandleCountdown seconds={candleCountdown} inEntryWindow={inEntryWindow} />

            {/* Phase explanation */}
            <div style={{ width: '100%' }}>
              {[
                { label: '0-55s', desc: 'Reading order flow', active: candleCountdown > 125 },
                { label: '55-75s', desc: 'Entry window — decision made', active: inEntryWindow },
                { label: '75s-2m', desc: 'Monitoring position', active: candleCountdown < 105 && !inEntryWindow && candleCountdown > 0 },
              ].map((phase, i) => (
                <div key={i} style={{
                  display: 'flex',
                  gap: '8px',
                  alignItems: 'center',
                  padding: '4px 0',
                  opacity: phase.active ? 1 : 0.3,
                }}>
                  <div style={{
                    width: '6px', height: '6px', borderRadius: '50%',
                    background: phase.active ? 'var(--cyan)' : 'var(--border-mid)',
                    flexShrink: 0,
                  }} />
                  <span style={{ fontFamily: 'var(--font-mono)', fontSize: '9px', color: 'var(--text-dim)', width: '36px' }}>{phase.label}</span>
                  <span style={{ fontFamily: 'var(--font-body)', fontSize: '10px', color: phase.active ? 'var(--text-primary)' : 'var(--text-dim)' }}>{phase.desc}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Order Flow Meter */}
          <div style={{
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-dim)',
            borderRadius: '3px',
            padding: '16px',
          }}>
            <div style={{ fontFamily: 'var(--font-display)', fontSize: '11px', letterSpacing: '2px', color: 'var(--text-secondary)', marginBottom: '12px' }}>
              LIVE ORDER FLOW
            </div>
            <OrderFlowMeter buyRatio={buyRatio} />

            {/* Last candle result */}
            {lastCandle && (
              <div style={{
                marginTop: '12px',
                paddingTop: '12px',
                borderTop: '1px solid var(--border-dim)',
                fontFamily: 'var(--font-mono)',
                fontSize: '10px',
              }}>
                <div style={{ color: 'var(--text-dim)', marginBottom: '4px' }}>LAST CANDLE:</div>
                {lastCandle.type === 'TRADE' ? (
                  <div style={{ color: lastCandle.direction === 'LONG' ? 'var(--green)' : 'var(--red)' }}>
                    #{lastCandle.candle_number} {lastCandle.direction} | Conf: {(lastCandle.confidence * 100).toFixed(0)}%
                  </div>
                ) : (
                  <div style={{ color: 'var(--text-dim)' }}>
                    #{lastCandle.candle_number} SKIPPED | Low confidence
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Active Trade Monitor */}
          <LiveTradeMonitor
            currentTradeId={cosStatus?.current_trade_id}
            status={cosStatus}
          />
        </div>

        {/* Right Panel: Charts and History */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', overflow: 'hidden', minHeight: 0 }}>

          {/* Compounding Chart */}
          <CompoundingChart
            history={compoundingHistory}
            currentCapital={currentCapital}
          />

          {/* Trade History */}
          <COSTradeHistory trades={cosTrades} />
        </div>
      </div>
    </div>
  );
}
