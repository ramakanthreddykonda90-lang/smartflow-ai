import React, { useState, useEffect, useCallback } from 'react';
import {
  Play,
  Pause,
  Square,
  RotateCcw,
  AlertTriangle,
  CheckCircle2,
  Car,
  CloudRain,
  Waves,
  TrendingUp,
  Construction,
  ShieldAlert,
  ShieldCheck,
  Info,
} from 'lucide-react';
import IntersectionView from '../components/IntersectionView';
import { getSignalColors } from '../utils/signals';
import api from '../api/client';

const DEFAULT_SCENARIOS = [
  {
    scenario_type: 'normal',
    name: 'Normal Traffic',
    description: 'Standard traffic conditions with regular vehicle speeds and all lanes open.',
    traffic_condition: 'Regular flow, clear weather, full capacity',
    expected_impact: 'Baseline waiting times, smooth movement across all four directions.',
    supports_incident: false,
    supports_target_lane: false,
    default_target: null,
    default_severity: 'medium',
  },
  {
    scenario_type: 'accident',
    name: 'Accident Situation',
    description: 'Blocks a selected lane to simulate a stalled vehicle or minor crash without requiring physical collisions.',
    traffic_condition: 'Lane blocked, reduced road capacity',
    expected_impact: 'Congestion builds behind the blocked lane; vehicles merge into the open lane.',
    supports_incident: true,
    supports_target_lane: true,
    default_target: 'north_in_0',
    default_severity: 'high',
  },
  {
    scenario_type: 'heavy_rain',
    name: 'Heavy Rain',
    description: 'Simulates wet roads and poor visibility by reducing vehicle speeds and increasing safe following distance.',
    traffic_condition: 'Slippery roads, slower speeds, larger gaps',
    expected_impact: 'Longer travel times and growing queues during green phases.',
    supports_incident: true,
    supports_target_lane: false,
    default_target: 'all_roads',
    default_severity: 'medium',
  },
  {
    scenario_type: 'waterlogging',
    name: 'Waterlogging / Flooding',
    description: 'Simulates a flooded road using speed limits and lane closure restrictions (not water physics).',
    traffic_condition: 'Flooded surface, restricted access & low speed',
    expected_impact: 'Sharp slowdown and heavy queueing on the affected approach.',
    supports_incident: true,
    supports_target_lane: true,
    default_target: 'west_in_0',
    default_severity: 'high',
  },
  {
    scenario_type: 'peak_hour',
    name: 'Peak-Hour Traffic',
    description: 'Generates heavy, uneven rush-hour vehicle arrivals from different directions.',
    traffic_condition: 'High asymmetric demand across approaches',
    expected_impact: 'Longer queues on busy corridors; tests adaptive signal timing.',
    supports_incident: false,
    supports_target_lane: false,
    default_target: 'north_south_corridor',
    default_severity: 'high',
  },
  {
    scenario_type: 'road_construction',
    name: 'Road Construction / Lane Closure',
    description: 'Closes a lane for maintenance work and lowers speed in the adjacent lane until reopened.',
    traffic_condition: 'Work zone active, lane closed, reduced speed',
    expected_impact: 'Bottleneck and slower throughput until construction is completed.',
    supports_incident: true,
    supports_target_lane: true,
    default_target: 'east_in_0',
    default_severity: 'medium',
  },
];

const LANE_OPTIONS = [
  { value: 'north_in_0', label: 'North – Right Lane' },
  { value: 'north_in_1', label: 'North – Left Lane' },
  { value: 'south_in_0', label: 'South – Right Lane' },
  { value: 'south_in_1', label: 'South – Left Lane' },
  { value: 'east_in_0', label: 'East – Right Lane' },
  { value: 'east_in_1', label: 'East – Left Lane' },
  { value: 'west_in_0', label: 'West – Right Lane' },
  { value: 'west_in_1', label: 'West – Left Lane' },
];

function getScenarioIcon(type) {
  switch (type) {
    case 'accident':
      return AlertTriangle;
    case 'heavy_rain':
      return CloudRain;
    case 'waterlogging':
      return Waves;
    case 'peak_hour':
      return TrendingUp;
    case 'road_construction':
      return Construction;
    case 'normal':
    default:
      return Car;
  }
}

const EMPTY_METRICS = {
  avg_waiting_time: 0,
  avg_queue_length: 0,
  avg_travel_time: 0,
  throughput_vph: 0,
  completed_trips: 0,
  total_vehicles: 0,
  active_vehicles: 0,
  traffic_density: 0,
  vehicle_positions: null,
  vehicle_counts: { north: 0, south: 0, east: 0, west: 0 },
  queue_lengths: { north: 0, south: 0, east: 0, west: 0 },
  waiting_times: { north: 0, south: 0, east: 0, west: 0 },
};

export default function TrafficScenariosPage({
  activeRunId,
  setActiveRunId,
  simStatus,
  onRefreshStatus,
}) {
  const [scenarios, setScenarios] = useState(DEFAULT_SCENARIOS);
  const [selectedType, setSelectedType] = useState('normal');

  // Configuration panel state
  const [strategy, setStrategy] = useState('dqn');
  const [demand, setDemand] = useState('medium');
  const [duration, setDuration] = useState(180);
  const [severity, setSeverity] = useState('high');
  const [affectedTarget, setAffectedTarget] = useState('north_in_0');
  const [incidentStartS, setIncidentStartS] = useState(10);
  const [incidentDurationS, setIncidentDurationS] = useState(0);
  const [partialClosure, setPartialClosure] = useState(true);

  // Live telemetry state
  const [status, setStatus] = useState(simStatus?.status || 'idle');
  const [effectiveMode, setEffectiveMode] = useState(simStatus?.effective_mode || null);
  const [fallbackReason, setFallbackReason] = useState(simStatus?.fallback_reason || null);
  const [simTime, setSimTime] = useState(0);
  const [currentPhase, setCurrentPhase] = useState(0);
  const [phaseName, setPhaseName] = useState('North-South Green');
  const [phaseDuration, setPhaseDuration] = useState(0);
  const [signalState, setSignalState] = useState('');
  const [metrics, setMetrics] = useState(EMPTY_METRICS);
  const [scenarioState, setScenarioState] = useState(simStatus?.scenario || null);
  const [errorMsg, setErrorMsg] = useState(null);
  const [infoMsg, setInfoMsg] = useState(null);
  const [busy, setBusy] = useState(false);

  // Load scenario catalog from backend (keeps defaults if temporarily unreachable)
  useEffect(() => {
    let cancelled = false;
    api.getScenarios()
      .then((res) => {
        if (!cancelled && Array.isArray(res?.scenarios) && res.scenarios.length > 0) {
          setScenarios(res.scenarios);
        }
      })
      .catch(() => {
        // Defaults remain usable
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const selectedMeta =
    scenarios.find((s) => s.scenario_type === selectedType) || scenarios[0];

  const handleSelectScenario = (sc) => {
    setSelectedType(sc.scenario_type);
    setSeverity(sc.default_severity || 'medium');
    if (sc.default_target && sc.supports_target_lane) {
      setAffectedTarget(sc.default_target);
    }
    setErrorMsg(null);
  };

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

    if (data.scenario) {
      setScenarioState(data.scenario);
    }
    if (data.error) setErrorMsg(data.error);
  }, []);

  const pollTelemetry = useCallback(async () => {
    try {
      const data = activeRunId
        ? await api.getSimulationMetrics(activeRunId)
        : await api.getSimulationStatus();
      applyTelemetry(data);
    } catch {
      // Keep last state
    }
  }, [activeRunId, applyTelemetry]);

  useEffect(() => {
    pollTelemetry();
  }, [pollTelemetry]);

  useEffect(() => {
    if (simStatus?.status && simStatus.status !== 'unavailable') {
      applyTelemetry(simStatus);
    }
  }, [simStatus, applyTelemetry]);

  const isRunning = status === 'running';
  const isPaused = status === 'paused';
  const isActive = isRunning || isPaused || status === 'stopping';

  useEffect(() => {
    const interval = setInterval(pollTelemetry, isActive ? 1000 : 5000);
    return () => clearInterval(interval);
  }, [isActive, pollTelemetry]);

  const startScenario = async (overrideType = null) => {
    if (busy || isActive) return;
    const typeToRun = overrideType || selectedType;
    const metaToRun = scenarios.find((s) => s.scenario_type === typeToRun) || selectedMeta;
    setErrorMsg(null);
    setInfoMsg(null);

    const durNum = Number(duration);
    if (!Number.isFinite(durNum) || durNum < 60 || durNum > 7200) {
      setErrorMsg('Duration must be between 60 and 7200 seconds.');
      return;
    }

    setBusy(true);
    try {
      const payload = {
        strategy,
        controllerMode: 'evaluation',
        demand,
        duration: durNum,
        seed: 42,
        useGui: false,
        scenarioType: typeToRun,
        severity: overrideType ? metaToRun.default_severity || severity : severity,
        incidentStartS: metaToRun.supports_incident ? Number(incidentStartS) : 0,
        incidentDurationS: metaToRun.supports_incident ? Number(incidentDurationS) : 0,
        partialClosure: typeToRun === 'waterlogging' ? partialClosure : true,
      };
      if (metaToRun.supports_target_lane) {
        payload.affectedTarget = overrideType
          ? metaToRun.default_target || affectedTarget
          : affectedTarget;
      }

      const res = await api.startSimulation(payload);
      if (res?.id && setActiveRunId) setActiveRunId(res.id);
      if (overrideType) handleSelectScenario(metaToRun);
      setStatus('running');
      setInfoMsg(`Started "${metaToRun.name}" with ${strategy === 'dqn' ? 'SmartFlow AI' : 'Fixed-Time'} control.`);
      if (onRefreshStatus) await onRefreshStatus();
      await pollTelemetry();
    } catch (err) {
      setErrorMsg(`Could not start scenario: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handlePause = async () => {
    if (busy || !activeRunId) return;
    setBusy(true);
    try {
      await api.pauseSimulation(activeRunId);
      setStatus('paused');
      if (onRefreshStatus) await onRefreshStatus();
    } catch (err) {
      setErrorMsg(`Could not pause: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleResume = async () => {
    if (busy || !activeRunId) return;
    setBusy(true);
    try {
      await api.resumeSimulation(activeRunId);
      setStatus('running');
      if (onRefreshStatus) await onRefreshStatus();
    } catch (err) {
      setErrorMsg(`Could not resume: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleStop = async () => {
    if (busy) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      if (activeRunId) {
        const saved = await api.stopSimulation(activeRunId);
        setStatus(saved?.status || 'stopped');
        setInfoMsg(
          `Scenario saved as Experiment #${activeRunId} (${saved?.completedTrips ?? 0} trips, avg wait ${saved?.avgWaitingTime ?? 0}s).`
        );
      } else {
        await api.resetSimulation(null);
        setStatus('idle');
      }
      if (onRefreshStatus) await onRefreshStatus();
      await pollTelemetry();
    } catch (err) {
      setErrorMsg(`Could not stop: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleReset = async () => {
    if (busy) return;
    setBusy(true);
    setErrorMsg(null);
    setInfoMsg(null);
    try {
      await api.resetSimulation(activeRunId);
      setStatus('idle');
      setSimTime(0);
      setMetrics(EMPTY_METRICS);
      setScenarioState(null);
      if (setActiveRunId) setActiveRunId(null);
      if (onRefreshStatus) await onRefreshStatus();
    } catch (err) {
      setErrorMsg(`Could not reset: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleActivateIncident = async () => {
    if (busy || !activeRunId) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const resp = await api.activateIncident(activeRunId);
      if (resp?.scenario) setScenarioState(resp.scenario);
      setInfoMsg(resp?.scenario?.status_message || 'Incident activated.');
      await pollTelemetry();
    } catch (err) {
      setErrorMsg(`Could not activate incident: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleClearIncident = async () => {
    if (busy || !activeRunId) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const resp = await api.clearIncident(activeRunId);
      if (resp?.scenario) setScenarioState(resp.scenario);
      setInfoMsg(resp?.scenario?.status_message || 'Incident cleared and road restored.');
      await pollTelemetry();
    } catch (err) {
      setErrorMsg(`Could not clear incident: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const activeScenarioType = scenarioState?.scenario_type || selectedType;
  const activeScenarioMeta =
    scenarios.find((s) => s.scenario_type === activeScenarioType) || selectedMeta;
  const incidentActive = Boolean(scenarioState?.incident_active);
  const canControlIncident =
    isActive &&
    activeRunId &&
    activeScenarioMeta.supports_incident &&
    ['accident', 'heavy_rain', 'waterlogging', 'road_construction'].includes(activeScenarioType);

  const statusBannerText = scenarioState?.status_message || `${selectedMeta.name} ready.`;
  const bannerCls = incidentActive
    ? activeScenarioType === 'heavy_rain' || activeScenarioType === 'road_construction'
      ? 'alert alert-warning'
      : activeScenarioType === 'peak_hour'
      ? 'alert alert-info'
      : 'alert alert-error'
    : scenarioState?.incident_status === 'cleared'
    ? 'alert alert-success'
    : 'alert alert-info';

  const signals = getSignalColors(currentPhase);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {/* Simple Intro */}
      <section className="card">
        <h2 className="card-title" style={{ fontSize: '18px', marginBottom: '6px' }}>
          Real-World Traffic Scenarios
        </h2>
        <p style={{ fontSize: '14px', color: 'var(--text-secondary)' }}>
          Choose a real-world traffic situation below to run in SUMO and see how Fixed-Time and SmartFlow AI traffic signals respond.
        </p>
      </section>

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

      {fallbackReason && isActive && (
        <div className="alert alert-warning">
          <div className="alert-content">
            <AlertTriangle size={16} />
            <span>{fallbackReason}</span>
          </div>
        </div>
      )}

      {/* 6 Scenario Cards */}
      <section
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(290px, 1fr))',
          gap: '16px',
        }}
        aria-label="Scenario Selection Cards"
      >
        {scenarios.map((sc) => {
          const Icon = getScenarioIcon(sc.scenario_type);
          const isSelected = selectedType === sc.scenario_type;
          const isRunningThis = isActive && activeScenarioType === sc.scenario_type;

          return (
            <div
              key={sc.scenario_type}
              className="card"
              onClick={() => !isActive && handleSelectScenario(sc)}
              style={{
                cursor: isActive ? 'default' : 'pointer',
                borderColor: isRunningThis
                  ? 'var(--success)'
                  : isSelected
                  ? 'var(--primary)'
                  : 'var(--border)',
                boxShadow: isSelected ? '0 0 0 2px rgba(37, 99, 235, 0.12)' : 'var(--shadow-sm)',
                display: 'flex',
                flexDirection: 'column',
                gap: '10px',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                  <span
                    className="stat-icon"
                    style={{
                      background: isSelected ? 'var(--primary-soft)' : 'var(--bg-subtle)',
                      color: isSelected ? 'var(--primary)' : 'var(--text-secondary)',
                    }}
                  >
                    <Icon size={18} />
                  </span>
                  <h3 className="card-title">{sc.name}</h3>
                </div>
                {isRunningThis ? (
                  <span className="badge badge-green">Running</span>
                ) : isSelected ? (
                  <span className="badge badge-blue">Selected</span>
                ) : null}
              </div>

              <p style={{ fontSize: '13px', color: 'var(--text-secondary)', lineHeight: 1.5 }}>
                {sc.description}
              </p>

              <div style={{ fontSize: '12px', color: 'var(--text-muted)', display: 'flex', flexDirection: 'column', gap: '4px' }}>
                <div>
                  <strong style={{ color: 'var(--text-secondary)' }}>Condition:</strong> {sc.traffic_condition}
                </div>
                <div>
                  <strong style={{ color: 'var(--text-secondary)' }}>Expected impact:</strong> {sc.expected_impact}
                </div>
              </div>

              <div style={{ marginTop: 'auto', paddingTop: '6px' }}>
                <button
                  type="button"
                  className={isSelected ? 'btn btn-primary btn-sm' : 'btn btn-secondary btn-sm'}
                  style={{ width: '100%' }}
                  disabled={busy || isActive}
                  onClick={(e) => {
                    e.stopPropagation();
                    startScenario(sc.scenario_type);
                  }}
                >
                  <Play size={14} />
                  Start Simulation
                </button>
              </div>
            </div>
          );
        })}
      </section>

      {/* Scenario Configuration Panel */}
      <section className="card">
        <div className="card-header" style={{ marginBottom: '14px' }}>
          <div>
            <h3 className="card-title">Scenario Configuration: {selectedMeta.name}</h3>
            <p className="card-subtitle">Adjust options before starting the simulation.</p>
          </div>
          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => startScenario()}
              disabled={busy || isActive}
            >
              <Play size={14} /> Start
            </button>
            <button
              type="button"
              className="btn btn-warning btn-sm"
              onClick={handlePause}
              disabled={busy || !isRunning || !activeRunId}
            >
              <Pause size={14} /> Pause
            </button>
            <button
              type="button"
              className="btn btn-success btn-sm"
              onClick={handleResume}
              disabled={busy || !isPaused || !activeRunId}
            >
              <Play size={14} /> Resume
            </button>
            <button
              type="button"
              className="btn btn-danger btn-sm"
              onClick={handleStop}
              disabled={busy || !isActive}
            >
              <Square size={14} /> Stop
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={handleReset}
              disabled={busy}
            >
              <RotateCcw size={14} /> Reset
            </button>
          </div>
        </div>

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))',
            gap: '14px',
            alignItems: 'end',
          }}
        >
          <div className="form-field">
            <label className="form-label" htmlFor="sc-controller">Controller Type</label>
            <select
              id="sc-controller"
              className="form-select"
              value={strategy}
              onChange={(e) => setStrategy(e.target.value)}
              disabled={isActive || busy}
            >
              <option value="dqn">SmartFlow AI (DQN)</option>
              <option value="fixed_time">Fixed-Time</option>
            </select>
          </div>

          <div className="form-field">
            <label className="form-label" htmlFor="sc-demand">Traffic Volume</label>
            <select
              id="sc-demand"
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
            <label className="form-label" htmlFor="sc-duration">Duration (seconds)</label>
            <input
              id="sc-duration"
              type="number"
              min={60}
              max={7200}
              step={30}
              className="form-input"
              value={duration}
              onChange={(e) => setDuration(e.target.value)}
              disabled={isActive || busy}
            />
          </div>

          <div className="form-field">
            <label className="form-label" htmlFor="sc-severity">Severity Level</label>
            <select
              id="sc-severity"
              className="form-select"
              value={severity}
              onChange={(e) => setSeverity(e.target.value)}
              disabled={isActive || busy}
            >
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
            </select>
          </div>

          {selectedMeta.supports_target_lane && (
            <div className="form-field">
              <label className="form-label" htmlFor="sc-target">Affected Road / Lane</label>
              <select
                id="sc-target"
                className="form-select"
                value={affectedTarget}
                onChange={(e) => setAffectedTarget(e.target.value)}
                disabled={isActive || busy}
              >
                {LANE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>{opt.label}</option>
                ))}
              </select>
            </div>
          )}

          {selectedMeta.supports_incident && (
            <>
              <div className="form-field">
                <label className="form-label" htmlFor="sc-start-s">Start After (sec)</label>
                <input
                  id="sc-start-s"
                  type="number"
                  min={0}
                  max={3600}
                  className="form-input"
                  value={incidentStartS}
                  onChange={(e) => setIncidentStartS(e.target.value)}
                  disabled={isActive || busy}
                />
              </div>
              <div className="form-field">
                <label className="form-label" htmlFor="sc-dur-s">Incident Length (0 = manual)</label>
                <input
                  id="sc-dur-s"
                  type="number"
                  min={0}
                  max={3600}
                  className="form-input"
                  value={incidentDurationS}
                  onChange={(e) => setIncidentDurationS(e.target.value)}
                  disabled={isActive || busy}
                />
              </div>
            </>
          )}

          {selectedType === 'waterlogging' && (
            <label
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
                fontSize: '13px',
                color: 'var(--text-secondary)',
                paddingBottom: '9px',
              }}
            >
              <input
                type="checkbox"
                checked={partialClosure}
                onChange={(e) => setPartialClosure(e.target.checked)}
                disabled={isActive || busy}
              />
              Single lane only
            </label>
          )}
        </div>
      </section>

      {/* Live Scenario Status + Incident Controls */}
      <div className={bannerCls} role="status">
        <div className="alert-content" style={{ flexWrap: 'wrap' }}>
          <Info size={16} />
          <strong>{statusBannerText}</strong>
          {scenarioState?.affected_target_label && scenarioState.affected_target_label !== 'None' && (
            <span>&middot; Affected: {scenarioState.affected_target_label}</span>
          )}
          {scenarioState?.available_capacity_pct != null && (
            <span>&middot; Capacity: {Math.round(scenarioState.available_capacity_pct)}%</span>
          )}
          {isActive && (
            <span>&middot; Elapsed: {Math.floor(simTime / 60)}m {Math.round(simTime % 60)}s</span>
          )}
        </div>

        {canControlIncident && (
          <div style={{ display: 'flex', gap: '8px' }}>
            {!incidentActive ? (
              <button
                type="button"
                className="btn btn-warning btn-sm"
                onClick={handleActivateIncident}
                disabled={busy}
              >
                <ShieldAlert size={14} /> Activate Incident
              </button>
            ) : (
              <button
                type="button"
                className="btn btn-success btn-sm"
                onClick={handleClearIncident}
                disabled={busy}
              >
                <ShieldCheck size={14} /> Clear &amp; Restore Road
              </button>
            )}
          </div>
        )}
      </div>

      {/* Live SUMO Intersection + Scenario Metrics */}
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
          scenario={scenarioState}
        />

        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          <div className="card">
            <h3 className="card-title" style={{ marginBottom: '12px' }}>
              Live Scenario Metrics
            </h3>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '12px' }}>
              <div style={{ padding: '12px', background: 'var(--bg-page)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Vehicle Count</div>
                <div style={{ fontSize: '20px', fontWeight: 700, marginTop: '2px' }}>
                  {metrics.total_vehicles}
                </div>
              </div>
              <div style={{ padding: '12px', background: 'var(--bg-page)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Average Waiting Time</div>
                <div style={{ fontSize: '20px', fontWeight: 700, marginTop: '2px' }}>
                  {Number(metrics.avg_waiting_time).toFixed(1)} <span style={{ fontSize: '13px', fontWeight: 500, color: 'var(--text-muted)' }}>sec</span>
                </div>
              </div>
              <div style={{ padding: '12px', background: 'var(--bg-page)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Queue Length</div>
                <div style={{ fontSize: '20px', fontWeight: 700, marginTop: '2px' }}>
                  {Number(metrics.avg_queue_length).toFixed(1)} <span style={{ fontSize: '13px', fontWeight: 500, color: 'var(--text-muted)' }}>avg/lane</span>
                </div>
              </div>
              <div style={{ padding: '12px', background: 'var(--bg-page)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Traffic Signal</div>
                <div style={{ fontSize: '14px', fontWeight: 600, marginTop: '6px' }}>
                  N-S: {signals.ns.toUpperCase()} &middot; E-W: {signals.ew.toUpperCase()}
                </div>
              </div>
            </div>
          </div>

          <div className="card">
            <h3 className="card-title" style={{ marginBottom: '12px' }}>
              Road &amp; Incident Status
            </h3>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', fontSize: '13px', color: 'var(--text-secondary)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>Active Scenario</span>
                <strong style={{ color: 'var(--text-primary)' }}>{activeScenarioMeta.name}</strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>Affected Road / Lane</span>
                <strong style={{ color: 'var(--text-primary)' }}>
                  {scenarioState?.affected_target_label || 'None'}
                </strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>Incident Status</span>
                <strong style={{ color: incidentActive ? 'var(--danger-text)' : 'var(--success-text)', textTransform: 'capitalize' }}>
                  {scenarioState?.incident_status || 'inactive'}
                </strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>Available Capacity</span>
                <strong style={{ color: 'var(--text-primary)' }}>
                  {scenarioState?.available_capacity_pct != null
                    ? `${Math.round(scenarioState.available_capacity_pct)}%`
                    : '100%'}
                </strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>Traffic Density</span>
                <strong style={{ color: 'var(--text-primary)' }}>
                  {Number(metrics.traffic_density || 0).toFixed(2)} veh/lane-km
                </strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>Completed Vehicles</span>
                <strong style={{ color: 'var(--text-primary)' }}>{metrics.completed_trips}</strong>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
