// DeliveryGuard AI Client Script
const SAMPLE_PRESETS = {
  baseline: {
    item_count: 1,
    order_price: 120,
    freight_value: 20,
    seller_count: 1,
    payment_value: 140,
    payment_installments: 1,
    purchase_month: 8,
    purchase_dayofweek: 2,
    purchase_hour: 14,
    purchase_is_weekend: 0,
    customer_state: "SP",
    customer_city: "sao paulo",
    seller_state: "SP",
    seller_city: "sao paulo",
    product_category_name: "beleza_saude",
    payment_type: "credit_card"
  },
  high_risk: {
    item_count: 3,
    order_price: 450,
    freight_value: 85,
    seller_count: 2,
    payment_value: 535,
    payment_installments: 6,
    purchase_month: 11,
    purchase_dayofweek: 4,
    purchase_hour: 22,
    purchase_is_weekend: 0,
    customer_state: "AM",
    customer_city: "manaus",
    seller_state: "SC",
    seller_city: "joinville",
    product_category_name: "moveis_decoracao",
    payment_type: "boleto"
  }
};

function loadPreset(presetKey) {
  const data = SAMPLE_PRESETS[presetKey];
  if (!data) return;
  for (const [key, val] of Object.entries(data)) {
    const el = document.getElementById(key);
    if (el) el.value = val;
  }
}

function clearForm() {
  document.getElementById("predict-form").reset();
}

async function checkHealth() {
  const dot = document.getElementById("api-status-dot");
  const text = document.getElementById("api-status-text");
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    if (res.ok && data.status === "ok") {
      dot.className = "status-dot active";
      text.textContent = "API Operational";
    } else {
      dot.className = "status-dot error";
      text.textContent = "API Issue";
    }
  } catch (err) {
    dot.className = "status-dot error";
    text.textContent = "API Offline";
  }
}

async function predict() {
  const keys = [
    'item_count', 'order_price', 'freight_value', 'seller_count',
    'payment_value', 'payment_installments', 'purchase_month',
    'purchase_dayofweek', 'purchase_hour', 'purchase_is_weekend',
    'customer_state', 'customer_city', 'seller_state', 'seller_city',
    'product_category_name', 'payment_type'
  ];

  const body = {};
  for (const k of keys) {
    const el = document.getElementById(k);
    if (!el) continue;
    if (['customer_state', 'customer_city', 'seller_state', 'seller_city', 'product_category_name', 'payment_type'].includes(k)) {
      body[k] = el.value.trim();
    } else {
      body[k] = Number(el.value);
    }
  }

  const resultContainer = document.getElementById("result-container");
  const btn = document.getElementById("btn-predict");
  btn.disabled = true;
  btn.innerHTML = "<span>Analyzing route & risk…</span>";

  try {
    const res = await fetch("/api/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
    const d = await res.json();

    if (!res.ok) {
      resultContainer.innerHTML = `
        <div class="disclaimer-callout" style="border-left-color: var(--crimson); color: var(--crimson);">
          <strong>Prediction Error:</strong> ${d.error || 'Invalid input or server error'}
        </div>
      `;
      return;
    }

    const riskLower = (d.risk_level || 'low').toLowerCase();
    const riskBadgeClass = `badge-${riskLower}`;
    const fillClass = `fill-${riskLower}`;
    const probPct = (d.delay_risk_probability * 100).toFixed(1);
    const thresholdPct = (d.threshold * 100).toFixed(1);

    const explanationHtml = (d.explanation && d.explanation.length)
      ? d.explanation.map(item => `<li>${item}</li>`).join('')
      : '<li>Standard operational risk assessed from order parameters.</li>';

    const factsHtml = (d.observed_order_facts && d.observed_order_facts.length)
      ? d.observed_order_facts.map(fact => `<li>${fact}</li>`).join('')
      : '<li>Standard route parameters captured.</li>';

    const actionsHtml = (d.suggested_actions && d.suggested_actions.length)
      ? d.suggested_actions.map(action => `<li>${action}</li>`).join('')
      : '<li>Standard dispatch scheduling applies.</li>';

    resultContainer.innerHTML = `
      <div class="risk-summary-box risk-${riskLower}">
        <div class="risk-badge-row">
          <span class="risk-badge ${riskBadgeClass}">
            ${d.risk_level} RISK
          </span>
          <span style="font-size: 0.85rem; font-weight: 600; color: var(--text-secondary);">
            Threshold: ${d.threshold}
          </span>
        </div>

        <div class="prob-meter-wrapper">
          <div class="prob-meter-labels">
            <span>Predicted Delay Probability</span>
            <span style="font-size: 1.1rem; font-weight: 800;">${probPct}%</span>
          </div>
          <div class="prob-meter-bar">
            <div class="threshold-marker" style="left: ${thresholdPct}%;" title="Decision Threshold: ${thresholdPct}%"></div>
            <div class="prob-meter-fill ${fillClass}" style="width: ${Math.min(probPct, 100)}%;"></div>
          </div>
          <div class="threshold-label">
            <span>0%</span>
            <span>Decision Cutoff: ${thresholdPct}%</span>
            <span>100%</span>
          </div>
        </div>
      </div>

      <div class="disclaimer-callout">
        <strong>EXPERIMENTAL estimate — not a guaranteed delay</strong>. Prediction represents early delay risk calculated from baseline model probabilities.
      </div>

      <div class="detail-section">
        <div class="detail-title">Model Risk Assessment</div>
        <ul class="detail-list">
          ${explanationHtml}
        </ul>
      </div>

      <div class="detail-section">
        <div class="detail-title">Observed Order-Time Inputs</div>
        <ul class="detail-list">
          ${factsHtml}
        </ul>
      </div>

      <div class="detail-section">
        <div class="detail-title">Suggested Operational Checks</div>
        <ul class="detail-list">
          ${actionsHtml}
        </ul>
      </div>
    `;
  } catch (err) {
    resultContainer.innerHTML = `
      <div class="disclaimer-callout" style="border-left-color: var(--crimson); color: var(--crimson);">
        <strong>Connection Error:</strong> Could not reach prediction API at /api/predict.
      </div>
    `;
  } finally {
    btn.disabled = false;
    btn.innerHTML = "Estimate delay risk";
  }
}

async function loadMetrics() {
  const metricsEl = document.getElementById("baseline-metrics");
  const chronoEl = document.getElementById("chrono-metrics");

  try {
    const res = await fetch("/api/metrics");
    const m = await res.json();
    if (res.ok) {
      metricsEl.innerHTML = `
        <div class="metrics-values">
          <div class="metric-box">
            <div class="metric-box-label">Rows Used</div>
            <div class="metric-box-value">${Number(m.rows_used || 0).toLocaleString()}</div>
          </div>
          <div class="metric-box">
            <div class="metric-box-label">Late Rate</div>
            <div class="metric-box-value">${((m.late_rate || 0) * 100).toFixed(1)}%</div>
          </div>
          <div class="metric-box">
            <div class="metric-box-label">Threshold</div>
            <div class="metric-box-value">${m.threshold}</div>
          </div>
          <div class="metric-box">
            <div class="metric-box-label">Precision</div>
            <div class="metric-box-value">${Number(m.precision || 0).toFixed(3)}</div>
          </div>
          <div class="metric-box">
            <div class="metric-box-label">Recall</div>
            <div class="metric-box-value">${Number(m.recall || 0).toFixed(3)}</div>
          </div>
          <div class="metric-box">
            <div class="metric-box-label">F1-Score</div>
            <div class="metric-box-value">${Number(m.f1 || 0).toFixed(3)}</div>
          </div>
          <div class="metric-box">
            <div class="metric-box-label">ROC-AUC</div>
            <div class="metric-box-value">${Number(m.roc_auc || 0).toFixed(3)}</div>
          </div>
          <div class="metric-box">
            <div class="metric-box-label">PR-AUC</div>
            <div class="metric-box-value">${Number(m.pr_auc || 0).toFixed(3)}</div>
          </div>
        </div>
        <div class="metric-note">${m.note || 'Random holdout numbers are optimistic due to shared temporal context.'}</div>
      `;
    }
  } catch (err) {
    metricsEl.innerHTML = `<p class="metric-note">Unable to load metrics from /api/metrics.</p>`;
  }

  try {
    const res = await fetch("/api/comparison");
    const c = await res.json();
    if (res.ok) {
      const t = c.chronological_split_new_model || {};
      const k = t.test_at_chosen_threshold || {};
      const rk = t.test_ranking || {};
      const chosenThresh = (t.threshold_selection && t.threshold_selection.chosen_threshold) || 'n/a';

      chronoEl.innerHTML = `
        <div class="metrics-values">
          <div class="metric-box">
            <div class="metric-box-label">Test Late Rate</div>
            <div class="metric-box-value">${((t.test_late_rate || 0) * 100).toFixed(1)}%</div>
          </div>
          <div class="metric-box">
            <div class="metric-box-label">Val Threshold</div>
            <div class="metric-box-value">${chosenThresh}</div>
          </div>
          <div class="metric-box">
            <div class="metric-box-label">Forward Precision</div>
            <div class="metric-box-value">${Number(k.precision || 0).toFixed(3)}</div>
          </div>
          <div class="metric-box">
            <div class="metric-box-label">Forward Recall</div>
            <div class="metric-box-value">${Number(k.recall || 0).toFixed(3)}</div>
          </div>
          <div class="metric-box">
            <div class="metric-box-label">Forward F1</div>
            <div class="metric-box-value">${Number(k.f1 || 0).toFixed(3)}</div>
          </div>
          <div class="metric-box">
            <div class="metric-box-label">Forward PR-AUC</div>
            <div class="metric-box-value">${Number(rk.pr_auc || 0).toFixed(3)}</div>
          </div>
        </div>
        <div class="metric-note" style="color: var(--amber); font-weight: 500;">
          Noticeable drop in forward performance. Real logistics shifts confirm that random-split metrics are overly optimistic.
        </div>
      `;
    }
  } catch (err) {
    chronoEl.innerHTML = `<p class="metric-note">Run <code>python run_all.py compare</code> to produce chronological validation report.</p>`;
  }
}

// Initialise on load
document.addEventListener("DOMContentLoaded", () => {
  checkHealth();
  loadMetrics();
});
