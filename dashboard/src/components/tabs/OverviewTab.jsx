import { useEffect, useRef } from 'react';
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer, ReferenceLine } from 'recharts';

function StatCard({ label, value, sub, color, large }) {
  return (
    <div style={{
      background: 'var(--bg-surface)',
      border: '1px solid var(--border-dim)',
      borderRadius: '3px',
      padding: large ? '20px 24px' : '16px 20px',
      display: 'flex',
      flexDirection: 'column',
      gap: '6px',
    }}>
      <div style={{
        fontFamily: 'var(--font-display)',
        fontSize: '10px',
        letterSpacing: '2px',
        color: 'var(--text-secondary)',
      }}>{label}</div>
      <div style={{
        fontFamily: 'var(--font-mono)',
        fontSize: large ? '32px' : '22px',
        fontWeight: 600,
        color: color || 'var(--text-primary)',
        textShadow: color ? `0 0 20px ${color}44` : 'none',
        lineHeight: 1,
      }}>{value}</div>
      {sub && <div style={{
        fontFamily: 'var(--font-body)',
        fontSize: '11px',
        color: 'var(--text-dim)',
      }}>{sub}</div>}
    </div>
  );
}

function ActivityFeed({ activityFeed }) {
  const feedRef = useRef(null);

  const scoreColor = (s) => {
    if (s >= 50) return 'var(--green)';
    if (s >= 20) return '#66bb6a';
    if (s <= -50) return 'var(--red)';
    if (s <= -20) return '#ef5350';
    return 'var(--text-dim)';
  };

  const decisionColor = (d) => {
    if (d === 'LONG') return 'var(--green)';
    if (d === 'SHORT') return 'var(--red)';
    return 'var(--text-dim)';
  };

  return (
    <div style={{
      background: 'var(--bg-surface)',
      border: '1px solid var(--border-dim)',
      borderRadius: '3px',
      display: 'flex',
      flexDirection: 'column',
      height: '100%',
      overflow: 'hidden',
    }}>
      {/* Header */}
      <div style={{
        padding: '12px 16px',
        borderBottom: '1px solid var(--border-dim)',
        display: 'flex',
        alignItems: 'center',
        gap: '8px',
        flexShrink: 0,
      }}>
        <div style={{
          width: '5px', height: '5px', borderRadius: '50%',
          background: 'var(--cyan)',
          animation: 'pulse-green 1.5s infinite',
        }} />
        <span style={{
          fontFamily: 'var(--font-display)',
          fontSize: '11px',
          letterSpacing: '2px',
          color: 'var(--cyan)',
        }}>SWARM BRAIN — LIVE</span>
        <span style={{
          marginLeft: 'auto',
          fontFamily: 'var(--font-mono)',
          fontSize: '10px',
          color: 'var(--text-dim)',
        }}>{activityFeed.length} EVENTS</span>
      </div>

      {/* Column headers */}
      <div style={{
        padding: '6px 16px',
        borderBottom: '1px solid var(--border-dim)',
        display: 'grid',
        gridTemplateColumns: '65px 52px 52px 52px 52px 52px 52px 44px 56px',
        gap: '6px',
        fontFamily: 'var(--font-mono)',
        fontSize: '9px',
        color: 'var(--text-dim)',
        letterSpacing: '1px',
        flexShrink: 0,
      }}>
        <span>TIME</span>
        <span>PAIR</span>
        <span>TECH</span>
        <span>ORDER</span>
        <span>CHAIN</span>
        <span>SENT</span>
        <span>MACRO</span>
        <span>CONF</span>
        <span>ACTION</span>
      </div>

      {/* Feed */}
      <div ref={feedRef} style={{ flex: 1, overflowY: 'auto' }}>
        {activityFeed.length === 0 ? (
          <div style={{
            padding: '24px 16px',
            textAlign: 'center',
            fontFamily: 'var(--font-mono)',
            fontSize: '11px',
            color: 'var(--text-dim)',
          }}>Waiting for first cycle...</div>
        ) : activityFeed.map((entry, i) => {
          const time = new Date(entry.timestamp).toLocaleTimeString('en-US', { hour12: false });
          const tech = entry.technical ?? entry.technical_score ?? 0;
          const ob = entry.orderbook ?? entry.orderbook_score ?? 0;
          const oc = entry.onchain ?? entry.onchain_score ?? 0;
          const sent = entry.sentiment ?? entry.sentiment_score ?? 0;
          const macro = entry.macro ?? entry.macro_score ?? 0;
          const conf = entry.confidence ?? 0;
          const decision = entry.decision ?? 'HOLD';
          const isNew = i === 0;
          const isActive = decision !== 'HOLD';

          return (
            <div key={i} style={{
              padding: '5px 16px',
              display: 'grid',
              gridTemplateColumns: '65px 52px 52px 52px 52px 52px 52px 44px 56px',
              gap: '6px',
              alignItems: 'center',
              borderBottom: '1px solid var(--border-dim)',
              background: isActive ? (decision === 'LONG' ? 'rgba(0,230,118,0.03)' : 'rgba(255,23,68,0.03)') : 'transparent',
              animation: isNew ? 'slide-in-left 0.3s ease' : 'none',
            }}>
              <span style={{ fontFamily: 'var(--font-mono)', fontSize: '10px', color: 'var(--text-dim)' }}>{time}</span>
              <span style={{ fontFamily: 'var(--font-mono)', fontSize: '11px', color: 'var(--cyan)', fontWeight: 600 }}>
                {entry.pair?.replace('USDT', '')}
              </span>
              {[tech, ob, oc, sent, macro].map((score, j) => (
                <span key={j} style={{
                  fontFamily: 'var(--font-mono)',
                  fontSize: '11px',
                  color: scoreColor(score),
                  fontWeight: score !== 0 ? 600 : 400,
                }}>
                  {score > 0 ? '+' : ''}{score}
                </span>
              ))}
              <span style={{
                fontFamily: 'var(--font-mono)',
                fontSize: '11px',
                color: conf >= 42 ? 'var(--yellow)' : 'var(--text-dim)',
              }}>{conf}%</span>
              <span style={{
                fontFamily: 'var(--font-mono)',
                fontSize: '10px',
                fontWeight: 700,
                letterSpacing: '1px',
                color: decisionColor(decision),
                textShadow: isActive ? `0 0 8px ${decisionColor(decision)}66` : 'none',
              }}>{decision}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export default function OverviewTab({ swarm, openTrades, performance, activityFeed }) {
  const pnl = swarm?.total_pnl_usd ?? 0;
  const winRate = swarm?.avg_win_rate ?? 0;
  const totalTrades = swarm?.total_trades ?? 0;

  // Build equity curve
  const totals = {};
  (performance || []).forEach(p => {
    if (!totals[p.date]) totals[p.date] = 0;
    totals[p.date] += p.pnl_usd ?? 0;
  });
  let running = 0;
  const chartData = Object.entries(totals).sort().map(([date, d]) => {
    running += d;
    return { date: date.slice(5), equity: Math.round(running * 100) / 100 };
  });
  const isChartUp = chartData.length === 0 || (chartData[chartData.length - 1]?.equity ?? 0) >= 0;

  const CustomTooltip = ({ active, payload, label }) => {
    if (!active || !payload?.length) return null;
    const val = payload[0]?.value ?? 0;
    return (
      <div style={{
        background: 'var(--bg-overlay)',
        border: '1px solid var(--border-mid)',
        padding: '8px 12px',
        borderRadius: '2px',
      }}>
        <div style={{ fontFamily: 'var(--font-mono)', fontSize: '9px', color: 'var(--text-dim)', marginBottom: '3px' }}>{label}</div>
        <div style={{ fontFamily: 'var(--font-mono)', fontSize: '14px', fontWeight: 600, color: val >= 0 ? 'var(--green)' : 'var(--red)' }}>
          {val >= 0 ? '+' : ''}${val.toFixed(2)}
        </div>
      </div>
    );
  };

  return (
    <div style={{
      height: '100%',
      display: 'grid',
      gridTemplateRows: 'auto 1fr',
      overflow: 'hidden',
      padding: '16px',
      gap: '16px',
    }}>
      {/* Top Stats Row */}
      <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr 1fr 1fr 1fr 1fr', gap: '12px' }}>
        {/* Big P&L Card */}
        <div style={{
          background: 'var(--bg-surface)',
          border: `1px solid ${pnl >= 0 ? 'rgba(0,230,118,0.2)' : 'rgba(255,23,68,0.2)'}`,
          borderLeft: `3px solid ${pnl >= 0 ? 'var(--green)' : 'var(--red)'}`,
          borderRadius: '3px',
          padding: '20px 24px',
          display: 'flex',
          flexDirection: 'column',
          gap: '6px',
        }}>
          <div style={{ fontFamily: 'var(--font-display)', fontSize: '10px', letterSpacing: '2px', color: 'var(--text-secondary)' }}>TOTAL P&L</div>
          <div style={{
            fontFamily: 'var(--font-mono)',
            fontSize: '40px',
            fontWeight: 600,
            color: pnl >= 0 ? 'var(--green)' : 'var(--red)',
            textShadow: pnl >= 0 ? '0 0 30px rgba(0,230,118,0.4)' : '0 0 30px rgba(255,23,68,0.4)',
            lineHeight: 1,
          }}>
            {pnl >= 0 ? '+' : ''}${Math.abs(pnl).toFixed(2)}
          </div>
          <div style={{ fontFamily: 'var(--font-body)', fontSize: '11px', color: 'var(--text-dim)' }}>all time cumulative</div>
        </div>

        <StatCard
          label="WIN RATE"
          value={`${(winRate * 100).toFixed(1)}%`}
          sub="swarm average"
          color={winRate > 0.5 ? 'var(--green)' : winRate > 0.45 ? 'var(--yellow)' : 'var(--red)'}
        />
        <StatCard
          label="TOTAL TRADES"
          value={totalTrades}
          sub="executed"
          color="var(--cyan)"
        />
        <StatCard
          label="OPEN POSITIONS"
          value={openTrades?.length ?? swarm?.open_positions ?? 0}
          sub="active trades"
          color={(openTrades?.length ?? 0) > 0 ? 'var(--yellow)' : 'var(--text-primary)'}
        />
        <StatCard
          label="BOTS ACTIVE"
          value={swarm?.running ?? 0}
          sub={`of ${swarm?.total_bots ?? 0} total`}
          color="var(--green)"
        />
        <StatCard
          label="BOTS KILLED"
          value={swarm?.killed ?? 0}
          sub="underperformers"
          color={(swarm?.killed ?? 0) > 0 ? 'var(--red)' : 'var(--text-primary)'}
        />
      </div>

      {/* Bottom: Chart + Activity Feed */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1.4fr', gap: '16px', overflow: 'hidden', minHeight: 0 }}>
        {/* Equity Curve */}
        <div style={{
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-dim)',
          borderRadius: '3px',
          padding: '16px',
          display: 'flex',
          flexDirection: 'column',
          gap: '12px',
        }}>
          <div style={{ fontFamily: 'var(--font-display)', fontSize: '11px', letterSpacing: '2px', color: 'var(--text-secondary)' }}>
            EQUITY CURVE
          </div>
          {chartData.length === 0 ? (
            <div style={{
              flex: 1,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontFamily: 'var(--font-mono)',
              fontSize: '11px',
              color: 'var(--text-dim)',
            }}>Equity curve builds as trades execute</div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData} margin={{ top: 5, right: 5, left: 0, bottom: 5 }}>
                <defs>
                  <linearGradient id="grad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor={isChartUp ? '#00e676' : '#ff1744'} stopOpacity={0.25} />
                    <stop offset="100%" stopColor={isChartUp ? '#00e676' : '#ff1744'} stopOpacity={0} />
                  </linearGradient>
                </defs>
                <XAxis dataKey="date" tick={{ fill: '#333355', fontSize: 9 }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fill: '#333355', fontSize: 9 }} axisLine={false} tickLine={false} width={45} />
                <Tooltip content={<CustomTooltip />} />
                <ReferenceLine y={0} stroke="var(--border-mid)" strokeDasharray="3 3" />
                <Area type="monotone" dataKey="equity" stroke={isChartUp ? 'var(--green)' : 'var(--red)'} strokeWidth={2} fill="url(#grad)" dot={false} />
              </AreaChart>
            </ResponsiveContainer>
          )}
        </div>

        {/* Activity Feed */}
        <ActivityFeed activityFeed={activityFeed} />
      </div>
    </div>
  );
}
