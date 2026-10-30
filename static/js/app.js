// DeliveryGuard AI - Client Controller Script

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

// Tab Switching
function switchTab(tabId) {
  document.querySelectorAll(".nav-tab-btn").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.tab === tabId);
  });
  document.querySelectorAll(".tab-content").forEach(sec => {
    sec.classList.toggle("active", sec.id === tabId);
  });
  // Lazy load tab data
  if (tabId === "tab-analytics") loadAnalytics();
  if (tabId === "tab-model") loadModelEvaluation();
  if (tabId === "tab-recommendations") loadRecommendations();
  if (tabId === "tab-overview") loadOverview();
}

// Preset Loader
function loadPreset(key) {
  const data = SAMPLE_PRESETS[key];
  if (!data) return;
  for (const [id, val] of Object.entries(data)) {
    const el = document.getElementById(id);
    if (el) el.value = val;
  }
}

function clearForm() {
  document.getElementById("predict-form").reset();
}

// API Health Check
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
      text.textContent = "API Error";
    }
  } catch (err) {
    dot.className = "status-dot error";
    text.textContent = "API Offline";
  }
}

// Overview Loader
async function loadOverview() {
  const container = document.getElementById("overview-metrics-target");
  if (!container) return;
  try {
    const res = await fetch("/api/analytics/overview");
    const data = await res.json();
    if (!res.ok) throw new Error("Could not load overview");

    const tgt = data.target_definition || {};
    const exc = data.exclusion_reasons || {};
    const ratePct = ((tgt.overall_late_rate || 0.0811) * 100).toFixed(1);

    container.innerHTML = `
      <div class="hero-stats-row">
        <div class="hero-stat-card">
          <div class="label">Total Raw Orders</div>
          <div class="val">${(data.total_orders_in_raw_dataset || 99441).toLocaleString()}</div>
          <div class="sub">Olist Public Dataset</div>
        </div>
        <div class="hero-stat-card">
          <div class="label">Eligible Orders Analysed</div>
          <div class="val">${(data.total_eligible_analyzed || 96470).toLocaleString()}</div>
          <div class="sub">Delivered & verified dates</div>
        </div>
        <div class="hero-stat-card">
          <div class="label">Overall Late Rate</div>
          <div class="val" style="color: var(--burnt-orange);">${ratePct}%</div>
          <div class="sub">95% Wilson CI: [8.0%, 8.3%]</div>
        </div>
        <div class="hero-stat-card">
          <div class="label">On-Time Deliveries</div>
          <div class="val" style="color: var(--teal);">${(tgt.on_time_count || 88644).toLocaleString()}</div>
          <div class="sub">${(100 - parseFloat(ratePct)).toFixed(1)}% of eligible</div>
        </div>
        <div class="hero-stat-card">
          <div class="label">Late Deliveries</div>
          <div class="val" style="color: var(--burnt-orange);">${(tgt.late_count || 7826).toLocaleString()}</div>
          <div class="sub">Actual > Estimated Date</div>
        </div>
        <div class="hero-stat-card">
          <div class="label">Excluded Orders</div>
          <div class="val">${(data.total_excluded || 2971).toLocaleString()}</div>
          <div class="sub">${exc.non_delivered_orders || 2965} non-delivered / missing</div>
        </div>
      </div>
    `;
  } catch (err) {
    container.innerHTML = `<p class="card-desc">Unable to load live overview metrics.</p>`;
  }
}

// Delay Analytics Loader
let cachedCategories = [];
let cachedFactors = [];

async function loadAnalytics() {
  await Promise.all([
    loadCategoriesAnalytics(),
    loadRegionAnalytics(),
    loadShippingAnalytics(),
    loadFactorRankings()
  ]);
}

async function loadCategoriesAnalytics() {
  const target = document.getElementById("category-table-target");
  if (!target) return;
  target.innerHTML = `<tr><td colspan="8" style="text-align:center; padding: 2rem;">Loading verified category delay analysis…</td></tr>`;

  try {
    const res = await fetch("/api/analytics/by-category?min_n=100&sort_by=late_rate");
    const json = await res.json();
    cachedCategories = json.categories || [];
    renderCategoriesTable();
  } catch (err) {
    target.innerHTML = `<tr><td colspan="8" style="color:var(--crimson);">Failed to load categories.</td></tr>`;
  }
}

function renderCategoriesTable() {
  const target = document.getElementById("category-table-target");
  const filterInput = document.getElementById("cat-search-filter");
  const query = filterInput ? filterInput.value.toLowerCase().trim() : "";
  const minOrders = parseInt(document.getElementById("cat-min-orders")?.value || "100", 10);

  let filtered = cachedCategories.filter(c => {
    const matchName = c.display_name.toLowerCase().includes(query) || c.group_key.toLowerCase().includes(query);
    const matchN = c.n_orders >= minOrders;
    return matchName && matchN;
  });

  if (filtered.length === 0) {
    target.innerHTML = `<tr><td colspan="8" style="text-align:center; padding: 2rem; color:var(--text-muted);">No categories match current filters.</td></tr>`;
    return;
  }

  target.innerHTML = filtered.map(c => {
    const ratePct = (c.late_rate * 100).toFixed(1);
    const ciLow = (c.ci_lower * 100).toFixed(1);
    const ciHigh = (c.ci_upper * 100).toFixed(1);
    const liftStr = c.relative_risk ? `${c.relative_risk.toFixed(2)}x` : "1.0x";
    const pAdjStr = c.p_value_adjusted !== null ? c.p_value_adjusted.toFixed(4) : "—";
    const isElevated = c.is_consistently_elevated;
    const badgeClass = isElevated ? "badge-risk-high" : (c.late_rate > 0.0811 ? "badge-risk-medium" : "badge-risk-low");
    const badgeText = isElevated ? "Consistently Elevated" : (c.late_rate > 0.0811 ? "Above Benchmark" : "Benchmark / Low");

    return `
      <tr>
        <td style="font-weight: 700; color: var(--navy);">${c.display_name.replace(/_/g, " ")}</td>
        <td style="font-weight: 600;">${c.n_orders.toLocaleString()}</td>
        <td style="color: var(--burnt-orange); font-weight: 700;">${c.late_orders.toLocaleString()}</td>
        <td>
          <div class="rate-bar-container">
            <span style="font-weight: 800; min-width: 44px;">${ratePct}%</span>
            <div class="rate-bar-track">
              <div class="rate-bar-fill ${isElevated ? 'elevated' : (c.late_rate <= 0.0811 ? 'healthy' : '')}" style="width: ${Math.min(c.late_rate * 350, 100)}%;"></div>
            </div>
          </div>
        </td>
        <td style="font-size: 0.8rem; color: var(--text-muted);">[${ciLow}%, ${ciHigh}%]</td>
        <td style="font-weight: 700;">${liftStr}</td>
        <td style="font-size: 0.8rem;">${pAdjStr}</td>
        <td><span class="badge ${badgeClass}">${badgeText}</span></td>
      </tr>
    `;
  }).join("");
}

async function loadRegionAnalytics() {
  const dim = document.getElementById("region-dim-select")?.value || "customer_state";
  const target = document.getElementById("region-table-target");
  if (!target) return;

  target.innerHTML = `<tr><td colspan="7" style="text-align:center; padding: 2rem;">Loading regional delay analysis…</td></tr>`;

  try {
    const res = await fetch(`/api/analytics/by-region?dimension=${encodeURIComponent(dim)}&min_n=100`);
    const json = await res.json();
    const regions = json.regions || [];

    if (regions.length === 0) {
      target.innerHTML = `<tr><td colspan="7" style="text-align:center; padding: 2rem;">No data for selected regional dimension.</td></tr>`;
      return;
    }

    target.innerHTML = regions.map(r => {
      const ratePct = (r.late_rate * 100).toFixed(1);
      const ciLow = (r.ci_lower * 100).toFixed(1);
      const ciHigh = (r.ci_upper * 100).toFixed(1);
      const lift = r.relative_risk ? `${r.relative_risk.toFixed(2)}x` : "1.0x";
      const isElevated = r.is_consistently_elevated || (r.relative_risk >= 1.5 && r.is_statistically_significant);
      const badgeClass = isElevated ? "badge-risk-high" : (r.late_rate > 0.0811 ? "badge-risk-medium" : "badge-risk-low");
      const badgeText = isElevated ? "High Delay Lane" : (r.late_rate > 0.0811 ? "Elevated" : "On-Time Baseline");

      return `
        <tr>
          <td style="font-weight: 700; color: var(--navy);">${r.display_name}</td>
          <td>${r.n_orders.toLocaleString()}</td>
          <td style="color: var(--burnt-orange); font-weight: 700;">${r.late_orders.toLocaleString()}</td>
          <td>
            <div class="rate-bar-container">
              <span style="font-weight: 800; min-width: 44px;">${ratePct}%</span>
              <div class="rate-bar-track">
                <div class="rate-bar-fill ${isElevated ? 'elevated' : (r.late_rate <= 0.0811 ? 'healthy' : '')}" style="width: ${Math.min(r.late_rate * 350, 100)}%;"></div>
              </div>
            </div>
          </td>
          <td style="font-size: 0.8rem; color: var(--text-muted);">[${ciLow}%, ${ciHigh}%]</td>
          <td style="font-weight: 700;">${lift}</td>
          <td><span class="badge ${badgeClass}">${badgeText}</span></td>
        </tr>
      `;
    }).join("");
  } catch (err) {
    target.innerHTML = `<tr><td colspan="7" style="color:var(--crimson);">Failed to load regional data.</td></tr>`;
  }
}

async function loadShippingAnalytics() {
  const target = document.getElementById("shipping-table-target");
  const type = document.getElementById("shipping-proxy-select")?.value || "same_state";
  if (!target) return;

  target.innerHTML = `<tr><td colspan="7" style="text-align:center; padding: 2rem;">Loading shipping proxies analysis…</td></tr>`;

  try {
    const res = await fetch(`/api/analytics/by-shipping?proxy_type=${encodeURIComponent(type)}`);
    const json = await res.json();
    const rows = json[type] || [];

    if (rows.length === 0) {
      target.innerHTML = `<tr><td colspan="7" style="text-align:center; padding: 2rem;">No data for selected proxy.</td></tr>`;
      return;
    }

    target.innerHTML = rows.map(s => {
      const ratePct = (s.late_rate * 100).toFixed(1);
      const ciLow = (s.ci_lower * 100).toFixed(1);
      const ciHigh = (s.ci_upper * 100).toFixed(1);
      const lift = s.relative_risk ? `${s.relative_risk.toFixed(2)}x` : "1.0x";
      const isElevated = s.relative_risk > 1.15 && s.is_statistically_significant;
      const badgeClass = isElevated ? "badge-risk-high" : (s.late_rate > 0.0811 ? "badge-risk-medium" : "badge-risk-low");

      return `
        <tr>
          <td style="font-weight: 700; color: var(--navy);">${s.display_name}</td>
          <td>${s.n_orders.toLocaleString()}</td>
          <td style="color: var(--burnt-orange); font-weight: 700;">${s.late_orders.toLocaleString()}</td>
          <td>
            <div class="rate-bar-container">
              <span style="font-weight: 800; min-width: 44px;">${ratePct}%</span>
              <div class="rate-bar-track">
                <div class="rate-bar-fill ${isElevated ? 'elevated' : ''}" style="width: ${Math.min(s.late_rate * 350, 100)}%;"></div>
              </div>
            </div>
          </td>
          <td style="font-size: 0.8rem; color: var(--text-muted);">[${ciLow}%, ${ciHigh}%]</td>
          <td style="font-weight: 700;">${lift}</td>
          <td><span class="badge ${badgeClass}">${isElevated ? 'Elevated Logistics Friction' : 'Normal'}</span></td>
        </tr>
      `;
    }).join("");
  } catch (err) {
    target.innerHTML = `<tr><td colspan="7" style="color:var(--crimson);">Failed to load shipping proxy data.</td></tr>`;
  }
}

async function loadFactorRankings() {
  const target = document.getElementById("factors-table-target");
  if (!target) return;

  target.innerHTML = `<tr><td colspan="6" style="text-align:center; padding: 2rem;">Loading statistical association rankings…</td></tr>`;

  try {
    const res = await fetch("/api/analytics/factors");
    const json = await res.json();
    cachedFactors = json.factors || [];

    target.innerHTML = cachedFactors.map(f => {
      const eff = (f.effect_size || 0).toFixed(4);
      const barW = Math.min(f.effect_size * 500, 100);
      const isTop = f.rank <= 3;
      const badgeClass = isTop ? "badge-risk-high" : "badge-info";

      return `
        <tr>
          <td style="font-weight: 800; color: var(--navy);">${f.rank}</td>
          <td style="font-weight: 700; color: var(--navy);">${f.display_name}</td>
          <td><span class="badge ${f.variable_type === 'categorical' ? 'badge-neutral' : 'badge-info'}">${f.variable_type}</span></td>
          <td style="font-weight: 600; color: var(--text-secondary);">${f.association_metric}</td>
          <td>
            <div class="rate-bar-container">
              <span style="font-weight: 800; min-width: 48px;">${eff}</span>
              <div class="rate-bar-track">
                <div class="rate-bar-fill" style="width: ${barW}%; background: ${isTop ? 'var(--burnt-orange)' : 'var(--cobalt)'};"></div>
              </div>
            </div>
          </td>
          <td style="font-size: 0.8rem; color: var(--text-muted);">${f.disclaimer}</td>
        </tr>
      `;
    }).join("");
  } catch (err) {
    target.innerHTML = `<tr><td colspan="6" style="color:var(--crimson);">Failed to load factor rankings.</td></tr>`;
  }
}

// Operational Recommendations Loader
async function loadRecommendations() {
  const target = document.getElementById("recommendations-grid-target");
  const filterType = document.getElementById("rec-type-filter")?.value || "all";
  if (!target) return;

  target.innerHTML = `<div style="grid-column: 1/-1; text-align: center; padding: 3rem;">Loading operational recommendations…</div>`;

  try {
    const res = await fetch(`/api/analytics/recommendations?type=${encodeURIComponent(filterType)}`);
    const json = await res.json();
    const items = json.recommendations || [];

    if (items.length === 0) {
      target.innerHTML = `<div style="grid-column: 1/-1; text-align: center; padding: 3rem; color:var(--text-muted);">No recommendations found.</div>`;
      return;
    }

    target.innerHTML = items.map(r => {
      const isData = r.type === "data-observed";
      const cardTypeClass = isData ? "rec-data-observed" : "rec-model-derived";
      const typeBadgeClass = isData ? "badge-info" : "badge-risk-high";
      const typeLabel = isData ? "Data-Observed Evidence" : "Model-Derived Guardrail";

      return `
        <div class="rec-card ${cardTypeClass}">
          <div class="rec-header">
            <div>
              <span class="rec-domain">${r.domain} • ${r.rule_id}</span>
              <h3 class="rec-title">${r.title}</h3>
            </div>
            <span class="badge ${typeBadgeClass}">${typeLabel}</span>
          </div>

          <div class="rec-block">
            <div class="block-label">Observed Empirical Evidence</div>
            <p>${r.observed_evidence}</p>
            <div style="margin-top: 0.35rem; font-size: 0.75rem; color: var(--text-muted); font-weight: 600;">
              Sample Basis: ${r.sample_size_comparison}
            </div>
          </div>

          <div class="rec-block proposed-action">
            <div class="block-label">Proposed Operational Action</div>
            <p>${r.proposed_action}</p>
          </div>

          <div class="rec-block limitations">
            <div class="block-label">Limitation & Uncertainty</div>
            <p>${r.limitation_uncertainty}</p>
          </div>
        </div>
      `;
    }).join("");
  } catch (err) {
    target.innerHTML = `<div style="grid-column: 1/-1; color:var(--crimson); text-align:center;">Failed to load recommendations.</div>`;
  }
}

// Model Evaluation Loader
async function loadModelEvaluation() {
  const modelTableTarget = document.getElementById("model-compare-target");
  const budgetTableTarget = document.getElementById("budget-table-target");
  const diagTarget = document.getElementById("diagnostic-target");

  try {
    const res = await fetch("/api/analytics/model-evaluation");
    const json = await res.json();
    if (!res.ok) throw new Error("Could not load model evaluation data");

    // 1. Candidate Comparison Table
    if (modelTableTarget) {
      const candidates = json.model_candidates || {};
      const trivials = json.trivial_baselines || [];

      let rowsHtml = "";
      for (const [name, m] of Object.entries(candidates)) {
        const atChosen = m.test_at_chosen_threshold || {};
        rowsHtml += `
          <tr>
            <td style="font-weight: 700; color: var(--navy);">${name.replace(/_/g, " ")}</td>
            <td><span class="badge badge-info">Candidate</span></td>
            <td>${m.validation_chosen_threshold}</td>
            <td style="font-weight: 700;">${(atChosen.precision || 0).toFixed(3)}</td>
            <td style="font-weight: 700;">${(atChosen.recall || 0).toFixed(3)}</td>
            <td>${(atChosen.f1 || 0).toFixed(3)}</td>
            <td style="color: var(--cobalt); font-weight: 700;">${(m.test_pr_auc || 0).toFixed(3)}</td>
            <td>${(m.test_roc_auc || 0).toFixed(3)}</td>
            <td>${((atChosen.false_positive_rate || 0) * 100).toFixed(1)}%</td>
          </tr>
        `;
      }

      trivials.forEach(t => {
        rowsHtml += `
          <tr style="background: #fafaf9;">
            <td style="font-weight: 700; color: var(--text-muted);">${t.model_name.replace(/_/g, " ")}</td>
            <td><span class="badge badge-neutral">Trivial Baseline</span></td>
            <td>—</td>
            <td>${(t.test_precision || 0).toFixed(3)}</td>
            <td>${(t.test_recall || 0).toFixed(3)}</td>
            <td>${(t.test_f1 || 0).toFixed(3)}</td>
            <td>${(t.test_pr_auc || 0).toFixed(3)}</td>
            <td>${(t.test_roc_auc || 0).toFixed(3)}</td>
            <td>0.0%</td>
          </tr>
        `;
      });
      modelTableTarget.innerHTML = rowsHtml;
    }

    // 2. Alert Budget Table (Random Forest Baseline on held-out test)
    if (budgetTableTarget) {
      const rf = (json.model_candidates || {}).RandomForest_Baseline || {};
      const budgets = rf.alert_budgets || [];
      budgetTableTarget.innerHTML = budgets.map(b => {
        return `
          <tr>
            <td style="font-weight: 800; color: var(--navy);">Top ${b.budget_percent}%</td>
            <td>${b.orders_flagged.toLocaleString()}</td>
            <td style="font-weight: 600;">Score ≥ ${b.min_score_cutoff}</td>
            <td style="font-weight: 700; color: var(--navy);">${(b.precision * 100).toFixed(1)}%</td>
            <td style="font-weight: 700;">${(b.recall * 100).toFixed(1)}%</td>
            <td style="color: var(--cobalt); font-weight: 800;">${b.lift_over_random.toFixed(2)}x</td>
            <td style="color: var(--teal); font-weight: 700;">${b.true_positives.toLocaleString()}</td>
            <td style="color: var(--burnt-orange); font-weight: 700;">${b.false_positives.toLocaleString()}</td>
          </tr>
        `;
      }).join("");
    }

    // 3. Diagnostic Reasoning
    if (diagTarget) {
      const diag = json.diagnostic_analysis || {};
      const reasons = diag.reasons || [];
      diagTarget.innerHTML = `
        <div style="background: #fffbeb; border: 1px solid #fde68a; border-radius: var(--radius-sm); padding: 1rem; margin-bottom: 1rem;">
          <strong style="color: #92400e; font-size: 0.95rem;">Core Scientific Diagnostic:</strong>
          <p style="color: #78350f; font-size: 0.85rem; margin-top: 0.25rem;">${diag.core_finding}</p>
        </div>
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 0.85rem;">
          ${reasons.map(r => `
            <div style="background: #f8fafc; border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); padding: 0.85rem;">
              <div style="font-weight: 700; font-size: 0.825rem; color: var(--navy); text-transform: uppercase;">${r.issue}</div>
              <p style="font-size: 0.825rem; color: var(--text-secondary); margin-top: 0.35rem; line-height: 1.45;">${r.detail}</p>
            </div>
          `).join("")}
        </div>
        <div style="margin-top: 1rem; font-size: 0.825rem; color: var(--text-muted); line-height: 1.5; border-top: 1px solid var(--border-stone); padding-top: 0.75rem;">
          <strong>Decision:</strong> ${diag.verdict_and_decision}
        </div>
      `;
    }
  } catch (err) {
    if (modelTableTarget) modelTableTarget.innerHTML = `<tr><td colspan="9" style="color:var(--crimson);">Failed to load model evaluation data.</td></tr>`;
  }
}

// Order Prediction Submission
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
  btn.innerHTML = `<span>Evaluating delivery risk…</span>`;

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
          <strong>Prediction Error:</strong> ${d.error || 'Invalid request body or post-order fields rejected.'}
        </div>
      `;
      return;
    }

    const riskLower = (d.risk_level || 'low').toLowerCase();
    const probPct = (d.delay_risk_probability * 100).toFixed(1);
    const thresholdPct = (d.threshold * 100).toFixed(1);

    const explanationHtml = (d.explanation && d.explanation.length)
      ? d.explanation.map(item => `<li>${item}</li>`).join('')
      : '<li>Standard operational baseline risk calculated.</li>';

    const factsHtml = (d.observed_order_facts && d.observed_order_facts.length)
      ? d.observed_order_facts.map(fact => `<li>${fact}</li>`).join('')
      : '<li>Standard order-time inputs observed.</li>';

    const actionsHtml = (d.suggested_actions && d.suggested_actions.length)
      ? d.suggested_actions.map(action => `<li>${action}</li>`).join('')
      : '<li>Standard routine fulfillment applies.</li>';

    resultContainer.innerHTML = `
      <div class="risk-summary-box risk-${riskLower}">
        <div style="display:flex; justify-content:space-between; align-items:center;">
          <span class="badge badge-risk-${riskLower}" style="font-size: 1rem; padding: 0.35rem 0.85rem;">
            ${d.risk_level} RISK
          </span>
          <span style="font-size: 0.825rem; font-weight: 700; color: var(--navy);">
            Cutoff Threshold: ${d.threshold}
          </span>
        </div>

        <div class="prob-meter-wrapper">
          <div class="prob-meter-labels">
            <span>Estimated Late Probability</span>
            <span style="font-size: 1.25rem; font-weight: 800; color: var(--navy);">${probPct}%</span>
          </div>
          <div class="prob-meter-bar">
            <div class="threshold-marker" style="left: ${thresholdPct}%;" title="Decision Threshold: ${thresholdPct}%"></div>
            <div class="prob-meter-fill fill-${riskLower}" style="width: ${Math.min(probPct, 100)}%;"></div>
          </div>
          <div class="threshold-label">
            <span>0% (Lowest Risk)</span>
            <span>Decision Cutoff: ${thresholdPct}%</span>
            <span>100%</span>
          </div>
        </div>
      </div>

      <div class="disclaimer-callout">
        <strong>EXPERIMENTAL estimate — not a guaranteed delay</strong>. Prediction represents early delay risk calculated from order-time parameters only. Do not use for automated dispatch penalties.
      </div>

      <div class="detail-section">
        <div class="detail-title">Model Risk Assessment</div>
        <ul class="detail-list">${explanationHtml}</ul>
      </div>

      <div class="detail-section">
        <div class="detail-title">Observed Order-Time Inputs (Facts, Not Weights)</div>
        <ul class="detail-list">${factsHtml}</ul>
      </div>

      <div class="detail-section">
        <div class="detail-title">Suggested Operational Checks</div>
        <ul class="detail-list">${actionsHtml}</ul>
      </div>
    `;
  } catch (err) {
    resultContainer.innerHTML = `
      <div class="disclaimer-callout" style="border-left-color: var(--crimson); color: var(--crimson);">
        <strong>Connection Error:</strong> Could not connect to /api/predict.
      </div>
    `;
  } finally {
    btn.disabled = false;
    btn.innerHTML = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><polygon points="10 8 16 12 10 16 10 8"></polygon></svg> Estimate delay risk`;
  }
}

// Initial bootstrap
document.addEventListener("DOMContentLoaded", () => {
  checkHealth();
  loadOverview();
});
