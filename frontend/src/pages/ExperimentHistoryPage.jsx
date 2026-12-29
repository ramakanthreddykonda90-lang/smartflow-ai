import React, { useState, useEffect, useCallback } from 'react';
import {
  Search,
  Eye,
  X,
  Download,
  AlertTriangle,
  RefreshCw,
} from 'lucide-react';
import api from '../api/client';

function csvCell(val) {
  const s = val == null ? '' : String(val);
  if (/[",\n\r]/.test(s)) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

function getStatusBadgeClass(status) {
  switch ((status || '').toLowerCase()) {
    case 'completed':
      return 'badge badge-green';
    case 'running':
      return 'badge badge-blue';
    case 'paused':
      return 'badge badge-yellow';
    case 'error':
      return 'badge badge-red';
    default:
      return 'badge badge-gray';
  }
}

const SCENARIO_NAMES = {
  normal: 'Normal',
  accident: 'Accident',
  heavy_rain: 'Heavy Rain',
  waterlogging: 'Waterlogging',
  peak_hour: 'Peak-Hour',
  road_construction: 'Construction',
};

export default function ExperimentHistoryPage() {
  const [experiments, setExperiments] = useState([]);
  const [filterStrategy, setFilterStrategy] = useState('all');
  const [filterDemand, setFilterDemand] = useState('all');
  const [sortBy, setSortBy] = useState('id_desc');
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedRun, setSelectedRun] = useState(null);
  const [selectedMetrics, setSelectedMetrics] = useState([]);
  const [selectedIncidents, setSelectedIncidents] = useState([]);
  const [metricsLoading, setMetricsLoading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState(null);

  const openRunDetails = async (run) => {
    setSelectedRun(run);
    setSelectedMetrics([]);
    setSelectedIncidents([]);
    setMetricsLoading(true);
    try {
      const [mRes, iRes] = await Promise.allSettled([
        api.getExperimentMetrics(run.id),
        api.getExperimentIncidents(run.id),
      ]);
      setSelectedMetrics(mRes.status === 'fulfilled' && Array.isArray(mRes.value) ? mRes.value : []);
      setSelectedIncidents(iRes.status === 'fulfilled' && Array.isArray(iRes.value) ? iRes.value : []);
    } catch {
      setSelectedMetrics([]);
      setSelectedIncidents([]);
    } finally {
      setMetricsLoading(false);
    }
  };

  const loadData = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const data = await api.getExperiments();
      setExperiments(Array.isArray(data) ? data : []);
    } catch (err) {
      setErrorMsg(`Could not load experiments: ${err.message}`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const filtered = experiments
    .filter((e) => {
      const matchesStrat = filterStrategy === 'all' || e.strategy === filterStrategy;
      const matchesDem = filterDemand === 'all' || e.demand === filterDemand;
      const term = searchTerm.trim().toLowerCase();
      const label = e.strategy === 'dqn' ? 'smartflow ai dqn' : 'fixed-time';
      const matchesSearch =
        !term ||
        String(e.id).includes(term) ||
        label.includes(term) ||
        (e.demand && e.demand.toLowerCase().includes(term)) ||
        (e.status && e.status.toLowerCase().includes(term));
      return matchesStrat && matchesDem && matchesSearch;
    })
    .sort((a, b) => {
      switch (sortBy) {
        case 'id_asc':
          return (a.id ?? 0) - (b.id ?? 0);
        case 'wait_asc':
          return (a.avgWaitingTime ?? Infinity) - (b.avgWaitingTime ?? Infinity);
        case 'wait_desc':
          return (b.avgWaitingTime ?? -Infinity) - (a.avgWaitingTime ?? -Infinity);
        case 'queue_asc':
          return (a.avgQueueLength ?? Infinity) - (b.avgQueueLength ?? Infinity);
        case 'throughput_desc':
          return (b.throughputVph ?? -Infinity) - (a.throughputVph ?? -Infinity);
        case 'id_desc':
        default:
          return (b.id ?? 0) - (a.id ?? 0);
      }
    });

  const exportCSV = () => {
    const headers = [
      'ID', 'Controller', 'Mode', 'TrafficLevel', 'DurationSeconds', 'Seed',
      'Status', 'CompletedTrips', 'AvgWaitingTime', 'AvgQueueLength',
      'AvgTravelTime', 'ThroughputVph', 'TotalWaitingTime', 'TotalReward', 'CreatedAt',
    ];
    const rows = filtered.map((e) =>
      [
        e.id, e.strategy, e.controllerMode, e.demand, e.durationSeconds, e.seed,
        e.status, e.completedTrips, e.avgWaitingTime, e.avgQueueLength,
        e.avgTravelTime, e.throughputVph, e.totalWaitingTime, e.totalReward, e.createdAt,
      ]
        .map(csvCell)
        .join(',')
    );
    const blob = new Blob([[headers.join(','), ...rows].join('\n')], {
      type: 'text/csv;charset=utf-8;',
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', `smartflow_experiments_${Date.now()}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  const formatDate = (iso) => {
    if (!iso) return '—';
    try {
      return new Date(iso).toLocaleDateString(undefined, {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
      });
    } catch {
      return '—';
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {errorMsg && (
        <div className="alert alert-error">
          <div className="alert-content">
            <AlertTriangle size={16} />
            <span>{errorMsg}</span>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={loadData}>
            Retry
          </button>
        </div>
      )}

      {/* Search & Filter Card */}
      <section className="card">
        <div className="card-header" style={{ marginBottom: '14px' }}>
          <div>
            <h2 className="card-title" style={{ fontSize: '18px' }}>
              Previous Experiments
            </h2>
            <p className="card-subtitle">
              A record of every simulation saved by SmartFlow AI.
            </p>
          </div>
          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
            <button type="button" className="btn btn-secondary btn-sm" onClick={loadData}>
              <RefreshCw size={14} />
              Refresh
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={exportCSV}
              disabled={filtered.length === 0}
            >
              <Download size={14} />
              Export CSV
            </button>
          </div>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '12px', alignItems: 'center' }}>
          <div style={{ position: 'relative', flex: '1 1 220px', maxWidth: '300px' }}>
            <Search
              size={15}
              style={{
                position: 'absolute',
                left: '10px',
                top: '50%',
                transform: 'translateY(-50%)',
                color: 'var(--text-muted)',
              }}
            />
            <input
              type="text"
              className="form-input"
              placeholder="Search by ID, controller, or status"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              style={{ width: '100%', paddingLeft: '32px' }}
              aria-label="Search experiments"
            />
          </div>

          <select
            className="form-select"
            value={filterStrategy}
            onChange={(e) => setFilterStrategy(e.target.value)}
            aria-label="Filter by controller type"
          >
            <option value="all">All controllers</option>
            <option value="dqn">SmartFlow AI</option>
            <option value="fixed_time">Fixed-Time</option>
          </select>

          <select
            className="form-select"
            value={filterDemand}
            onChange={(e) => setFilterDemand(e.target.value)}
            aria-label="Filter by traffic level"
          >
            <option value="all">All traffic levels</option>
            <option value="low">Low traffic</option>
            <option value="medium">Medium traffic</option>
            <option value="high">High traffic</option>
          </select>

          <select
            className="form-select"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            aria-label="Sort experiments"
          >
            <option value="id_desc">Newest first</option>
            <option value="id_asc">Oldest first</option>
            <option value="wait_asc">Lowest wait time</option>
            <option value="wait_desc">Highest wait time</option>
            <option value="queue_asc">Lowest queue length</option>
            <option value="throughput_desc">Highest throughput</option>
          </select>
        </div>
      </section>

      {/* Experiments Table */}
      <section className="card" style={{ padding: 0, overflow: 'hidden' }}>
        {loading ? (
          <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-muted)' }}>
            Loading experiments...
          </div>
        ) : filtered.length === 0 ? (
          <div style={{ padding: '40px 24px', textAlign: 'center', color: 'var(--text-muted)' }}>
            {experiments.length === 0
              ? 'No experiments recorded yet. Run a simulation to see results here.'
              : 'No experiments match your current filters.'}
          </div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Experiment ID</th>
                  <th>Scenario</th>
                  <th>Controller Type</th>
                  <th>Date</th>
                  <th>Average Waiting Time</th>
                  <th>Average Queue Length</th>
                  <th>Throughput</th>
                  <th>Status</th>
                  <th style={{ textAlign: 'right' }}>Details</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((run) => {
                  const isAi = run.strategy === 'dqn';
                  const scKey = (run.scenarioType || 'normal').toLowerCase();
                  const statusLabel = run.status
                    ? run.status.charAt(0).toUpperCase() + run.status.slice(1)
                    : 'Unknown';

                  return (
                    <tr key={run.id}>
                      <td style={{ fontWeight: 600 }}>#{run.id}</td>
                      <td>
                        <span className="badge badge-gray">
                          {SCENARIO_NAMES[scKey] || scKey}
                        </span>
                      </td>
                      <td>
                        <span className={`badge ${isAi ? 'badge-blue' : 'badge-gray'}`}>
                          {isAi ? 'SmartFlow AI' : 'Fixed-Time'}
                        </span>
                      </td>
                      <td style={{ color: 'var(--text-secondary)', whiteSpace: 'nowrap' }}>
                        {formatDate(run.createdAt)}
                      </td>
                      <td>
                        {run.avgWaitingTime != null ? `${Number(run.avgWaitingTime).toFixed(1)} sec` : 'N/A'}
                      </td>
                      <td>
                        {run.avgQueueLength != null ? `${Number(run.avgQueueLength).toFixed(1)} veh` : 'N/A'}
                      </td>
                      <td>
                        {run.throughputVph != null ? `${Math.round(Number(run.throughputVph))} veh/hr` : 'N/A'}
                      </td>
                      <td>
                        <span className={getStatusBadgeClass(run.status)}>{statusLabel}</span>
                      </td>
                      <td style={{ textAlign: 'right' }}>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => openRunDetails(run)}
                        >
                          <Eye size={14} />
                          View
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Details Modal */}
      {selectedRun && (
        <div
          className="modal-backdrop"
          onClick={(e) => {
            if (e.target === e.currentTarget) setSelectedRun(null);
          }}
        >
          <div className="modal-card" role="dialog" aria-modal="true" aria-labelledby="exp-modal-title">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '18px' }}>
              <div>
                <h3 id="exp-modal-title" style={{ fontSize: '18px', fontWeight: 700, color: 'var(--text-primary)' }}>
                  Experiment #{selectedRun.id}
                </h3>
                <p style={{ fontSize: '13px', color: 'var(--text-muted)', marginTop: '2px' }}>
                  {selectedRun.strategy === 'dqn' ? 'SmartFlow AI' : 'Fixed-Time'} &middot;{' '}
                  {selectedRun.createdAt ? new Date(selectedRun.createdAt).toLocaleString() : '—'}
                </p>
              </div>
              <button
                type="button"
                className="icon-btn"
                onClick={() => setSelectedRun(null)}
                aria-label="Close details"
              >
                <X size={20} />
              </button>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '12px', marginBottom: '18px' }}>
              <div style={{ padding: '12px', background: 'var(--bg-page)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Average Waiting Time</div>
                <div style={{ fontSize: '18px', fontWeight: 700, marginTop: '2px' }}>
                  {selectedRun.avgWaitingTime != null ? `${Number(selectedRun.avgWaitingTime).toFixed(1)} sec` : 'N/A'}
                </div>
              </div>
              <div style={{ padding: '12px', background: 'var(--bg-page)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Average Queue Length</div>
                <div style={{ fontSize: '18px', fontWeight: 700, marginTop: '2px' }}>
                  {selectedRun.avgQueueLength != null ? `${Number(selectedRun.avgQueueLength).toFixed(1)} veh` : 'N/A'}
                </div>
              </div>
              <div style={{ padding: '12px', background: 'var(--bg-page)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Average Travel Time</div>
                <div style={{ fontSize: '18px', fontWeight: 700, marginTop: '2px' }}>
                  {selectedRun.avgTravelTime != null ? `${Number(selectedRun.avgTravelTime).toFixed(1)} sec` : 'N/A'}
                </div>
              </div>
              <div style={{ padding: '12px', background: 'var(--bg-page)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Throughput</div>
                <div style={{ fontSize: '18px', fontWeight: 700, marginTop: '2px' }}>
                  {selectedRun.throughputVph != null ? `${Math.round(Number(selectedRun.throughputVph))} veh/hr` : 'N/A'}
                </div>
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', fontSize: '13px', color: 'var(--text-secondary)', marginBottom: '20px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>Status</span>
                <strong style={{ color: 'var(--text-primary)', textTransform: 'capitalize' }}>{selectedRun.status}</strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>Traffic Level</span>
                <strong style={{ color: 'var(--text-primary)', textTransform: 'capitalize' }}>{selectedRun.demand || '—'}</strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>Duration</span>
                <strong style={{ color: 'var(--text-primary)' }}>
                  {selectedRun.durationSeconds != null ? `${selectedRun.durationSeconds} sec` : '—'}
                </strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>Vehicles Completed</span>
                <strong style={{ color: 'var(--text-primary)' }}>{selectedRun.completedTrips ?? 'N/A'}</strong>
              </div>
              {selectedRun.trafficDensity != null && (
                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span>Average Traffic Density</span>
                  <strong style={{ color: 'var(--text-primary)' }}>
                    {Number(selectedRun.trafficDensity).toFixed(2)} veh/lane-km
                  </strong>
                </div>
              )}
              {selectedRun.errorMessage && (
                <div className="alert alert-error" style={{ marginTop: '6px' }}>
                  {selectedRun.errorMessage}
                </div>
              )}
            </div>

            {selectedIncidents.length > 0 && (
              <div style={{ marginBottom: '16px', padding: '12px', borderRadius: '8px', border: '1px solid var(--border)', background: 'var(--bg-page)', fontSize: '12px' }}>
                <div style={{ fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '6px' }}>
                  Recorded Incident Details
                </div>
                {selectedIncidents.map((inc) => (
                  <div key={inc.id} style={{ display: 'flex', justifyContent: 'space-between', gap: '8px', color: 'var(--text-secondary)' }}>
                    <span>
                      {SCENARIO_NAMES[inc.incidentType] || inc.incidentType}
                      {inc.affectedTarget ? ` (${inc.affectedTarget})` : ''}
                      {inc.severity ? ` · ${inc.severity}` : ''}
                    </span>
                    <strong style={{ textTransform: 'capitalize', color: 'var(--text-primary)' }}>
                      {inc.incidentStatus}
                    </strong>
                  </div>
                ))}
              </div>
            )}

            {/* Saved Historical Time-Series Metrics Chart */}
            <div style={{ marginBottom: '20px', padding: '12px', borderRadius: '8px', border: '1px solid var(--border)', background: 'var(--bg-page)' }}>
              <div style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '8px' }}>
                Saved Wait Time History ({selectedMetrics.length} snapshot{selectedMetrics.length === 1 ? '' : 's'})
              </div>
              {metricsLoading ? (
                <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Loading saved metrics...</div>
              ) : selectedMetrics.length < 2 ? (
                <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                  No multi-point time-series metrics saved for this experiment yet.
                </div>
              ) : (
                (() => {
                  const vals = selectedMetrics.map((m) => Number(m.averageWaitingTime ?? 0));
                  const maxV = Math.max(...vals, 1);
                  const pathD = selectedMetrics
                    .map((m, idx) => {
                      const x = 10 + (idx / (selectedMetrics.length - 1)) * 420;
                      const y = 78 - ((Number(m.averageWaitingTime ?? 0) / maxV) * 64);
                      return `${idx === 0 ? 'M' : 'L'} ${x} ${y}`;
                    })
                    .join(' ');
                  return (
                    <>
                      <svg width="100%" height="90" viewBox="0 0 440 90" preserveAspectRatio="none">
                        <line x1="10" y1="14" x2="430" y2="14" stroke="#e2e8f0" strokeDasharray="3 3" />
                        <line x1="10" y1="46" x2="430" y2="46" stroke="#e2e8f0" strokeDasharray="3 3" />
                        <line x1="10" y1="78" x2="430" y2="78" stroke="#e2e8f0" strokeDasharray="3 3" />
                        <path d={pathD} fill="none" stroke="#2563eb" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
                      </svg>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px', color: 'var(--text-muted)' }}>
                        <span>{Math.round(selectedMetrics[0].simulationTimestamp)}s</span>
                        <span>Peak: {maxV.toFixed(1)}s</span>
                        <span>{Math.round(selectedMetrics[selectedMetrics.length - 1].simulationTimestamp)}s</span>
                      </div>
                    </>
                  );
                })()
              )}
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
              <button type="button" className="btn btn-primary" onClick={() => setSelectedRun(null)}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
