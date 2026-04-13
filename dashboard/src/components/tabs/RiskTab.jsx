import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';

function RiskBar({ label, value, max, warning, danger, unit = '%' }) {
  const pct = Math.min(100, (value / max) * 100);
  const isDanger = pct >= danger;
  const isWarning = pct >= warning;
  const color = isDanger ? 'var(--red)' : isWarning ? 'var(--yellow)' : 'var(--green)';

  return (
    <div style={{ marginBottom: '16px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '6px' }}>
        <span style={{ fontFamily: 'var(--font-display)', fontSize: '11px', color: 'var(--text-secondary)', letterSpacing: '1px' }}>{label}</span>
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: '14px', fontWeight: 600, color }}>
          {value.toFixed(1)}{unit}
        </span>
      </div>
      <div style={{ height: '4px', background: 'var(--border-dim)', borderRadius: '2px', overflow: 'hidden' }}>
        <div style={{
          height: '100%', width: `${pct}%`, background: color,
          borderRadius: '2px',
          boxShadow: isDanger ? `0 0 8px ${color}` : 'none',
          transition: 'width 0.5s ease',
        }} />
      </div>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: '3px' }}>
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: '9px', color: 'var(--text-dim)' }}>0{unit}</span>
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: '9px', color: 'var(--text-dim)' }}>{max}{unit} MAX</span>
      </div>
    </div>
  );
}

export default function RiskTab({ swarm, bots, performance, macroSignals }) {
  const avgDrawdown = (bots||[]).length > 0
    ? (bots||[]).reduce((sum, b) => {
        const dd = (b.capital_peak??b.capital_allocated??0) > 0
          ? Math.max(0, ((b.capital_peak??b.capital_allocated??0) - (b.capital_current??b.capital_allocated??0)) / (b.capital_peak??b.capital_allocated??0) * 100)
          : 0;
        return sum + dd;
      }, 0) / (bots||[]).length
    : 0;

  const dailyLoss = Math.abs(Math.min(0, swarm?.total_pnl_usd ?? 0));
  const dailyLossLimit = (swarm?.total_capital ?? 5000) * 0.03;
  const dailyLossPct = dailyLossLimit > 0 ? (dailyLoss / dailyLossLimit * 100) : 0;

  // Build daily chart
  const totals = {};
  (performance||[]).forEach(p => {
    if (!totals[p.date]) totals[p.date] = 0;
    totals[p.date] += p.pnl_usd ?? 0;
  });
  const dailyData = Object.entries(totals).sort().slice(-30).map(([date, pnl]) => ({
    date: date.slice(5),
    pnl: Math.round(pnl * 100) / 100,
  }));

  const botsByPerf = [...(bots||[])].sort((a,b) => {
    const aPnl = (a.capital_current??0) - (a.capital_allocated??0);
    const bPnl = (b.capital_current??0) - (b.capital_allocated??0);
    return bPnl - aPnl;
  });
  const top5 = botsByPerf.slice(0, 5);
  const bot5 = botsByPerf.slice(-5).reverse();

  return (
    <div style={{ height: '100%', overflowY: 'auto', padding: '16px' }}>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '16px', marginBottom: '16px' }}>

        {/* Risk Gauges */}
        <div style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-dim)', borderRadius: '3px', padding: '20px' }}>
          <div style={{ fontFamily: 'var(--font-display)', fontSize: '12px', letterSpacing: '2px', color: 'var(--text-secondary)', marginBottom: '20px' }}>RISK LIMITS</div>
          <RiskBar label="AVG DRAWDOWN" value={avgDrawdown} max={15} warning={50} danger={80} />
          <RiskBar label="DAILY LOSS USED" value={Math.min(dailyLossPct, 100)} max={100} warning={60} danger={85} unit="%" />

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px', marginTop: '20px', paddingTop: '16px', borderTop: '1px solid var(--border-dim)' }}>
            {[
              { label: 'BOTS AT RISK', value: (bots||[]).filter(b=>((b.capital_peak??b.capital_allocated??0)-(b.capital_current??b.capital_allocated??0))/(b.capital_peak??b.capital_allocated??1)*100>8).length, color: 'var(--yellow)' },
              { label: 'BOTS KILLED', value: swarm?.killed??0, color: (swarm?.killed??0)>0?'var(--red)':'var(--green)' },
              { label: 'BOTS PAUSED', value: swarm?.paused??0, color: 'var(--yellow)' },
              { label: 'BOTS RUNNING', value: swarm?.running??0, color: 'var(--green)' },
            ].map(s => (
              <div key={s.label}>
                <div style={{ fontFamily: 'var(--font-display)', fontSize: '9px', color: 'var(--text-dim)', letterSpacing: '1px', marginBottom: '4px' }}>{s.label}</div>
                <div style={{ fontFamily: 'var(--font-mono)', fontSize: '22px', fontWeight: 600, color: s.color }}>{s.value}</div>
              </div>
            ))}
          </div>
        </div>

        {/* Daily P&L Chart */}
        <div style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-dim)', borderRadius: '3px', padding: '20px', display: 'flex', flexDirection: 'column', gap: '12px' }}>
          <div style={{ fontFamily: 'var(--font-display)', fontSize: '12px', letterSpacing: '2px', color: 'var(--text-secondary)' }}>DAILY P&L (30 DAYS)</div>
          {dailyData.length === 0 ? (
            <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', fontFamily: 'var(--font-mono)', fontSize: '11px', color: 'var(--text-dim)' }}>
              Building chart...
            </div>
          ) : (
            <ResponsiveContainer width="100%" height={200}>
              <AreaChart data={dailyData} margin={{ top: 5, right: 5, left: 0, bottom: 5 }}>
                <defs>
                  <linearGradient id="barGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#2979ff" stopOpacity={0.3} />
                    <stop offset="100%" stopColor="#2979ff" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <XAxis dataKey="date" tick={{ fill: '#333355', fontSize: 9 }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fill: '#333355', fontSize: 9 }} axisLine={false} tickLine={false} width={40} />
                <Tooltip contentStyle={{ background: 'var(--bg-overlay)', border: '1px solid var(--border-mid)', borderRadius: '2px', fontSize: '11px' }} />
                <Area type="monotone" dataKey="pnl" stroke="var(--blue)" strokeWidth={2} fill="url(#barGrad)" dot={false} />
              </AreaChart>
            </ResponsiveContainer>
          )}
        </div>

        {/* Macro Signals */}
        <div style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-dim)', borderRadius: '3px', padding: '20px' }}>
          <div style={{ fontFamily: 'var(--font-display)', fontSize: '12px', letterSpacing: '2px', color: 'var(--text-secondary)', marginBottom: '16px' }}>CROSS-SWARM SIGNALS</div>
          {(!macroSignals||macroSignals.length===0) ? (
            <div style={{ fontFamily: 'var(--font-mono)', fontSize: '11px', color: 'var(--text-dim)' }}>
              No macro signals yet.<br />
              <span style={{ fontSize: '10px', marginTop: '6px', display: 'block' }}>Fires when {Math.round((swarm?.total_bots??40)*0.65)}+ bots agree on direction.</span>
            </div>
          ) : (macroSignals||[]).slice(0, 8).map((s, i) => {
            const isBull = s.direction === 'BULLISH';
            return (
              <div key={i} style={{
                marginBottom: '8px',
                padding: '10px 12px',
                background: isBull ? 'var(--green-dim)' : 'var(--red-dim)',
                border: `1px solid ${isBull ? 'rgba(0,230,118,0.2)' : 'rgba(255,23,68,0.2)'}`,
                borderRadius: '2px',
              }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
                  <span style={{ fontFamily: 'var(--font-display)', fontSize: '13px', fontWeight: 700, color: isBull ? 'var(--green)' : 'var(--red)', letterSpacing: '2px' }}>
                    {isBull ? '▲' : '▼'} {s.direction}
                  </span>
                  <span style={{ fontFamily: 'var(--font-mono)', fontSize: '9px', color: 'var(--text-dim)' }}>
                    {new Date(s.timestamp).toLocaleTimeString()}
                  </span>
                </div>
                <div style={{ fontFamily: 'var(--font-mono)', fontSize: '10px', color: 'var(--text-secondary)' }}>
                  {s.bots_agreeing}/{s.bots_total} bots · {((s.agreement_pct??0)*100).toFixed(0)}% agreement
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Top/Bottom Performers */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px' }}>
        {[{ title: 'TOP 5 PERFORMERS', bots: top5, positive: true }, { title: 'BOTTOM 5 PERFORMERS', bots: bot5, positive: false }].map(({ title, bots: perfBots, positive }) => (
          <div key={title} style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-dim)', borderRadius: '3px', padding: '16px' }}>
            <div style={{ fontFamily: 'var(--font-display)', fontSize: '11px', letterSpacing: '2px', color: 'var(--text-secondary)', marginBottom: '12px' }}>{title}</div>
            {perfBots.map((b, i) => {
              const pnl = (b.capital_current??0) - (b.capital_allocated??0);
              const pnlPct = b.capital_allocated > 0 ? pnl / b.capital_allocated * 100 : 0;
              const isUp = pnl >= 0;
              return (
                <div key={b.pair} style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  padding: '8px 0',
                  borderBottom: i < perfBots.length - 1 ? '1px solid var(--border-dim)' : 'none',
                }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                    <span style={{ fontFamily: 'var(--font-mono)', fontSize: '10px', color: 'var(--text-dim)', width: '16px' }}>{i+1}</span>
                    <span style={{ fontFamily: 'var(--font-display)', fontSize: '14px', fontWeight: 600, color: 'var(--cyan)', letterSpacing: '1px' }}>
                      {b.pair?.replace('USDT', '')}
                    </span>
                    <span style={{ fontFamily: 'var(--font-mono)', fontSize: '10px', color: 'var(--text-dim)' }}>
                      WR {((b.win_rate??0)*100).toFixed(0)}%
                    </span>
                  </div>
                  <div style={{ textAlign: 'right' }}>
                    <div style={{ fontFamily: 'var(--font-mono)', fontSize: '13px', fontWeight: 600, color: isUp ? 'var(--green)' : 'var(--red)' }}>
                      {isUp?'+':''}${Math.abs(pnl).toFixed(2)}
                    </div>
                    <div style={{ fontFamily: 'var(--font-mono)', fontSize: '10px', color: 'var(--text-dim)' }}>
                      {isUp?'+':''}{ pnlPct.toFixed(1)}%
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
}
