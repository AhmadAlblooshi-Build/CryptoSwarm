export default function Header({ swarm, connected, lastUpdated, onPauseAll, onResumeAll }) {
  const pnl = swarm?.total_pnl_usd ?? 0;
  const isUp = pnl >= 0;
  const capital = swarm?.total_capital ?? 0;
  const mode = swarm?.mode ?? 'PAPER';
  const isLive = mode === 'LIVE';

  return (
    <header style={{
      height: 'var(--header-height)',
      background: 'var(--bg-deep)',
      borderBottom: '1px solid var(--border-dim)',
      display: 'flex',
      alignItems: 'center',
      padding: '0 20px',
      gap: '24px',
      flexShrink: 0,
      position: 'relative',
      zIndex: 100,
    }}>
      {/* Logo */}
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
        <div style={{
          width: '7px', height: '7px', borderRadius: '50%',
          background: 'var(--green)',
          animation: 'pulse-green 2s infinite'
        }} />
        <span style={{
          fontFamily: 'var(--font-display)',
          fontSize: '18px',
          fontWeight: 700,
          letterSpacing: '4px',
          color: 'var(--text-primary)',
        }}>AMBAI</span>
        <span style={{
          fontFamily: 'var(--font-display)',
          fontSize: '18px',
          fontWeight: 400,
          letterSpacing: '4px',
          color: 'var(--cyan)',
        }}>SWARM</span>
      </div>

      {/* Mode */}
      <div style={{
        padding: '2px 10px',
        border: `1px solid ${isLive ? 'var(--red)' : 'rgba(0,230,118,0.3)'}`,
        background: isLive ? 'var(--red-dim)' : 'var(--green-dim)',
        borderRadius: '2px',
        fontFamily: 'var(--font-mono)',
        fontSize: '10px',
        letterSpacing: '2px',
        color: isLive ? 'var(--red)' : 'var(--green)',
      }}>
        {isLive ? '⚡ LIVE' : '◉ PAPER'}
      </div>

      {/* Bots count */}
      <div style={{
        fontFamily: 'var(--font-mono)',
        fontSize: '11px',
        color: 'var(--text-secondary)',
      }}>
        <span style={{ color: 'var(--cyan)', fontWeight: 600 }}>{swarm?.total_bots ?? 0}</span> BOTS
      </div>

      <div style={{ flex: 1 }} />

      {/* Capital */}
      <div style={{ textAlign: 'right' }}>
        <div style={{ fontFamily: 'var(--font-mono)', fontSize: '9px', color: 'var(--text-dim)', letterSpacing: '2px', marginBottom: '2px' }}>CAPITAL</div>
        <div style={{
          fontFamily: 'var(--font-mono)',
          fontSize: '20px',
          fontWeight: 600,
          color: 'var(--text-primary)',
          letterSpacing: '1px',
        }}>
          ${capital.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
        </div>
      </div>

      {/* Divider */}
      <div style={{ width: '1px', height: '30px', background: 'var(--border-dim)' }} />

      {/* P&L */}
      <div style={{ textAlign: 'right' }}>
        <div style={{ fontFamily: 'var(--font-mono)', fontSize: '9px', color: 'var(--text-dim)', letterSpacing: '2px', marginBottom: '2px' }}>TODAY P&L</div>
        <div style={{
          fontFamily: 'var(--font-mono)',
          fontSize: '20px',
          fontWeight: 600,
          color: isUp ? 'var(--green)' : 'var(--red)',
          textShadow: isUp ? '0 0 15px rgba(0,230,118,0.5)' : '0 0 15px rgba(255,23,68,0.5)',
        }}>
          {isUp ? '+' : ''}${Math.abs(pnl).toFixed(2)}
        </div>
      </div>

      {/* Divider */}
      <div style={{ width: '1px', height: '30px', background: 'var(--border-dim)' }} />

      {/* Connection */}
      <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
        <div style={{
          width: '6px', height: '6px', borderRadius: '50%',
          background: connected ? 'var(--green)' : 'var(--red)',
          animation: connected ? 'pulse-green 2s infinite' : 'none',
          flexShrink: 0,
        }} />
        <div>
          <div style={{ fontFamily: 'var(--font-mono)', fontSize: '10px', color: connected ? 'var(--green)' : 'var(--red)', letterSpacing: '1px' }}>
            {connected ? 'LIVE' : 'OFFLINE'}
          </div>
          {lastUpdated && (
            <div style={{ fontFamily: 'var(--font-mono)', fontSize: '9px', color: 'var(--text-dim)' }}>
              {lastUpdated.toLocaleTimeString()}
            </div>
          )}
        </div>
      </div>

      {/* Controls */}
      <div style={{ display: 'flex', gap: '6px' }}>
        <button onClick={onPauseAll} style={{
          padding: '6px 14px',
          background: 'var(--bg-raised)',
          border: '1px solid var(--border-mid)',
          color: 'var(--yellow)',
          fontFamily: 'var(--font-display)',
          fontSize: '11px',
          fontWeight: 600,
          letterSpacing: '1px',
          borderRadius: '2px',
          cursor: 'pointer',
        }}>⏸ PAUSE</button>
        <button onClick={onResumeAll} style={{
          padding: '6px 14px',
          background: 'var(--green-dim)',
          border: '1px solid rgba(0,230,118,0.3)',
          color: 'var(--green)',
          fontFamily: 'var(--font-display)',
          fontSize: '11px',
          fontWeight: 600,
          letterSpacing: '1px',
          borderRadius: '2px',
          cursor: 'pointer',
        }}>▶ RESUME</button>
      </div>
    </header>
  );
}
