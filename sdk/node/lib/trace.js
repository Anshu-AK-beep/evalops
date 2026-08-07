'use strict';

const { getDefaultClient } = require('./client');

/**
 * Best-effort extraction of response text from common LLM client return
 * shapes (OpenAI/Groq-style objects, or plain strings). Mirrors the Python
 * SDK's _coerce_response_text.
 */
function coerceResponseText(value) {
  if (typeof value === 'string') return value;
  if (value && typeof value === 'object') {
    try {
      const choiceText = value.choices && value.choices[0] && value.choices[0].message && value.choices[0].message.content;
      if (typeof choiceText === 'string') return choiceText;
    } catch (_) { /* fall through */ }
    if (typeof value.content === 'string') return value.content;
    if (typeof value.text === 'string') return value.text;
  }
  return String(value);
}

/**
 * Wraps a function to capture and submit an EvalOps trace on every call.
 * Works on both sync and async (Promise-returning) functions.
 *
 * Unlike the Python SDK's @trace decorator (which guesses prompt/context from
 * parameter names via reflection), this uses explicit extractor functions --
 * more robust in JS, where parameter names aren't reliably introspectable
 * (especially after minification).
 *
 * @param {object} config
 * @param {string} config.project
 * @param {string} [config.model] - static model name; if omitted, tries result.model
 * @param {(args: any[]) => string} [config.promptFrom] - default: args[0]
 * @param {(args: any[]) => (string[]|undefined)} [config.contextFrom] - default: args[1] if array
 * @param {string} [config.sessionId]
 * @param {import('./client').EvalOpsClient} [config.client]
 * @param {Function} fn - the function to wrap
 * @returns {Function} wrapped function with the same call signature as fn
 *
 * Usage:
 *   const askLlm = trace({ project: 'my-rag-app' }, async (question, context) => {
 *     return await callLlm(question, context);
 *   });
 *   await askLlm('What is the notice period?', ['Section 8.2: 90 days.']);
 *
 *   // If your function's args don't match the default positions:
 *   const askLlm = trace({
 *     project: 'my-rag-app',
 *     promptFrom: (args) => args[0].userMessage,
 *     contextFrom: (args) => args[0].docsUsed,
 *   }, async ({ userMessage, docsUsed }) => { ... });
 */
function trace(config, fn) {
  const {
    project,
    model,
    promptFrom = (args) => args[0],
    contextFrom = (args) => (Array.isArray(args[1]) ? args[1] : undefined),
    sessionId,
    client,
  } = config;

  const evalOpsClient = client || getDefaultClient();

  function buildPayload(args, result, latencyMs) {
    let context = contextFrom(args);
    if (context !== undefined && !Array.isArray(context)) {
      context = [String(context)];
    }

    const resolvedModel = model || (result && result.model) || 'unknown';

    return {
      project,
      prompt: String(promptFrom(args) ?? ''),
      context,
      response: coerceResponseText(result),
      model: resolvedModel,
      session_id: sessionId,
      latency_ms: latencyMs,
    };
  }

  return function wrapped(...args) {
    const start = process.hrtime.bigint();
    const result = fn(...args);

    // Handle both sync return values and Promises transparently.
    if (result && typeof result.then === 'function') {
      return result.then((resolved) => {
        const latencyMs = Number((process.hrtime.bigint() - start) / 1000000n);
        evalOpsClient.sendTrace(buildPayload(args, resolved, latencyMs));
        return resolved;
      });
    }

    const latencyMs = Number((process.hrtime.bigint() - start) / 1000000n);
    evalOpsClient.sendTrace(buildPayload(args, result, latencyMs));
    return result;
  };
}

module.exports = { trace, coerceResponseText };