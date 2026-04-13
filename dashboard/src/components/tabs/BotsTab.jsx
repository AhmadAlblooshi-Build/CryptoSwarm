import { useState, useMemo } from 'react';

function AgentMiniBar({ score }) {
  const pct = Math.min(100, Math.abs(score));
  const color = score > 20 ? 'var(--green)' : score < -20 ? 'var(--red)' : 'var(--border-mid)';
  return (
    <div style={{ height: '3px', background: 'var(--border-dim)', borderRadius: '2px', overflow: 'hidden' }}>
      <div style={{ height: '100%', width: `${pct}%`, background: color, borderRadius: '2px' }} />
    </div>
  );
}

function BotCard({ bot, forceTestTrade }) {
  const agentScores = (() => {
    try {
      return typeof bot.agent_scores === 'string' ? JSON.parse(bot.agent_scores) : (bot.agent_scores ?? {});
    } catch { return {}; }
  })();

  const pnl = (bot.capital_current ?? bot.capital_allocated ?? 0) - (bot.capital_allocated ?? 0);
  const pnlPct = bot.capital_allocated > 0 ? (pnl / bot.capital_allocated * 100) : 0;
  const isUp = pnl >= 0;
  const signal = bot.current_signal ?? 'HOLD';
  const confidence = bot.current_confidence ?? 0;
  const isActive = signal !== 'HOLD';
  const winRate = (bot.win_rate ?? 0) * 100;

  const signalColor = signal === 'LONG' ? 'var(--green)' : signal === 'SHORT' ? 'var(--red)' : 'var(--text-dim)';
  const borderTopColor = signal === 'LONG' ? 'var(--green)' : signal === 'SHORT' ? 'var(--red)' : 'var(--border-dim)';

  const agents = [
    { key: 'technical', label: 'T' },
    { key: 'orderbook', label: 'O' },
    { key: 'onchain', label: 'C' },
    { key: 'sentiment', label: 'S' },
    { key: 'macro', label: 'M' },
  ];

  return (
    <div style={{
      background: 'var(--bg-surface)',
      border: '1px solid var(--border-dim)',
      borderTop: `2px solid ${borderTopColor}`,
      borderRadius: '3px',
      padding: '12px',
      display: 'flex',
      flexDirection: 'column',
      gap: '8px',
      transition: 'border-color 0.3s, box-shadow 0.3s',
      boxShadow: isActive ? `0 0 12px ${signalColor}11` : 'none',
    }}>
      {/* Row 1: Pair + Signal */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div>
          <div style={{
            fontFamily: 'var(--font-display)',
            fontSize: '16px',
            fontWeight: 700,
            color: 'var(--text-primary)',
            letterSpacing: '1px',
            lineHeight: 1,
          }}>{bot.pair?.replace('USDT', '')}</div>
          <div style={{
            fontFamily: 'var(--font-mono)',
            fontSize: '9px',
            color: bot.status === 'RUNNING' ? 'var(--green)' : 'var(--yellow)',
            marginTop: '2px',
          }}>● {bot.status}</div>
        </div>
        <div style={{ textAlign: 'right' }}>
          <div style={{
            fontFamily: 'var(--font-display)',
            fontSize: '14px',
            fontWeight: 700,
            letterSpacing: '2px',
            color: signalColor,
            textShadow: isActive ? `0 0 10px ${signalColor}66` : 'none',
          }}>{signal}</div>
          <div style={{
            fontFamily: 'var(--font-mono)',
            fontSize: '10px',
            color: confidence >= 42 ? 'var(--yellow)' : 'var(--text-dim)',
          }}>{confidence}%</div>
        </div>
      </div>

      {/* Row 2: P&L */}
      <div style={{
        fontFamily: 'var(--font-mono)',
        fontSize: '18px',
        fontWeight: 600,
        color: isUp ? 'var(--green)' : 'var(--red)',
        textShadow: isUp ? '0 0 10px rgba(0,230,118,0.3)' : '0 0 10px rgba(255,23,68,0.3)',
        lineHeight: 1,
      }}>
        {isUp ? '+' : ''}${Math.abs(pnl).toFixed(2)}
        <span style={{ fontSize: '11px', color: 'var(--text-dim)', marginLeft: '4px', fontWeight: 400 }}>
          ({isUp ? '+' : ''}{pnlPct.toFixed(1)}%)
        </span>
      </div>

      {/* Row 3: Capital */}
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        fontFamily: 'var(--font-mono)',
        fontSize: '10px',
        color: 'var(--text-dim)',
      }}>
        <span>CAPITAL</span>
        <span style={{ color: 'var(--text-secondary)' }}>${(bot.capital_current ?? bot.capital_allocated ?? 0).toFixed(0)}</span>
      </div>

      {/* Row 4: Agent Bars */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
        {agents.map(a => (
          <div key={a.key} style={{ display: 'grid', gridTemplateColumns: '12px 1fr 28px', gap: '6px', alignItems: 'center' }}>
            <span style={{ fontFamily: 'var(--font-mono)', fontSize: '9px', color: 'var(--text-dim)' }}>{a.label}</span>
            <AgentMiniBar score={agentScores[a.key] ?? 0} />
            <span style={{
              fontFamily: 'var(--font-mono)',
              fontSize: '9px',
              textAlign: 'right',
              color: (agentScores[a.key] ?? 0) > 20 ? 'var(--green)' :
                     (agentScores[a.key] ?? 0) < -20 ? 'var(--red)' : 'var(--text-dim)',
            }}>
              {(agentScores[a.key] ?? 0) > 0 ? '+' : ''}{agentScores[a.key] ?? 0}
            </span>
          </div>
        ))}
      </div>

      {/* Row 5: Stats */}
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        paddingTop: '6px',
        borderTop: '1px solid var(--border-dim)',
        fontFamily: 'var(--font-mono)',
        fontSize: '9px',
        color: 'var(--text-dim)',
      }}>
        <span>WR <span style={{ color: winRate > 50 ? 'var(--green)' : 'var(--text-secondary)' }}>{winRate.toFixed(0)}%</span></span>
        <span>T <span style={{ color: 'var(--text-secondary)' }}>{bot.total_trades ?? 0}</span></span>
        <span>SH <span style={{ color: 'var(--text-secondary)' }}>{(bot.sharpe_ratio ?? 0).toFixed(2)}</span></span>
      </div>

      {/* Row 6: Test Buttons */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '4px' }}>
        <button onClick={() => forceTestTrade(bot.pair, 'LONG')} style={{
          padding: '5px 0',
          background: 'var(--green-dim)',
          border: '1px solid rgba(0,230,118,0.2)',
          color: 'var(--green)',
          fontFamily: 'var(--font-display)',
          fontSize: '10px',
          fontWeight: 700,
          letterSpacing: '1px',
          borderRadius: '2px',
          cursor: 'pointer',
        }}>▲ LONG</button>
        <button onClick={() => forceTestTrade(bot.pair, 'SHORT')} style={{
          padding: '5px 0',
          background: 'var(--red-dim)',
          border: '1px solid rgba(255,23,68,0.2)',
          color: 'var(--red)',
          fontFamily: 'var(--font-display)',
          fontSize: '10px',
          fontWeight: 700,
          letterSpacing: '1px',
          borderRadius: '2px',
          cursor: 'pointer',
        }}>▼ SHORT</button>
      </div>
    </div>
  );
}

export default function BotsTab({ bots, forceTestTrade }) {
  const [search, setSearch] = useState('');
  const [signal, setSignal] = useState('ALL');
  const [sort, setSort] = useState('DEFAULT');

  const filtered = useMemo(() => {
    let r = [...(bots || [])];
    if (search) r = r.filter(b => b.pair?.toLowerCase().includes(search.toLowerCase()) || b.pair?.replace('USDT','').toLowerCase().includes(search.toLowerCase()));
    if (signal !== 'ALL') r = r.filter(b => b.current_signal === signal);
    if (sort === 'PNL') r.sort((a, b) => ((b.capital_current??0)-(b.capital_allocated??0)) - ((a.capital_current??0)-(a.capital_allocated??0)));
    if (sort === 'CONF') r.sort((a, b) => (b.current_confidence??0) - (a.current_confidence??0));
    if (sort === 'WINRATE') r.sort((a, b) => (b.win_rate??0) - (a.win_rate??0));
    if (sort === 'TRADES') r.sort((a, b) => (b.total_trades??0) - (a.total_trades??0));
    return r;
  }, [bots, search, signal, sort]);

  const running = (bots||[]).filter(b=>b.status==='RUNNING').length;
  const longs = (bots||[]).filter(b=>b.current_signal==='LONG').length;
  const shorts = (bots||[]).filter(b=>b.current_signal==='SHORT').length;

  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
      {/* Controls Bar */}
      <div style={{
        padding: '10px 16px',
        background: 'var(--bg-deep)',
        borderBottom: '1px solid var(--border-dim)',
        display: 'flex',
        gap: '12px',
        alignItems: 'center',
        flexShrink: 0,
        flexWrap: 'wrap',
      }}>
        {/* Stats */}
        <div style={{ display: 'flex', gap: '16px' }}>
          <span style={{ fontFamily: 'var(--font-mono)', fontSize: '11px', color: 'var(--green)' }}>● {running} ACTIVE</span>
          {longs > 0 && <span style={{ fontFamily: 'var(--font-mono)', fontSize: '11px', color: 'var(--green)' }}>▲ {longs} LONG</span>}
          {shorts > 0 && <span style={{ fontFamily: 'var(--font-mono)', fontSize: '11px', color: 'var(--red)' }}>▼ {shorts} SHORT</span>}
          <span style={{ fontFamily: 'var(--font-mono)', fontSize: '11px', color: 'var(--text-dim)' }}>{filtered.length}/{(bots||[]).length} shown</span>
        </div>

        <div style={{ flex: 1 }} />

        {/* Search */}
        <div style={{ position: 'relative' }}>
          <input
            value={search}
            onChange={e => setSearch(e.target.value)}
            placeholder="Search pair..."
            style={{
              width: '160px',
              padding: '6px 10px 6px 28px',
              background: 'var(--bg-raised)',
              border: '1px solid var(--border-mid)',
              borderRadius: '2px',
              color: 'var(--text-primary)',
              fontFamily: 'var(--font-mono)',
              fontSize: '11px',
            }}
          />
          <span style={{ position: 'absolute', left: '9px', top: '50%', transform: 'translateY(-50%)', color: 'var(--text-dim)', fontSize: '13px' }}>⌕</span>
          {search && (
            <button onClick={() => setSearch('')} style={{
              position: 'absolute', right: '6px', top: '50%', transform: 'translateY(-50%)',
              background: 'none', border: 'none', color: 'var(--text-dim)', cursor: 'pointer', fontSize: '11px', padding: 0
            }}>✕</button>
          )}
        </div>

        {/* Signal Filter */}
        <div style={{ display: 'flex', gap: '3px' }}>
          {['ALL','LONG','SHORT','HOLD'].map(s => (
            <button key={s} onClick={() => setSignal(s)} style={{
              padding: '5px 10px',
              background: signal===s ? (s==='LONG'?'var(--green-mid)':s==='SHORT'?'var(--red-mid)':'var(--bg-overlay)') : 'var(--bg-raised)',
              border: `1px solid ${signal===s ? (s==='LONG'?'rgba(0,230,118,0.4)':s==='SHORT'?'rgba(255,23,68,0.4)':'var(--border-mid)') : 'var(--border-dim)'}`,
              color: signal===s ? (s==='LONG'?'var(--green)':s==='SHORT'?'var(--red)':'var(--text-primary)') : 'var(--text-dim)',
              fontFamily: 'var(--font-mono)', fontSize: '10px', letterSpacing: '1px',
              borderRadius: '2px', cursor: 'pointer',
            }}>{s}</button>
          ))}
        </div>

        {/* Sort */}
        <div style={{ display: 'flex', gap: '3px', alignItems: 'center' }}>
          <span style={{ fontFamily: 'var(--font-display)', fontSize: '9px', color: 'var(--text-dim)', letterSpacing: '1px' }}>SORT</span>
          {[{k:'DEFAULT',l:'DEF'},{k:'PNL',l:'P&L'},{k:'CONF',l:'CONF'},{k:'WINRATE',l:'WIN%'},{k:'TRADES',l:'#'}].map(s => (
            <button key={s.k} onClick={() => setSort(s.k)} style={{
              padding: '5px 8px',
              background: sort===s.k ? 'var(--bg-overlay)' : 'var(--bg-raised)',
              border: `1px solid ${sort===s.k ? 'var(--border-bright)' : 'var(--border-dim)'}`,
              color: sort===s.k ? 'var(--cyan)' : 'var(--text-dim)',
              fontFamily: 'var(--font-mono)', fontSize: '10px',
              borderRadius: '2px', cursor: 'pointer',
            }}>{s.l}</button>
          ))}
        </div>
      </div>

      {/* Bot Grid */}
      <div style={{ flex: 1, overflowY: 'auto', padding: '12px' }}>
        {filtered.length === 0 ? (
          <div style={{ padding: '40px', textAlign: 'center', fontFamily: 'var(--font-mono)', color: 'var(--text-dim)', fontSize: '12px' }}>
            {search ? `NO BOTS MATCH "${search.toUpperCase()}"` : 'NO BOTS RUNNING'}
          </div>
        ) : (
          <div style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fill, minmax(195px, 1fr))',
            gap: '10px',
          }}>
            {filtered.map(bot => (
              <BotCard key={bot.pair} bot={bot} forceTestTrade={forceTestTrade} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
