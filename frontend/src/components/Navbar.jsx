import React from 'react';

const PAGE_TITLES = {
  overview: 'Dashboard',
  simulation: 'Live Simulation',
  scenarios: 'Traffic Scenarios',
  ai: 'AI Model',
  comparison: 'Performance Comparison',
  history: 'Experiment History',
  settings: 'Settings',
};

function getStatusBadge(rawStatus) {
  switch (rawStatus) {
    case 'running':
      return { cls: 'badge badge-green', dot: 'dot dot-green', text: 'Simulation running' };
    case 'paused':
      return { cls: 'badge badge-yellow', dot: 'dot dot-yellow', text: 'Simulation paused' };
    case 'stopping':
      return { cls: 'badge badge-yellow', dot: 'dot dot-yellow', text: 'Stopping...' };
    case 'completed':
      return { cls: 'badge badge-green', dot: 'dot dot-green', text: 'Simulation completed' };
    case 'stopped':
      return { cls: 'badge badge-gray', dot: 'dot dot-gray', text: 'Simulation stopped' };
    case 'error':
    case 'unavailable':
      return { cls: 'badge badge-red', dot: 'dot dot-red', text: 'Server offline' };
    case 'idle':
    default:
      return { cls: 'badge badge-gray', dot: 'dot dot-gray', text: 'Simulation not started' };
  }
}

export default function Navbar({ activeTab, simStatus }) {
  const title = PAGE_TITLES[activeTab] || 'SmartFlow AI';
  const badge = getStatusBadge(simStatus?.status || 'idle');

  return (
    <header className="top-navbar">
      <h1 className="top-navbar-title">{title}</h1>

      <div className="top-navbar-right">
        <span className={badge.cls}>
          <span className={badge.dot} />
          {badge.text}
        </span>
      </div>
    </header>
  );
}
