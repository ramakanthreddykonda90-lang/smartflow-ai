/**
 * SmartFlow AI API Client
 * Single consistent client communicating with the Spring Boot backend (/api/*).
 * Never returns fabricated/mock data and never swallows request failures.
 */

function normalizeBackendBase(raw) {
  let trimmed = (raw || '').trim().replace(/\/+$/, '');
  if (!trimmed) {
    return import.meta.env.DEV ? 'http://localhost:8080/api' : '/api';
  }
  if (!trimmed.startsWith('http://') && !trimmed.startsWith('https://') && !trimmed.startsWith('/')) {
    const scheme = trimmed.startsWith('localhost') || trimmed.startsWith('127.') ? 'http://' : 'https://';
    trimmed = `${scheme}${trimmed}`;
  }
  return trimmed.endsWith('/api') ? trimmed : `${trimmed}/api`;
}

const RAW_BACKEND_BASE =
  import.meta.env.VITE_API_BASE_URL ||
  import.meta.env.VITE_API_URL ||
  '';
const BACKEND_BASE = normalizeBackendBase(RAW_BACKEND_BASE);

const RAW_AI_BASE = (
  import.meta.env.VITE_AI_BASE_URL ||
  import.meta.env.VITE_AI_URL ||
  (import.meta.env.DEV ? 'http://localhost:8000' : '')
).trim().replace(/\/+$/, '');
const AI_SERVICE_BASE = RAW_AI_BASE;

async function parseErrorMessage(res) {
  let text = '';
  try {
    text = await res.text();
  } catch {
    return `HTTP ${res.status} ${res.statusText}`;
  }
  if (!text) {
    return `HTTP ${res.status} ${res.statusText}`;
  }
  try {
    const json = JSON.parse(text);
    if (json.detail) return String(json.detail);
    if (json.errors && typeof json.errors === 'object') {
      return Object.entries(json.errors)
        .map(([k, v]) => `${k}: ${v}`)
        .join('; ');
    }
    if (json.title) return String(json.title);
    if (json.message) return String(json.message);
  } catch {
    // Plain text response
  }
  return text;
}

class SmartFlowApi {
  constructor() {
    this.backendUrl = BACKEND_BASE;
    this.aiUrl = AI_SERVICE_BASE;
  }

  async fetchWithTimeout(url, options = {}, timeoutMs = 8000) {
    const controller = new AbortController();
    const id = setTimeout(() => controller.abort(), timeoutMs);
    try {
      return await fetch(url, { ...options, signal: controller.signal });
    } catch (err) {
      if (err?.name === 'AbortError') {
        throw new Error(`Request timed out after ${Math.round(timeoutMs / 1000)}s`);
      }
      throw err;
    } finally {
      clearTimeout(id);
    }
  }

  async requestJson(url, options = {}, timeoutMs = 25000) {
    const res = await this.fetchWithTimeout(url, options, timeoutMs);
    if (!res.ok) {
      const msg = await parseErrorMessage(res);
      const err = new Error(msg);
      err.status = res.status;
      throw err;
    }
    const contentType = res.headers.get('content-type') || '';
    if (res.status === 204) {
      return null;
    }
    if (!contentType.includes('application/json')) {
      if (contentType.includes('text/html')) {
        throw new Error('Backend API URL is misconfigured (received HTML instead of JSON). Check VITE_API_BASE_URL.');
      }
      return null;
    }
    return await res.json();
  }

  // ─── Health & System ───────────────────────────────────────────
  async getBackendHealth() {
    return await this.requestJson(`${this.backendUrl}/health`, {}, 30000);
  }

  async getAiServiceHealth() {
    if (this.aiUrl) {
      return await this.requestJson(`${this.aiUrl}/health`, {}, 30000);
    }
    const sys = await this.getSystemStatus();
    return sys?.aiService || { status: 'unavailable' };
  }

  async getSystemStatus() {
    return await this.requestJson(`${this.backendUrl}/system/status`, {}, 30000);
  }

  // ─── Dashboard ─────────────────────────────────────────────────
  async getDashboardSummary() {
    return await this.requestJson(`${this.backendUrl}/dashboard/summary`, {}, 30000);
  }

  // ─── Simulations ───────────────────────────────────────────────
  async getSimulations() {
    return await this.requestJson(`${this.backendUrl}/simulations`, {}, 25000);
  }

  async startSimulation(params) {
    return await this.requestJson(
      `${this.backendUrl}/simulations`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(params),
      },
      45000
    );
  }

  async pauseSimulation(id) {
    return await this.requestJson(`${this.backendUrl}/simulations/${id}/pause`, {
      method: 'POST',
    }, 20000);
  }

  async resumeSimulation(id) {
    return await this.requestJson(`${this.backendUrl}/simulations/${id}/resume`, {
      method: 'POST',
    }, 20000);
  }

  async stopSimulation(id) {
    return await this.requestJson(
      `${this.backendUrl}/simulations/${id}/stop`,
      { method: 'POST' },
      45000
    );
  }

  async resetSimulation(id) {
    const path = id ? `/simulations/${id}/reset` : '/simulations/reset';
    return await this.requestJson(`${this.backendUrl}${path}`, { method: 'POST' }, 20000);
  }

  async getSimulationMetrics(id) {
    return await this.requestJson(`${this.backendUrl}/simulations/${id}/metrics`, {}, 15000);
  }

  async getSimulationMetricHistory(id) {
    return await this.requestJson(`${this.backendUrl}/simulations/${id}/metrics/history`, {}, 20000);
  }

  async getSimulationStatus() {
    return await this.requestJson(`${this.backendUrl}/simulations/status`, {}, 25000);
  }

  // ─── Experiments ───────────────────────────────────────────────
  async getExperiments() {
    return await this.requestJson(`${this.backendUrl}/experiments`, {}, 25000);
  }

  async getExperiment(id) {
    return await this.requestJson(`${this.backendUrl}/experiments/${id}`, {}, 20000);
  }

  async getExperimentMetrics(id) {
    return await this.requestJson(`${this.backendUrl}/experiments/${id}/metrics`, {}, 20000);
  }

  async getExperimentIncidents(id) {
    return await this.requestJson(`${this.backendUrl}/experiments/${id}/incidents`, {}, 20000);
  }

  // ─── Traffic Scenarios & Incidents ─────────────────────────────
  async getScenarios() {
    return await this.requestJson(`${this.backendUrl}/scenarios`, {}, 25000);
  }

  async getScenarioHistory() {
    return await this.requestJson(`${this.backendUrl}/scenarios/history`, {}, 25000);
  }

  async getIncidents() {
    return await this.requestJson(`${this.backendUrl}/incidents`, {}, 25000);
  }

  async activateIncident(id) {
    return await this.requestJson(`${this.backendUrl}/simulations/${id}/incident/activate`, {
      method: 'POST',
    }, 20000);
  }

  async clearIncident(id) {
    return await this.requestJson(`${this.backendUrl}/simulations/${id}/incident/clear`, {
      method: 'POST',
    }, 20000);
  }

  async compareExperiments(baselineId, aiId) {
    const qs = new URLSearchParams({
      baselineId: String(baselineId),
      aiId: String(aiId),
    });
    return await this.requestJson(`${this.backendUrl}/experiments/compare?${qs.toString()}`, {}, 25000);
  }

  // ─── AI Training & Evaluation ──────────────────────────────────
  async getAiTrainingStatus() {
    return await this.requestJson(`${this.backendUrl}/ai/status`, {}, 25000);
  }

  async getAiTrainingHistory() {
    return await this.requestJson(`${this.backendUrl}/ai/training-history`, {}, 25000);
  }

  async startTraining(params) {
    return await this.requestJson(
      `${this.backendUrl}/ai/train`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(params),
      },
      15000
    );
  }

  async stopTraining() {
    return await this.requestJson(
      `${this.backendUrl}/ai/stop-training`,
      { method: 'POST' },
      15000
    );
  }

  async evaluateModel({ mode = 'dqn', demand = 'medium', maxSteps = 300, seed = 42 } = {}) {
    const qs = new URLSearchParams({
      mode,
      demand,
      maxSteps: String(maxSteps),
      seed: String(seed),
    });
    return await this.requestJson(
      `${this.backendUrl}/ai/evaluate?${qs.toString()}`,
      { method: 'POST' },
      120000
    );
  }
}

export const api = new SmartFlowApi();
export default api;
