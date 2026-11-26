let DASHBOARD_STATE = null;
let ACTIVE_INDICATOR_IDX = null;
const NODE_COORDS = [];
const ANGLES = [-90, -50, -10, 30, 70, 110, 150, 190, 230];

document.querySelectorAll('.nav-item').forEach(item => {
  item.addEventListener('click', () => {
    const secId = item.getAttribute('data-sec');
    switchSection(secId);
  });
});

function switchSection(secId) {
  document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
  const nav = document.querySelector(`.nav-item[data-sec="${secId}"]`);
  if (nav) nav.classList.add('active');

  document.querySelectorAll('.section-panel').forEach(p => p.classList.remove('active'));

  const directSections = ['sec-1', 'sec-2', 'sec-3', 'sec-4', 'sec-13', 'sec-15', 'sec-16'];
  if (directSections.includes(secId)) {
    document.getElementById(secId).classList.add('active');
    if (secId === 'sec-1') setTimeout(renderRobotArena, 50);
  } else {
    document.getElementById('sec-dynamic').classList.add('active');
    renderDynamicSection(secId);
  }
}

async function loadDashboardState() {
  try {
    const res = await fetch('/api/dashboard/state');
    DASHBOARD_STATE = await res.json();
    updateKPIs();
    populateSelects();
    renderRobotArena();
    renderDepartmentsTable();
    renderKbTable();
    renderTokenTable();
    renderAuditTable();
  } catch (err) {
    console.error('Failed to load dashboard state:', err);
  }
}

function updateKPIs() {
  if (!DASHBOARD_STATE) return;
  const o = DASHBOARD_STATE.overview;
  const t = DASHBOARD_STATE.tokens;
  document.getElementById('kpi-total').textContent = o.total_inspections;
  document.getElementById('kpi-verified').textContent = o.verified_count;
  document.getElementById('kpi-errors').textContent = o.error_count;
  document.getElementById('kpi-human').textContent = o.awaiting_human_count;
  document.getElementById('kpi-tokens').textContent = `${t.daily_tokens} / ${t.daily_cap}`;
  document.getElementById('token-cap-info').textContent =
    `Daily Tokens: ${t.daily_tokens} / ${t.daily_cap} | Monthly Tokens: ${t.monthly_tokens} / ${t.monthly_cap} | Configured Models: ${(t.configured_models || []).join(' -> ')}`;
}

function populateSelects() {
  if (!DASHBOARD_STATE) return;
  const depts = DASHBOARD_STATE.departments;
  ['upload-dept', 'kb-dept'].forEach(id => {
    const sel = document.getElementById(id);
    if (!sel) return;
    const prev = sel.value;
    sel.innerHTML = depts.map(d => `<option value="${d.id}">${d.agent_name} — ${d.name}</option>`).join('');
    if (prev) sel.value = prev;
  });
}

function renderRobotArena() {
  if (!DASHBOARD_STATE) return;
  const arena = document.getElementById('arena');
  const svg = document.getElementById('connection-svg');
  if (!arena || !svg) return;

  const w = arena.clientWidth || 900;
  const h = arena.clientHeight || 590;
  const cx = w / 2;
  const cy = h / 2;
  const rx = Math.min(w * 0.39, 420);
  const ry = Math.min(h * 0.38, 220);

  svg.innerHTML = '';
  document.querySelectorAll('.dept-node').forEach(el => el.remove());
  NODE_COORDS.length = 0;

  DASHBOARD_STATE.departments.forEach((dept, idx) => {
    const angle = ANGLES[idx % ANGLES.length];
    const rad = (angle * Math.PI) / 180;
    const x = cx + rx * Math.cos(rad);
    const y = cy + ry * Math.sin(rad);
    NODE_COORDS.push({ x, y, deptId: dept.id });

    // Base track line from Manager to Agent
    const baseLine = document.createElementNS('http://www.w3.org/2000/svg', 'line');
    baseLine.setAttribute('x1', cx);
    baseLine.setAttribute('y1', cy);
    baseLine.setAttribute('x2', x);
    baseLine.setAttribute('y2', y);
    baseLine.setAttribute('class', 'conn-line');
    baseLine.setAttribute('id', `beam-base-${idx}`);
    svg.appendChild(baseLine);

    // Chase-light running indicator overlay line
    const chaseLine = document.createElementNS('http://www.w3.org/2000/svg', 'line');
    chaseLine.setAttribute('x1', cx);
    chaseLine.setAttribute('y1', cy);
    chaseLine.setAttribute('x2', x);
    chaseLine.setAttribute('y2', y);
    chaseLine.setAttribute('class', 'conn-line');
    chaseLine.setAttribute('id', `beam-chase-${idx}`);
    svg.appendChild(chaseLine);

    const isProcessing = dept.latest_status === 'PROCESSING' || ACTIVE_INDICATOR_IDX === idx;
    let stateClass = '';
    if (isProcessing) stateClass = 'working';
    else if (dept.latest_status.includes('ERROR') || dept.latest_status.includes('MISMATCH')) stateClass = 'error';
    else if (dept.latest_status.includes('VERIFIED')) stateClass = 'verified';

    const div = document.createElement('div');
    div.className = `robot-station dept-node ${stateClass}`;
    div.id = `dept-node-${idx}`;
    div.style.left = `${x}px`;
    div.style.top = `${y}px`;
    div.innerHTML = `
      <div class="robot-avatar">
        <svg viewBox="0 0 100 100" width="100%" height="100%">
          <rect x="33" y="10" width="34" height="22" rx="8" fill="#1e1b4b" stroke="#c084fc" stroke-width="2.5"/>
          <circle cx="43" cy="21" r="3.2" fill="#f472b6"/>
          <circle cx="57" cy="21" r="3.2" fill="#f472b6"/>
          <rect x="28" y="35" width="44" height="30" rx="8" fill="#311042" stroke="#9333ea" stroke-width="2"/>
          <path d="M28 44 L16 58" stroke="#c084fc" stroke-width="5" stroke-linecap="round"/>
          <path d="M72 44 L84 58" stroke="#c084fc" stroke-width="5" stroke-linecap="round"/>
          <rect x="18" y="70" width="64" height="6" rx="3" fill="#6b21a8"/>
          <rect x="35" y="54" width="30" height="16" rx="2" fill="#090612" stroke="#22d3ee" stroke-width="1.8"/>
        </svg>
      </div>
      <div class="station-label">
        <div class="station-title">${dept.agent_name}</div>
        <div class="station-sub">Tasks: ${dept.total_tasks} | Errors: ${dept.errors}</div>
        <div class="station-status" id="status-${idx}">${isProcessing ? '● LIVE WORKING...' : dept.latest_status}</div>
      </div>
    `;
    arena.appendChild(div);
  });

  if (ACTIVE_INDICATOR_IDX !== null) {
    activateIndicatorBeam(ACTIVE_INDICATOR_IDX);
  }
}

function activateIndicatorBeam(idx) {
  ACTIVE_INDICATOR_IDX = idx;
  const mgr = document.getElementById('manager-node');
  const mgrStatus = document.getElementById('mgr-status');
  const baseLine = document.getElementById(`beam-base-${idx}`);
  const chaseLine = document.getElementById(`beam-chase-${idx}`);
  const agentNode = document.getElementById(`dept-node-${idx}`);
  const agentStatus = document.getElementById(`status-${idx}`);
  const consoleBox = document.getElementById('live-console');

  if (mgr) mgr.classList.add('working');
  if (mgrStatus && DASHBOARD_STATE && DASHBOARD_STATE.departments[idx]) {
    mgrStatus.textContent = `Active Link → ${DASHBOARD_STATE.departments[idx].agent_name}`;
  }
  if (baseLine) baseLine.classList.add('indicator-base');
  if (chaseLine) chaseLine.classList.add('indicator-chase');
  if (agentNode) {
    agentNode.classList.remove('verified', 'error');
    agentNode.classList.add('working');
  }
  if (agentStatus) agentStatus.textContent = '● LIVE WORKING...';
  if (consoleBox && DASHBOARD_STATE && DASHBOARD_STATE.departments[idx]) {
    consoleBox.innerHTML = `<span style="color:#22d3ee;"><b>[INDICATOR ACTIVE]</b></span> Central Manager connected to <b>${DASHBOARD_STATE.departments[idx].agent_name}</b> — Task in progress...`;
  }
}

function stopAllIndicators() {
  ACTIVE_INDICATOR_IDX = null;
  const mgr = document.getElementById('manager-node');
  const mgrStatus = document.getElementById('mgr-status');
  if (mgr) mgr.classList.remove('working');
  if (mgrStatus) mgrStatus.textContent = 'Coordinating 9 Depts';
  renderRobotArena();
}

function startDemoIndicator() {
  const sel = document.getElementById('demo-agent-select');
  const idx = sel ? parseInt(sel.value, 10) : 0;
  stopAllIndicators();
  previewHandoverAnimation(idx, true);
}

function previewHandoverAnimation(idx, keepRunning = false) {
  if (!NODE_COORDS[idx]) return;
  const arena = document.getElementById('arena');
  const cx = arena.clientWidth / 2;
  const cy = arena.clientHeight / 2;
  const target = NODE_COORDS[idx];
  const paper = document.getElementById('flying-paper');

  activateIndicatorBeam(idx);

  paper.style.transition = 'none';
  paper.style.left = `${cx}px`;
  paper.style.top = `${cy}px`;
  paper.style.display = 'flex';

  setTimeout(() => {
    paper.style.transition = 'left 0.95s cubic-bezier(0.22, 1, 0.36, 1), top 0.95s cubic-bezier(0.22, 1, 0.36, 1)';
    paper.style.left = `${target.x}px`;
    paper.style.top = `${target.y}px`;
  }, 50);

  setTimeout(() => {
    paper.style.display = 'none';
    if (!keepRunning) {
      stopAllIndicators();
      loadDashboardState();
    }
  }, 1050);
}

function renderDepartmentsTable() {
  const tbody = document.getElementById('dept-table-body');
  if (!tbody || !DASHBOARD_STATE) return;
  tbody.innerHTML = DASHBOARD_STATE.departments.map(d => `
    <tr>
      <td><b>${d.code}</b></td>
      <td>${d.name}</td>
      <td>${d.agent_name}</td>
      <td>${d.responsibility}</td>
      <td>${d.total_tasks}</td>
      <td style="color:#6ee7b7;">${d.verified}</td>
      <td style="color:#fca5a5;">${d.errors}</td>
      <td><span class="badge badge-warn">${d.latest_status}</span></td>
    </tr>
  `).join('');
}

function renderKbTable() {
  const tbody = document.getElementById('kb-table-body');
  if (!tbody || !DASHBOARD_STATE) return;
  tbody.innerHTML = DASHBOARD_STATE.knowledge_base.map(k => `
    <tr>
      <td>${k.id}</td>
      <td>${k.department_name}</td>
      <td><b>${k.doc_name}</b></td>
      <td>${k.doc_type}</td>
      <td>${k.version}</td>
      <td><span class="badge ${k.approval_status === 'APPROVED' ? 'badge-ok' : 'badge-error'}">${k.approval_status}</span></td>
      <td>${k.authorized_owner}</td>
    </tr>
  `).join('');
}

function renderTokenTable() {
  const tbody = document.getElementById('token-table-body');
  if (!tbody || !DASHBOARD_STATE) return;
  tbody.innerHTML = DASHBOARD_STATE.token_logs.map(t => `
    <tr>
      <td>${t.created_at}</td>
      <td>${t.provider}</td>
      <td>${t.model_name}</td>
      <td>${t.agent_name}</td>
      <td>${t.total_tokens}</td>
      <td><span class="badge ${t.status === 'SUCCESS' ? 'badge-ok' : 'badge-error'}">${t.status}</span></td>
      <td style="font-size:0.74rem; color:#94a3b8;">${t.error_detail || 'OK'}</td>
    </tr>
  `).join('');
}

function renderAuditTable() {
  const tbody = document.getElementById('audit-table-body');
  if (!tbody || !DASHBOARD_STATE) return;
  tbody.innerHTML = DASHBOARD_STATE.audit_logs.map(a => `
    <tr>
      <td>${a.created_at}</td>
      <td><b>${a.actor}</b></td>
      <td>${a.action}</td>
      <td>${a.target || '-'}</td>
      <td style="font-size:0.76rem; color:#cbd5e1;">${a.details || ''}</td>
    </tr>
  `).join('');
}

function statusBadge(st) {
  if (st.includes('ERROR') || st.includes('MISMATCH')) return `<span class="badge badge-error">${st}</span>`;
  if (st.includes('VERIFIED')) return `<span class="badge badge-ok">${st}</span>`;
  return `<span class="badge badge-warn">${st}</span>`;
}

function renderDynamicSection(secId) {
  if (!DASHBOARD_STATE) return;
  const titleEl = document.getElementById('dynamic-title');
  const contentEl = document.getElementById('dynamic-content');
  const items = DASHBOARD_STATE.inspections;

  if (secId === 'sec-9') {
    titleEl.textContent = '9. Human Review & Supervisor Final Approval';
    contentEl.innerHTML = `<table>
      <thead><tr><th>Task</th><th>Department</th><th>File</th><th>Serial / Product</th><th>AI Findings</th><th>Status</th><th>Supervisor Action</th></tr></thead>
      <tbody>
        ${items.map(i => `
          <tr>
            <td><b>${i.task_code}</b><br><small>${i.created_at}</small></td>
            <td>${i.agent_name}</td>
            <td>${i.uploaded_filename}</td>
            <td>Serial: <b>${i.serial_number || 'N/A'}</b><br>Code: ${i.product_code || 'N/A'}</td>
            <td style="max-width:300px;">${i.report ? i.report.summary : 'Pending AI run'}</td>
            <td>${statusBadge(i.status)}</td>
            <td>
              ${i.human_review
                ? `<b>${i.human_review.decision}</b><br><small>By ${i.human_review.reviewer_name}</small>`
                : `<button class="btn-green" onclick="submitReview(${i.id}, 'APPROVED_RELEASE')">✓ Approve Release</button>
                   <button class="btn-red" style="margin-top:4px;" onclick="submitReview(${i.id}, 'REJECTED_REWORK')">✕ Reject / Rework</button>`}
            </td>
          </tr>
        `).join('')}
      </tbody>
    </table>`;
    return;
  }

  const titles = {
    'sec-5': '5. Inspection Queue & Live Status',
    'sec-6': '6. Product Identification & Specifications',
    'sec-7': '7. Barcode & Serial Number Verification',
    'sec-8': '8. Detected Errors & Mismatch Reports',
    'sec-10': '10. Complete Production Inspection History',
    'sec-11': '11. Department Performance Summary',
    'sec-12': '12. Repeated Error & Defect Analysis',
    'sec-14': '14. Real-Time Agent Activity Monitoring',
  };
  titleEl.textContent = titles[secId] || 'Factory Records';

  contentEl.innerHTML = `<table>
    <thead><tr><th>Task Code</th><th>Department / Agent</th><th>Product & Serial</th><th>Barcode / Batch</th><th>Status</th><th>AI Summary & Mismatches</th><th>Action</th></tr></thead>
    <tbody>
      ${items.map(i => `
        <tr>
          <td><b>${i.task_code}</b><br><small>${i.uploaded_filename}</small></td>
          <td>${i.agent_name}</td>
          <td>${i.product_name || '-'}<br>Serial: <b>${i.serial_number || '-'}</b></td>
          <td>Barcode: ${i.barcode_value || '-'}<br>Batch: ${i.batch_number || '-'}</td>
          <td>${statusBadge(i.status)}</td>
          <td style="max-width:340px;">
            ${i.report ? i.report.summary : 'Not inspected yet.'}
            ${i.report && i.report.mismatches && i.report.mismatches.length
              ? `<div style="margin-top:6px; color:#fca5a5; font-size:0.75rem;"><b>Mismatches:</b> ${i.report.mismatches.map(m => `${m.field}: expected "${m.expected}", found "${m.found}"`).join('; ')}</div>`
              : ''}
          </td>
          <td><button onclick="reRunTask(${i.id})">▶ Re-Run</button></td>
        </tr>
      `).join('')}
    </tbody>
  </table>`;
}

async function handleDocumentUpload(e) {
  e.preventDefault();
  const form = document.getElementById('upload-form');
  const fb = document.getElementById('upload-feedback');
  const deptId = parseInt(document.getElementById('upload-dept').value, 10);
  const fd = new FormData(form);

  fb.innerHTML = '<span style="color:#f472b6;">⏳ Uploading document and dispatching to Department Robot Agent...</span>';
  switchSection('sec-1');
  const deptIdx = DASHBOARD_STATE ? DASHBOARD_STATE.departments.findIndex(d => d.id === deptId) : 0;
  if (deptIdx >= 0) previewHandoverAnimation(deptIdx, true);

  try {
    const res = await fetch('/api/inspections/upload', { method: 'POST', body: fd });
    const data = await res.json();
    stopAllIndicators();
    await loadDashboardState();
    switchSection('sec-8');
    alert(data.message || 'Inspection completed!');
  } catch (err) {
    stopAllIndicators();
    fb.innerHTML = `<span style="color:#fca5a5;">Error: ${err.message}</span>`;
  }
}

async function handleKbUpload(e) {
  e.preventDefault();
  const fd = new FormData(document.getElementById('kb-form'));
  const res = await fetch('/api/knowledge-base/upload', { method: 'POST', body: fd });
  const data = await res.json();
  alert(data.message || data.detail || 'Saved.');
  await loadDashboardState();
}

async function submitReview(taskId, decision) {
  const reviewer = prompt('Enter Authorized Supervisor Name:', 'Quality Supervisor');
  if (!reviewer) return;
  const notes = prompt('Enter review notes (optional):', '');
  const res = await fetch(`/api/inspections/${taskId}/review`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ reviewer_name: reviewer, decision, notes: notes || '' }),
  });
  const data = await res.json();
  alert(data.message || 'Decision saved.');
  await loadDashboardState();
  switchSection('sec-9');
}

async function reRunTask(taskId) {
  alert('Running inspection on selected task...');
  await fetch(`/api/inspections/${taskId}/run`, { method: 'POST' });
  await loadDashboardState();
  switchSection('sec-8');
}

window.addEventListener('resize', renderRobotArena);
loadDashboardState();
