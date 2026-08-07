'use strict';

/**
 * Thin HTTP client for the EvalOps API.
 *
 * Zero dependencies: uses the global fetch available in Node 18+, matching
 * the Python SDK's philosophy of minimal footprint.
 */

const DEFAULT_API_URL = 'http://localhost:8000';
// Phase 1 scoring is synchronous server-side in the old sense, but Phase 2's
// /trace now returns immediately -- this timeout is for the POST itself, not
// for scoring to finish (scoring happens later, in the background, on the
// server side via Celery). Generous mainly to tolerate slow networks.
const DEFAULT_TIMEOUT_MS = 10000;

class EvalOpsClient {
  /**
   * @param {object} [options]
   * @param {string} [options.baseUrl] - defaults to EVALOPS_API_URL env var, then localhost:8000
   * @param {number} [options.timeoutMs]
   * @param {boolean} [options.background] - fire-and-forget (default) vs await the request
   */
  constructor(options = {}) {
    this.baseUrl = (options.baseUrl || process.env.EVALOPS_API_URL || DEFAULT_API_URL).replace(/\/$/, '');
    this.timeoutMs = options.timeoutMs || DEFAULT_TIMEOUT_MS;
    this.background = options.background !== undefined ? options.background : true;
  }

  /**
   * Sends a trace payload to the EvalOps API. In background mode (default),
   * returns immediately without waiting for the network call -- errors are
   * caught and logged, never thrown into the caller, since instrumentation
   * should never be able to break the app it's instrumenting.
   * @param {object} payload
   * @returns {Promise<object|null>|void}
   */
  sendTrace(payload) {
    if (this.background) {
      // Deliberately not awaited or returned -- fire and forget. The
      // .catch() below still runs even though we don't wait for it.
      this._post(payload).catch((err) => {
        console.warn(`[evalops] Failed to send trace to ${this.baseUrl}: ${err.message}`);
      });
      return undefined;
    }
    return this._post(payload);
  }

  async _post(payload) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), this.timeoutMs);

    try {
      const response = await fetch(`${this.baseUrl}/trace`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}: ${await response.text()}`);
      }
      return await response.json();
    } finally {
      clearTimeout(timeout);
    }
  }
}

let _defaultClient = null;

function getDefaultClient() {
  if (_defaultClient === null) {
    _defaultClient = new EvalOpsClient();
  }
  return _defaultClient;
}

module.exports = { EvalOpsClient, getDefaultClient };