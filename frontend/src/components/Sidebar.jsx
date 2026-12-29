import React from 'react';
import {
  LayoutDashboard,
  PlayCircle,
  CloudRain,
  BrainCircuit,
  BarChart3,
  History,
  Settings,
  TrafficCone,
} from 'lucide-react';

const NAV_ITEMS = [
  { id: 'overview', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'simulation', label: 'Live Simulation', icon: PlayCircle },
  { id: 'scenarios', label: 'Traffic Scenarios', icon: CloudRain },
  { id: 'ai', label: 'AI Model', icon: BrainCircuit },
  { id: 'comparison', label: 'Performance Comparison', icon: BarChart3 },
  { id: 'history', label: 'Experiment History', icon: History },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export default function Sidebar({ activeTab, setActiveTab, systemStatus }) {
  const connecting = systemStatus === null;
  const backendOk =
    systemStatus?.backend?.status === 'ok' ||
    systemStatus?.backend?.status === 'degraded';
  const aiOk =
    systemStatus?.aiService?.status === 'ok' ||
    systemStatus?.aiService?.status === 'degraded';
  const allReady = backendOk && aiOk;

  return (
    <aside className="sidebar">
      <div className="sidebar-brand">
        <div className="sidebar-logo">
          <TrafficCone size={20} />
        </div>
        <div>
          <div className="sidebar-brand-title">SmartFlow AI</div>
          <div className="sidebar-brand-subtitle">Traffic Signal Control</div>
        </div>
      </div>

      <nav className="sidebar-nav" aria-label="Main Navigation">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              className={`nav-item${isActive ? ' active' : ''}`}
              onClick={() => setActiveTab(item.id)}
              aria-current={isActive ? 'page' : undefined}
            >
              <Icon size={18} strokeWidth={isActive ? 2.2 : 1.8} />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="sidebar-footer">
        <div className="connection-status">
          <span
            className={`dot ${
              connecting ? 'dot-yellow' : allReady ? 'dot-green' : backendOk ? 'dot-yellow' : 'dot-red'
            }`}
          />
          <span>
            {connecting
              ? 'Connecting to server...'
              : allReady
              ? 'System connected'
              : backendOk
              ? 'AI service offline'
              : 'Server offline'}
          </span>
        </div>
        <div className="sidebar-footer-note">Final-Year Project</div>
      </div>
    </aside>
  );
}
