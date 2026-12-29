import React, { useState, useEffect, useCallback } from 'react';
import {
  Play,
  Pause,
  Square,
  RotateCcw,
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  Info,
} from 'lucide-react';
import IntersectionView from '../components/IntersectionView';
import { getSignalColors } from '../utils/signals';
import api from '../api/client';

const EMPTY_METRICS = {
  avg_waiting_time: 0,
  avg_queue_length: 0,
  avg_travel_time: 0,
  throughput_vph: 0,
  completed_trips: 0,
  total_vehicles: 0,
  active_vehicles: 0,
  vehicle_counts: { north: 0, south: 0, east: 0, west: 0 },
  queue_lengths: { north: 0, south: 0, east: 0, west: 0 },
  waiting_times: { north: 0, south: 0, east: 0, west: 0 },
};

const SCENARIO_OPTIONS = [
  { value: 'normal', label: 'Normal Traffic' },
  { value: 'peak_hour', label: 'Peak-Hour Traffic' },
  { value: 'accident', label: 'Accident Situation' },
  { value: 'heavy_rain', label: 'Heavy Rain' },
  { value: 'waterlogging', label: 'Waterlogging / Flooding' },
  { value: 'road_construction', label: 'Road Construction / Lane Closure' },
];

function getFriendlyStatus(status) {
  switch (status) {
    case 'running':
      return { text: 'Simulation running.', cls: 'alert alert-success', badge: 'badge badge-green' };
    case 'paused':
      return { text: 'Simulation paused.', cls: 'alert alert-warning', badge: 'badge badge-yellow' };
    case 'stopping':
      return { text: 'Stopping simulation...', cls: 'alert alert-warning', badge: 'badge badge-yellow' };
    case 'completed':
      return { text: 'Simulation completed.', cls: 'alert alert-success', badge: 'badge badge-green' };
    case 'stopped':
      return { text: 'Simulation stopped.', cls: 'alert alert-info', badge: 'badge badge-gray' };
    case 'error':
    case 'unavailable':
      return { text: 'Simulation service is currently unavailable.', cls: 'alert alert-error', badge: 'badge badge-red' };
    case 'idle':
    default:
      return { text: 'Simulation not started.', cls: 'alert alert-info', badge: 'badge badge-gray' };
  }
}

function getDensityLabel(count) {
  const n = Number(count || 0);
  if (n >= 10) return { label: 'High', cls: 'badge badge-red' };
  if (n >= 4) return { label: 'Medium', cls: 'badge badge-yellow' };
  return { label: 'Low', cls: 'badge badge-green' };
}

export default function LiveSimulationPage({
  activeRunId,
  setActiveRunId,
  simStatus,
  onRefreshStatus,
}) {
  // Options (with sensible defaults)
  const [strategy, setStrategy] = useState('dqn');
  const [scenarioType, setScenarioType] = useState('normal');
  const [controllerMode, setControllerMode] = useState('evaluation');
  const [demand, setDemand] = useState('medium');
  const [duration, setDuration] = useState(300);
  const [seed, setSeed] = useState(42);
  const [useGui, setUseGui] = useState(false);

  // Live telemetry from backend
  const [status, setStatus] = useState(simStatus?.status || 'idle');
  const [effectiveMode, setEffectiveMode] = useState(simStatus?.effective_mode || null);
  const [fallbackReason, setFallbackReason] = useState(simStatus?.fallback_reason || null);
  const [signalState, setSignalState] = useState('');
  const [simTime, setSimTime] = useState(0);
  const [currentPhase, setCurrentPhase] = useState(0);
  const [phaseName, setPhaseName] = useState('North-South Green');
  const [phaseDuration, setPhaseDuration] = useState(0);
  const [metrics, setMetrics] = useState(EMPTY_METRICS);
  const [scenarioInfo, setScenarioInfo] = useState(simStatus?.scenario || null);
  const [recentActions, setRecentActions] = useState([]);
  const [errorMsg, setErrorMsg] = useState(null);
  const [infoMsg, setInfoMsg] = useState(null);
  const [busy, setBusy] = useState(false);

  const applyTelemetry = useCallback((data) => {
    if (!data) return;
    if (data.status) setStatus(data.status);
    if (data.effective_mode) setEffectiveMode(data.effective_mode);
    if ('fallback_reason' in data) setFallbackReason(data.fallback_reason || null);
    if (data.sim_time != null) setSimTime(data.sim_time);

    const tl = data.traffic_light || data;
    if (tl.current_phase != null) setCurrentPhase(tl.current_phase);
    if (tl.phase_name) setPhaseName(tl.phase_name);
    if (tl.phase_duration != null) setPhaseDuration(tl.phase_duration);
    if (tl.state_string) setSignalState(tl.state_string);

    const m = data.metrics || data;
    const per = data.per_approach || data;
    setMetrics({
      avg_waiting_time: m.avg_waiting_time ?? 0,
      avg_queue_length: m.avg_queue_length ?? 0,
      avg_travel_time: m.avg_travel_time ?? 0,
      throughput_vph: m.throughput_vph ?? m.throughput ?? 0,
      completed_trips: m.completed_trips ?? 0,
      total_vehicles: m.total_vehicles ?? 0,
      active_vehicles: m.active_vehicles ?? 0,
      traffic_density: m.traffic_density ?? 0,
      vehicle_positions: Array.isArray(data.vehicle_positions) ? data.vehicle_positions : null,
      vehicle_counts: per.vehicle_counts || EMPTY_METRICS.vehicle_counts,
      queue_lengths: per.queue_lengths || EMPTY_METRICS.queue_lengths,
      waiting_times: per.waiting_times || EMPTY_METRICS.waiting_times,
    });

    if (data.scenario && typeof data.scenario === 'object') {
      setScenarioInfo(data.scenario);
    }
    if (Array.isArray(data.recent_actions)) {
      setRecentActions(data.recent_actions);
    }

    if (data.error) {
      setErrorMsg(data.error);
    }
  }, []);

  const pollTelemetry = useCallback(async () => {
    try {
      const data = activeRunId
        ? await api.getSimulationMetrics(activeRunId)
        : await api.getSimulationStatus();
      applyTelemetry(data);
    } catch {
      // Keep last known view; navbar displays connectivity
    }
  }, [activeRunId, applyTelemetry]);

  useEffect(() => {
    pollTelemetry();
  }, [pollTelemetry]);

  useEffect(() => {
    if (simStatus?.status && simStatus.status !== 'unavailable') {
      applyTelemetry(simStatus);
    } else if (simStatus?.status === 'unavailable') {
      setStatus('unavailable');
    }
  }, [simStatus, applyTelemetry]);

  useEffect(() => {
    const active = status === 'running' || status === 'paused' || status === 'stopping';
    const interval = setInterval(pollTelemetry, active ? 1000 : 5000);
    return () => clearInterval(interval);
  }, [status, pollTelemetry]);

  const isRunning = status === 'running';
  const isPaused = status === 'paused';
  const isActive = isRunning || isPaused || status === 'stopping';

  const handleStart = async () => {
    if (busy) return;
    setErrorMsg(null);
    setInfoMsg(null);

    const durNum = Number(duration);
    const seedNum = Number(seed);
    if (!Number.isFinite(durNum) || durNum < 60 || durNum > 7200) {
      setErrorMsg('Duration must be between 60 and 7200 seconds.');
      return;
    }
    if (!Number.isFinite(seedNum) || seedNum < 0) {
      setErrorMsg('Seed must be 0 or a positive whole number.');
      return;
    }

    setBusy(true);
    try {
      const res = await api.startSimulation({
        strategy,
        controllerMode: strategy === 'dqn' ? controllerMode : 'evaluation',
        scenarioType,
        demand,
        duration: durNum,
        seed: seedNum,
        useGui,
      });
      if (res?.id && setActiveRunId) {
        setActiveRunId(res.id);
      }
      setStatus('running');
      setInfoMsg('Simulation started successfully.');
      if (onRefreshStatus) await onRefreshStatus();
      await pollTelemetry();
    } catch (err) {
      setErrorMsg(`Could not start simulation: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handlePause = async () => {
    if (busy || !activeRunId) return;
    setErrorMsg(null);
    setInfoMsg(null);
    setBusy(true);
    try {
      await api.pauseSimulation(activeRunId);
      setStatus('paused');
      if (onRefreshStatus) await onRefreshStatus();
    } catch (err) {
      setErrorMsg(`Could not pause simulation: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleResume = async () => {
    if (busy || !activeRunId) return;
    setErrorMsg(null);
    setInfoMsg(null);
    setBusy(true);
    try {
      await api.resumeSimulation(activeRunId);
      setStatus('running');
      if (onRefreshStatus) await onRefreshStatus();
    } catch (err) {
      setErrorMsg(`Could not resume simulation: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleStop = async () => {
    if (busy) return;
    setErrorMsg(null);
    setInfoMsg(null);
    setBusy(true);
    try {
      if (activeRunId) {
        const saved = await api.stopSimulation(activeRunId);
        setStatus(saved?.status || 'stopped');
        setInfoMsg(
          `Simulation saved. Average wait time: ${saved?.avgWaitingTime ?? 0}s (${saved?.completedTrips ?? 0} vehicles completed).`
        );
      } else {
        await api.resetSimulation(null);
        setStatus('idle');
      }
      if (onRefreshStatus) await onRefreshStatus();
      await pollTelemetry();
    } catch (err) {
      setErrorMsg(`Could not stop simulation: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleReset = async () => {
    if (busy) return;
    setErrorMsg(null);
    setInfoMsg(null);
    setBusy(true);
    try {
      await api.resetSimulation(activeRunId);
      setStatus('idle');
      setSimTime(0);
      setCurrentPhase(0);
      setPhaseName('North-South Green');
      setPhaseDuration(0);
      setMetrics(EMPTY_METRICS);
      if (setActiveRunId) setActiveRunId(null);
      setInfoMsg('Simulation reset to initial state.');
      if (onRefreshStatus) await onRefreshStatus();
    } catch (err) {
      setErrorMsg(`Could not reset simulation: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const statusMeta = getFriendlyStatus(status);
  const signals = getSignalColors(currentPhase);

  const directions = [
    { key: 'north', label: 'North', color: signals.ns },
    { key: 'south', label: 'South', color: signals.ns },
    { key: 'east', label: 'East', color: signals.ew },
    { key: 'west', label: 'West', color: signals.ew },
  ];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {/* Simple Status Banner */}
      <div className={statusMeta.cls} role="status">
        <div className="alert-content">
          <Info size={16} />
          <span style={{ fontWeight: 500 }}>{statusMeta.text}</span>
          {(isRunning || isPaused) && (
            <span style={{ opacity: 0.85 }}>
              &middot; Elapsed: {Math.floor(simTime / 60)}m {Math.round(simTime % 60)}s
            </span>
          )}
        </div>
        <span style={{ fontSize: '12px', fontWeight: 500 }}>
          {effectiveMode === 'fixed_time_fallback'
            ? 'Fixed-Time Fallback'
            : strategy === 'dqn'
            ? 'SmartFlow AI'
            : 'Fixed-Time'}
        </span>
      </div>

      {fallbackReason && (isRunning || isPaused) && (
        <div className="alert alert-warning">
          <div className="alert-content">
            <AlertTriangle size={16} />
            <span>{fallbackReason}</span>
          </div>
        </div>
      )}

      {/* Error / Info Feedback */}
      {errorMsg && (
        <div className="alert alert-error">
          <div className="alert-content">
            <AlertTriangle size={16} />
            <span>{errorMsg}</span>
          </div>
        </div>
      )}

      {infoMsg && !errorMsg && (
        <div className="alert alert-success">
          <div className="alert-content">
            <CheckCircle2 size={16} />
            <span>{infoMsg}</span>
          </div>
        </div>
      )}

      {/* Simple Controls Bar */}
      <div className="card">
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: '16px',
          }}
        >
          {/* 4 Requested Controls: Start, Pause, Resume, Stop */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleStart}
              disabled={busy || isActive || status === 'unavailable'}
            >
              <Play size={16} />
              Start
            </button>

            <button
              type="button"
              className="btn btn-warning"
              onClick={handlePause}
              disabled={busy || !isRunning || !activeRunId}
            >
              <Pause size={16} />
              Pause
            </button>

            <button
              type="button"
              className="btn btn-success"
              onClick={handleResume}
              disabled={busy || !isPaused || !activeRunId}
            >
              <Play size={16} />
              Resume
            </button>

            <button
              type="button"
              className="btn btn-danger"
              onClick={handleStop}
              disabled={busy || !isActive}
            >
              <Square size={16} />
              Stop
            </button>
          </div>

          {/* Quick Controller & Scenario Selectors */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
            <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '13px', color: 'var(--text-secondary)' }}>
              Scenario
              <select
                aria-label="Traffic Scenario"
                className="form-select"
                value={scenarioType}
                onChange={(e) => setScenarioType(e.target.value)}
                disabled={isActive || busy}
              >
                {SCENARIO_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>

            <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '13px', color: 'var(--text-secondary)' }}>
              Controller
              <select
                aria-label="Controller"
                className="form-select"
                value={strategy}
                onChange={(e) => setStrategy(e.target.value)}
                disabled={isActive || busy}
              >
                <option value="dqn">SmartFlow AI</option>
                <option value="fixed_time">Fixed-Time</option>
              </select>
            </label>

            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={handleReset}
              disabled={busy}
              title="Reset simulation view"
            >
              <RotateCcw size={14} />
              Reset
            </button>
          </div>
          {/* Recent AI / Controller Signal Decisions */}
          <div className="card">
            <h3 className="card-title" style={{ marginBottom: '10px' }}>
              Recent Signal Decisions (DQN / Controller)
            </h3>
            {recentActions.length === 0 ? (
              <p style={{ fontSize: '13px', color: 'var(--text-muted)' }}>
                No signal decisions yet. Start a simulation to observe live traffic signal actions.
              </p>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                {recentActions.slice(-5).reverse().map((act) => (
                  <div
                    key={`${act.step}-${act.phase}`}
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      gap: '10px',
                      padding: '8px 10px',
                      borderRadius: '6px',
                      background: 'var(--bg-page)',
                      border: '1px solid var(--border)',
                      fontSize: '12px',
                    }}
                  >
                    <div>
                      <strong style={{ color: 'var(--text-primary)' }}>
                        Step {act.step}: {act.action_name}
                      </strong>{' '}
                      <span style={{ color: 'var(--text-secondary)' }}>· {act.phase_name}</span>
                      {act.reason && (
                        <div style={{ color: 'var(--text-muted)', marginTop: '2px' }}>{act.reason}</div>
                      )}
                    </div>
                    {act.reward != null && (
                      <span className="badge badge-blue">Reward {Number(act.reward).toFixed(3)}</span>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Main Content: Intersection + Four-Direction Info */}
      <div className="sim-grid">
        <IntersectionView
          currentPhase={currentPhase}
          phaseName={phaseName}
          phaseDuration={phaseDuration}
          metrics={metrics}
          isSimulating={isRunning}
          strategy={strategy}
          effectiveMode={effectiveMode}
          signalState={signalState}
          scenario={scenarioInfo}
        />

        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          {/* Overall Summary Numbers */}
          <div className="card">
            <h3 className="card-title" style={{ marginBottom: '14px' }}>
              Live Summary
            </h3>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '14px' }}>
              <div style={{ padding: '12px', background: 'var(--bg-page)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Average Waiting Time</div>
                <div style={{ fontSize: '20px', fontWeight: 700, color: 'var(--text-primary)', marginTop: '2px' }}>
                  {Number(metrics.avg_waiting_time).toFixed(1)} <span style={{ fontSize: '13px', fontWeight: 500, color: 'var(--text-muted)' }}>sec</span>
                </div>
              </div>
              <div style={{ padding: '12px', background: 'var(--bg-page)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Waiting Vehicles</div>
                <div style={{ fontSize: '20px', fontWeight: 700, color: 'var(--text-primary)', marginTop: '2px' }}>
                  {Number(metrics.avg_queue_length).toFixed(1)} <span style={{ fontSize: '13px', fontWeight: 500, color: 'var(--text-muted)' }}>avg/lane</span>
                </div>
              </div>
              <div style={{ padding: '12px', background: 'var(--bg-page)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Vehicles Completed</div>
                <div style={{ fontSize: '20px', fontWeight: 700, color: 'var(--text-primary)', marginTop: '2px' }}>
                  {metrics.completed_trips}
                </div>
              </div>
              <div style={{ padding: '12px', background: 'var(--bg-page)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Throughput</div>
                <div style={{ fontSize: '20px', fontWeight: 700, color: 'var(--text-primary)', marginTop: '2px' }}>
                  {Math.round(Number(metrics.throughput_vph))} <span style={{ fontSize: '13px', fontWeight: 500, color: 'var(--text-muted)' }}>veh/hr</span>
                </div>
              </div>
            </div>
          </div>

          {/* Four-Direction Traffic Information */}
          <div className="card">
            <h3 className="card-title" style={{ marginBottom: '14px' }}>
              Four-Direction Traffic Status
            </h3>
            <div className="directions-grid">
              {directions.map((dir) => {
                const count = Number(metrics.vehicle_counts[dir.key] || 0);
                const queue = Number(metrics.queue_lengths[dir.key] || 0);
                const wait = Number(metrics.waiting_times[dir.key] || 0);
                const density = getDensityLabel(count);
                const sigBadge =
                  dir.color === 'green'
                    ? 'badge badge-green'
                    : dir.color === 'yellow'
                    ? 'badge badge-yellow'
                    : 'badge badge-red';

                return (
                  <div
                    key={dir.key}
                    style={{
                      padding: '14px',
                      borderRadius: '8px',
                      border: '1px solid var(--border)',
                      background: 'var(--bg-page)',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '10px',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <strong style={{ fontSize: '14px', color: 'var(--text-primary)' }}>
                        {dir.label}
                      </strong>
                      <span className={sigBadge} style={{ padding: '2px 8px' }}>
                        <span className={`dot dot-${dir.color}`} />
                        {dir.color.charAt(0).toUpperCase() + dir.color.slice(1)}
                      </span>
                    </div>

                    <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '13px', color: 'var(--text-secondary)' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                        <span>Waiting vehicles</span>
                        <strong style={{ color: 'var(--text-primary)' }}>{queue}</strong>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span>Traffic density</span>
                        <span className={density.cls} style={{ padding: '1px 7px', fontSize: '11px' }}>
                          {density.label} ({count})
                        </span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                        <span>Average wait</span>
                        <strong style={{ color: 'var(--text-primary)' }}>{wait.toFixed(1)}s</strong>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
          {/* Recent AI / Controller Signal Decisions */}
          <div className="card">
            <h3 className="card-title" style={{ marginBottom: '10px' }}>
              Recent Signal Decisions (DQN / Controller)
            </h3>
            {recentActions.length === 0 ? (
              <p style={{ fontSize: '13px', color: 'var(--text-muted)' }}>
                No signal decisions yet. Start a simulation to observe live traffic signal actions.
              </p>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                {recentActions.slice(-5).reverse().map((act) => (
                  <div
                    key={`${act.step}-${act.phase}`}
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      gap: '10px',
                      padding: '8px 10px',
                      borderRadius: '6px',
                      background: 'var(--bg-page)',
                      border: '1px solid var(--border)',
                      fontSize: '12px',
                    }}
                  >
                    <div>
                      <strong style={{ color: 'var(--text-primary)' }}>
                        Step {act.step}: {act.action_name}
                      </strong>{' '}
                      <span style={{ color: 'var(--text-secondary)' }}>· {act.phase_name}</span>
                      {act.reason && (
                        <div style={{ color: 'var(--text-muted)', marginTop: '2px' }}>{act.reason}</div>
                      )}
                    </div>
                    {act.reward != null && (
                      <span className="badge badge-blue">Reward {Number(act.reward).toFixed(3)}</span>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Collapsible Simulation Options (preserves every existing control) */}
      <details className="details-box">
        <summary className="details-summary">
          <span>Simulation Options (Traffic level, duration, mode)</span>
          <ChevronDown size={16} className="details-chevron" />
        </summary>
        <div className="details-body">
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
              gap: '16px',
              alignItems: 'end',
            }}
          >
            <div className="form-field">
              <label className="form-label" htmlFor="sim-demand">Traffic Level</label>
              <select
                id="sim-demand"
                className="form-select"
                value={demand}
                onChange={(e) => setDemand(e.target.value)}
                disabled={isActive || busy}
              >
                <option value="low">Low traffic</option>
                <option value="medium">Medium traffic</option>
                <option value="high">High traffic</option>
              </select>
            </div>

            <div className="form-field">
              <label className="form-label" htmlFor="sim-duration">Duration (seconds)</label>
              <input
                id="sim-duration"
                type="number"
                min={60}
                max={7200}
                step={60}
                className="form-input"
                value={duration}
                onChange={(e) => setDuration(e.target.value)}
                disabled={isActive || busy}
              />
            </div>

            <div className="form-field">
              <label className="form-label" htmlFor="sim-mode">AI Mode</label>
              <select
                id="sim-mode"
                className="form-select"
                value={strategy === 'dqn' ? controllerMode : 'evaluation'}
                onChange={(e) => setControllerMode(e.target.value)}
                disabled={isActive || busy || strategy !== 'dqn'}
              >
                <option value="evaluation">Normal (Trained model)</option>
                <option value="training">Learning (Update model)</option>
              </select>
            </div>

            <div className="form-field">
              <label className="form-label" htmlFor="sim-seed">Random Seed</label>
              <input
                id="sim-seed"
                type="number"
                min={0}
                className="form-input"
                value={seed}
                onChange={(e) => setSeed(e.target.value)}
                disabled={isActive || busy}
              />
            </div>

            <label
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
                fontSize: '13px',
                color: 'var(--text-secondary)',
                paddingBottom: '9px',
                cursor: isActive ? 'not-allowed' : 'pointer',
              }}
            >
              <input
                type="checkbox"
                checked={useGui}
                onChange={(e) => setUseGui(e.target.checked)}
                disabled={isActive || busy}
              />
              Open SUMO window
            </label>
          </div>
        </div>
      </details>
    </div>
  );
}
