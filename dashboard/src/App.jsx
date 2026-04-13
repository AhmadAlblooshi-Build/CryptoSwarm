import { useState } from 'react';
import { useSwarmData } from './hooks/useSwarmData';
import Header from './components/Header';
import TabBar from './components/TabBar';
import OverviewTab from './components/tabs/OverviewTab';
import BotsTab from './components/tabs/BotsTab';
import SignalsTab from './components/tabs/SignalsTab';
import TradesTab from './components/tabs/TradesTab';
import RiskTab from './components/tabs/RiskTab';

const TABS = [
  { id: 'overview', label: 'OVERVIEW', icon: '◈' },
  { id: 'bots', label: 'BOTS', icon: '⬡' },
  { id: 'signals', label: 'SIGNALS', icon: '◎' },
  { id: 'trades', label: 'TRADES', icon: '⟳' },
  { id: 'risk', label: 'RISK', icon: '⚠' },
];

export default function App() {
  const [activeTab, setActiveTab] = useState('overview');

  const {
    swarm, bots, trades, openTrades, performance,
    macroSignals, activityFeed, heatmap,
    lastUpdated, connected, wsData,
    forceTestTrade, pauseBot, resumeBot, pauseAll, resumeAll
  } = useSwarmData();

  const tabProps = {
    swarm, bots, trades, openTrades, performance,
    macroSignals, activityFeed, heatmap,
    lastUpdated, connected, wsData,
    forceTestTrade, pauseBot, resumeBot
  };

  return (
    <div style={{
      height: '100vh',
      display: 'flex',
      flexDirection: 'column',
      background: 'var(--bg-void)',
      overflow: 'hidden'
    }}>
      <Header
        swarm={swarm}
        connected={connected}
        lastUpdated={lastUpdated}
        onPauseAll={pauseAll}
        onResumeAll={resumeAll}
      />
      <TabBar
        tabs={TABS}
        activeTab={activeTab}
        onTabChange={setActiveTab}
        swarm={swarm}
        openTrades={openTrades}
      />
      <div style={{ flex: 1, overflow: 'hidden' }}>
        {activeTab === 'overview' && <OverviewTab {...tabProps} />}
        {activeTab === 'bots' && <BotsTab {...tabProps} />}
        {activeTab === 'signals' && <SignalsTab {...tabProps} />}
        {activeTab === 'trades' && <TradesTab {...tabProps} />}
        {activeTab === 'risk' && <RiskTab {...tabProps} />}
      </div>
    </div>
  );
}
