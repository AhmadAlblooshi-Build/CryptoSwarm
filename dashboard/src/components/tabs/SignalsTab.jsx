function scoreStyle(score) {
  if (score >= 60) return { bg: 'rgba(0,230,118,0.15)', color: '#00e676', weight: 700 };
  if (score >= 25) return { bg: 'rgba(0,230,118,0.06)', color: '#66bb6a', weight: 600 };
  if (score <= -60) return { bg: 'rgba(255,23,68,0.15)', color: '#ff1744', weight: 700 };
  if (score <= -25) return { bg: 'rgba(255,23,68,0.06)', color: '#ef5350', weight: 600 };
  return { bg: 'transparent', color: '#333355', weight: 400 };
}

export default function SignalsTab({ heatmap, bots }) {
  const data = (heatmap && heatmap.length > 0) ? heatmap : (bots || []);

  const agents = [
    { key: 'technical_score', liveKey: 'technical', label: 'TECHNICAL', desc: 'RSI · MACD · EMA · BB · Volume' },
    { key: 'orderbook_score', liveKey: 'orderbook', label: 'ORDER BOOK', desc: 'Bid/Ask · Walls · Depth' },
    { key: 'onchain_score', liveKey: 'onchain', label: 'ON-CHAIN', desc: 'Fear & Greed · Funding · Dominance' },
    { key: 'sentiment_score', liveKey: 'sentiment', label: 'SENTIMENT', desc: 'F&G Trend · Market Cap Δ' },
    { key: 'macro_score', liveKey: 'macro', label: 'MACRO', desc: 'OI · Funding Rate · BTC Corr' },
  ];

  const getScore = (row, agent) => {
    const agentScores = (() => {
      try { return typeof row.agent_scores === 'string' ? JSON.parse(row.agent_scores) : (row.agent_scores ?? {}); }
      catch { return {}; }
    })();
    return row[agent.key] ?? agentScores[agent.liveKey] ?? 0;
  };

  const getMasterScore = (row) => row.master_score ?? 0;
  const getSignal = (row) => row.current_signal || row.signal || 'HOLD';

  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column', overflow: 'hidden', padding: '16px', gap: '16px' }}>
      {/* Agent Legend */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: '8px', flexShrink: 0 }}>
        {agents.map(a => (
          <div key={a.key} style={{
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-dim)',
            borderRadius: '3px',
            padding: '10px 14px',
          }}>
            <div style={{ fontFamily: 'var(--font-display)', fontSize: '11px', fontWeight: 700, color: 'var(--cyan)', letterSpacing: '1px', marginBottom: '4px' }}>{a.label}</div>
            <div style={{ fontFamily: 'var(--font-body)', fontSize: '10px', color: 'var(--text-dim)' }}>{a.desc}</div>
          </div>
        ))}
      </div>

      {/* Heatmap Table */}
      <div style={{ flex: 1, overflow: 'auto', background: 'var(--bg-surface)', border: '1px solid var(--border-dim)', borderRadius: '3px' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontFamily: 'var(--font-mono)', fontSize: '12px' }}>
          <thead style={{ position: 'sticky', top: 0, zIndex: 10, background: 'var(--bg-raised)' }}>
            <tr>
              <th style={{ padding: '10px 16px', textAlign: 'left', color: 'var(--text-secondary)', fontSize: '10px', letterSpacing: '2px', fontWeight: 500, borderBottom: '1px solid var(--border-mid)', width: '90px' }}>PAIR</th>
              {agents.map(a => (
                <th key={a.key} style={{ padding: '10px 16px', textAlign: 'center', color: 'var(--text-secondary)', fontSize: '10px', letterSpacing: '2px', fontWeight: 500, borderBottom: '1px solid var(--border-mid)' }}>
                  {a.label.split(' ')[0]}
                </th>
              ))}
              <th style={{ padding: '10px 16px', textAlign: 'center', color: 'var(--text-secondary)', fontSize: '10px', letterSpacing: '2px', fontWeight: 500, borderBottom: '1px solid var(--border-mid)' }}>MASTER</th>
              <th style={{ padding: '10px 16px', textAlign: 'center', color: 'var(--text-secondary)', fontSize: '10px', letterSpacing: '2px', fontWeight: 500, borderBottom: '1px solid var(--border-mid)' }}>SIGNAL</th>
            </tr>
          </thead>
          <tbody>
            {data.map((row, i) => {
              const pair = row.pair || row.bot_pair;
              const signal = getSignal(row);
              const master = getMasterScore(row);
              const sigColor = signal === 'LONG' ? 'var(--green)' : signal === 'SHORT' ? 'var(--red)' : 'var(--text-dim)';

              return (
                <tr key={i} style={{
                  borderBottom: '1px solid var(--border-dim)',
                  background: signal === 'LONG' ? 'rgba(0,230,118,0.02)' : signal === 'SHORT' ? 'rgba(255,23,68,0.02)' : 'transparent',
                }}>
                  <td style={{ padding: '8px 16px', color: 'var(--cyan)', fontWeight: 600, fontSize: '13px' }}>
                    {pair?.replace('USDT', '')}
                  </td>
                  {agents.map(a => {
                    const score = getScore(row, a);
                    const { bg, color, weight } = scoreStyle(score);
                    return (
                      <td key={a.key} style={{ padding: '8px 16px', textAlign: 'center', background: bg }}>
                        <span style={{ color, fontWeight: weight }}>
                          {score > 0 ? '+' : ''}{score}
                        </span>
                      </td>
                    );
                  })}
                  <td style={{ padding: '8px 16px', textAlign: 'center' }}>
                    <span style={{ color: scoreStyle(master).color, fontWeight: 600 }}>
                      {master > 0 ? '+' : ''}{master}
                    </span>
                  </td>
                  <td style={{ padding: '8px 16px', textAlign: 'center' }}>
                    <span style={{
                      color: sigColor,
                      fontWeight: 700,
                      letterSpacing: '1px',
                      textShadow: signal !== 'HOLD' ? `0 0 8px ${sigColor}66` : 'none',
                    }}>{signal}</span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
