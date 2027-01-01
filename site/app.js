/* Fitness Dashboard — Chart.js rendering + time range filtering */

let allData = null;
let charts = {};
let currentRange = '3m';

// Color palette
const COLORS = {
  green: '#3fb950',
  red: '#f85149',
  blue: '#58a6ff',
  purple: '#bc8cff',
  orange: '#f0883e',
  yellow: '#d29922',
  gray: '#8b949e',
  text: '#e6edf3',
  textSecondary: '#8b949e',
  grid: '#30363d',
  bgCard: '#161b22',
};

const TYPE_COLORS = {
  'Running': COLORS.green,
  'Gym-Strength': COLORS.blue,
  'Gym-Crossfit': COLORS.purple,
  'Mobility': COLORS.orange,
  'Specifics': COLORS.yellow,
};

const FEELING_COLORS = {
  'Great': COLORS.green,
  'Good': COLORS.blue,
  'Okay': COLORS.yellow,
  'Tired': COLORS.orange,
  'Exhausted': COLORS.red,
};

// Chart.js defaults
Chart.defaults.color = COLORS.textSecondary;
Chart.defaults.borderColor = COLORS.grid;
Chart.defaults.font.family = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif";

const COMMON_OPTIONS = {
  responsive: true,
  aspectRatio: 1.8,
  plugins: {
    legend: { labels: { color: COLORS.text, boxWidth: 12, padding: 16 } },
    tooltip: { mode: 'index', intersect: false },
  },
  scales: {
    x: {
      grid: { color: COLORS.grid },
      ticks: { color: COLORS.textSecondary, maxRotation: 45 },
    },
    y: {
      grid: { color: COLORS.grid },
      ticks: { color: COLORS.textSecondary },
    },
  },
};

const TIME_OPTIONS = {
  ...COMMON_OPTIONS,
  scales: {
    ...COMMON_OPTIONS.scales,
    x: {
      ...COMMON_OPTIONS.scales.x,
      type: 'time',
      time: { unit: 'week', tooltipFormat: 'MMM d, yyyy' },
    },
  },
};

// ---------------------------------------------------------------------------
// Init
// ---------------------------------------------------------------------------

function displayData(data) {
  allData = data;
  const updated = document.getElementById('lastUpdated');
  updated.textContent = data.meta.latest
    ? 'Data through ' + new Date(data.meta.latest).toLocaleDateString('en-GB', {
        timeZone: 'UTC', day: 'numeric', month: 'short', year: 'numeric',
      })
    : 'No data yet';
  updated.title = 'Dashboard built ' + new Date(data.generated_at).toLocaleString();
  renderAll();
}

function setupSync() {
  const header = document.querySelector('header');
  new ResizeObserver(() => {
    document.documentElement.style.setProperty('--header-height', header.offsetHeight + 'px');
  }).observe(header);

  // GitHub owns authentication and confirmation. A link click alone doesn't
  // prove that a run was submitted, so only announce a verified data refresh.
  const status = document.getElementById('syncStatus');
  let timer;
  let deadline = 0;
  let checking = false;

  async function checkForUpdate() {
    if (!deadline || checking || document.hidden) return;
    if (Date.now() > deadline) {
      clearInterval(timer);
      deadline = 0;
      status.textContent = 'No new dashboard detected. Check the run in GitHub Actions.';
      return;
    }
    checking = true;
    try {
      const response = await fetch('data.json?check=' + Date.now(), { cache: 'no-store' });
      if (!response.ok) return;
      const data = await response.json();
      if (Date.parse(data.generated_at) > Date.parse(allData.generated_at)) {
        clearInterval(timer);
        deadline = 0;
        displayData(data);
        status.textContent = 'Dashboard refreshed.';
      }
    } catch {
      // A deployment may briefly interrupt the request. Keep the current charts.
    } finally {
      checking = false;
    }
  }

  document.getElementById('triggerSync').addEventListener('click', () => {
    status.textContent = 'On GitHub, select Run workflow and confirm on main. This page will check for updates for 10 minutes.';
    deadline = Date.now() + 10 * 60 * 1000;
    clearInterval(timer);
    timer = setInterval(checkForUpdate, 20000);
  });
  document.addEventListener('visibilitychange', checkForUpdate);
  window.addEventListener('focus', checkForUpdate);
}

async function init() {
  try {
    const resp = await fetch('data.json');
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    allData = await resp.json();
  } catch (err) {
    document.querySelector('main').innerHTML =
      `<div style="text-align:center;padding:3rem;color:${COLORS.red}">
        <h2>Failed to load data</h2>
        <p>${err.message}</p>
        <p style="color:${COLORS.textSecondary}">Run generate_charts_data.py to create data.json</p>
      </div>`;
    return;
  }

  setupFilterButtons();
  setupSync();
  displayData(allData);
}

// ---------------------------------------------------------------------------
// Time range filtering
// ---------------------------------------------------------------------------

function setupFilterButtons() {
  document.querySelectorAll('#rangeFilter button').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelector('#rangeFilter .active').classList.remove('active');
      btn.classList.add('active');
      currentRange = btn.dataset.range;
      renderAll();
    });
  });
}

function getCutoffDate() {
  if (!allData || currentRange === 'all') return null;
  const latest = allData.meta.latest;
  if (!latest) return null;
  const d = new Date(latest + 'T00:00:00Z');
  if (currentRange === '4w') {
    d.setUTCDate(d.getUTCDate() - 27); // Both endpoints are included.
  } else {
    const months = { '3m': 3, '6m': 6, '1y': 12 }[currentRange];
    // Clamp month-end dates instead of rolling into the following month.
    const day = d.getUTCDate();
    d.setUTCMonth(d.getUTCMonth() - months + 1, 0);
    d.setUTCDate(Math.min(day, d.getUTCDate()));
  }
  return d.toISOString().slice(0, 10);
}

function filterByDate(arr, dateField) {
  const cutoff = getCutoffDate();
  if (!cutoff) return arr;
  return arr.filter(r => r[dateField] && r[dateField] >= cutoff);
}

// ---------------------------------------------------------------------------
// Render orchestrator
// ---------------------------------------------------------------------------

function renderAll() {
  // Destroy existing charts
  Object.values(charts).forEach(c => c.destroy());
  charts = {};

  if (!allData) return;

  const sessions = filterByDate(allData.sessions, 'date');
  const health = filterByDate(allData.health, 'date');
  const wTraining = filterByDate(allData.weekly.training, 'week_start');
  const wHealth = filterByDate(allData.weekly.health, 'week_start');
  const wRunning = filterByDate(allData.weekly.running, 'week_start');
  const wLoad = filterByDate(allData.weekly.load, 'week_start');

  // Calendar heatmap
  renderHeatmap(sessions);
  if (!allData.meta.total_training) return;

  // Performance
  renderPowerTrend(sessions);
  renderPowerHr(sessions);

  // Training Load
  renderWeeklyRss(wRunning);
  renderWeeklyDistance(wRunning);
  renderDurationByType(wTraining, sessions);
  renderAcwrTrend(wLoad);

  // Strength
  renderWeeklyGymVolume(wTraining);
  renderGymVolumePerSession(sessions);
  renderGymDuration(sessions);

  // Running Form
  renderCadenceTrend(sessions);
  renderGctTrend(sessions);
  renderVoscTrend(sessions);

  // Balance
  renderTypeDistribution(sessions);
  renderFeelingDistribution(sessions);

  // Recovery
  renderSleepTrend(health);
  renderRestingHrTrend(health);
  renderBodyBatteryTrend(health);

  // Activity
  renderStepsTrend(health);
}

// ---------------------------------------------------------------------------
// Activity Calendar Heatmap
// ---------------------------------------------------------------------------

function renderHeatmap(sessions) {
  const container = document.getElementById('heatmap');
  const legend = document.getElementById('heatmapLegend');
  container.replaceChildren();
  legend.replaceChildren();

  const { earliest, latest } = allData.meta;
  if (!earliest || !latest) {
    container.textContent = 'No dates available yet.';
    return;
  }

  // Treat ISO dates as calendar days, independent of browser timezone and DST.
  const day = 86400000;
  const first = getCutoffDate() || earliest;
  const start = Date.parse(first);
  const end = Date.parse(latest);
  const monday = start - ((new Date(start).getUTCDay() + 6) % 7) * day;
  const weeks = Math.floor((end - monday) / (7 * day)) + 1;
  const format = (date, options) =>
    date.toLocaleDateString('en-GB', { ...options, timeZone: 'UTC' });
  const dateFormat = { day: 'numeric', month: 'short', year: 'numeric' };
  const range = format(new Date(start), dateFormat) + ' – ' + format(new Date(end), dateFormat);

  const byDay = new Map();
  const types = new Set();
  for (const session of sessions) {
    if (!session.date) continue;
    const iso = session.date.slice(0, 10);
    const type = session.training_type || 'Other';
    if (!byDay.has(iso)) byDay.set(iso, new Set());
    byDay.get(iso).add(type);
    types.add(type);
  }

  const summary = document.createElement('div');
  summary.className = 'heatmap-summary';
  const count = document.createElement('strong');
  count.textContent = byDay.size + (byDay.size === 1 ? ' active day' : ' active days');
  const detail = document.createElement('span');
  detail.textContent = range;
  summary.append(count, detail);

  const wrapper = document.createElement('div');
  wrapper.className = 'heatmap-container';
  const grid = document.createElement('div');
  grid.className = 'heatmap-grid';
  grid.style.setProperty('--weeks', weeks);
  grid.setAttribute('role', 'group');
  grid.setAttribute('aria-label', 'Activity by day, ' + range);
  wrapper.appendChild(grid);
  container.append(summary, wrapper);

  // Label the week containing the first of each month. Skip a narrow
  // partial month at either edge if the label would overlap its neighbor.
  const months = [];
  for (let w = 0; w < weeks; w++) {
    const date = new Date(Math.min(end, monday + (w * 7 + 6) * day));
    const month = format(date, { month: 'short' });
    if (months.at(-1)?.name !== month) {
      months.push({ name: month, week: w });
    }
  }
  months.forEach(({ name, week }, i) => {
    const span = (months[i + 1]?.week ?? weeks) - week;
    if (span === 1 && weeks > 1) return;
    const label = document.createElement('span');
    label.className = 'heatmap-month-label';
    label.style.gridArea = '1 / ' + (week + 2) + ' / 2 / span ' + span;
    const monthName = document.createElement('span');
    monthName.textContent = name;
    label.appendChild(monthName);
    grid.appendChild(label);
  });

  const dayNames = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  dayNames.forEach((name, row) => {
    const label = document.createElement('span');
    label.className = 'heatmap-day-label';
    label.style.gridArea = (row + 2) + ' / 1';
    label.textContent = name;
    grid.appendChild(label);
  });

  for (let time = start; time <= end; time += day) {
    const date = new Date(time);
    const iso = date.toISOString().slice(0, 10);
    const offset = (time - monday) / day;
    const activities = [...(byDay.get(iso) || [])];
    const cell = document.createElement('button');
    cell.type = 'button';
    cell.className = 'heatmap-cell';
    cell.style.gridArea = (offset % 7 + 2) + ' / ' + (Math.floor(offset / 7) + 2);
    cell.dataset.date = iso;
    let description = 'No workout logged';
    if (iso < earliest) {
      cell.classList.add('untracked');
      description = 'No data';
    } else if (activities.length) {
      description = activities.join(', ');
      cell.dataset.type = description;
      const colors = activities.map(type => TYPE_COLORS[type] || COLORS.gray);
      cell.style.background = colors.length === 1 ? colors[0] :
        'linear-gradient(135deg, ' + colors.map((color, i) =>
          color + ' ' + (100 * i / colors.length) + '% ' + (100 * (i + 1) / colors.length) + '%'
        ).join(', ') + ')';
    }
    const text = format(date, { weekday: 'short', ...dateFormat }) + ' · ' + description;
    cell.setAttribute('aria-label', text);
    cell.tabIndex = time === end ? 0 : -1;
    grid.appendChild(cell);
  }

  // One tab stop for the calendar. Arrow keys move by days or weeks.
  function showDay(cell) {
    if (!cell.matches('.heatmap-cell')) return;
    detail.textContent = cell.getAttribute('aria-label');
  }
  grid.onpointerover = event => showDay(event.target);
  grid.onpointerleave = () => {
    detail.textContent = grid.querySelector(':focus')?.getAttribute('aria-label') || range;
  };
  grid.addEventListener('focusout', () => { detail.textContent = range; });
  grid.addEventListener('focusin', event => {
    grid.querySelector('[tabindex="0"]').tabIndex = -1;
    event.target.tabIndex = 0;
    showDay(event.target);
  });
  grid.onclick = event => {
    if (event.target.matches('.heatmap-cell')) event.target.focus({ preventScroll: true });
  };
  grid.onkeydown = event => {
    const step = { ArrowUp: -1, ArrowDown: 1, ArrowLeft: -7, ArrowRight: 7 }[event.key];
    if (!step) return;
    event.preventDefault();
    const next = new Date(Date.parse(event.target.dataset.date) + step * day);
    grid.querySelector('[data-date="' + next.toISOString().slice(0, 10) + '"]')?.focus();
  };
  wrapper.scrollLeft = wrapper.scrollWidth;

  function addKey(label, color, className = '') {
    const item = document.createElement('span');
    item.className = 'heatmap-legend-item';
    const swatch = document.createElement('span');
    swatch.className = 'heatmap-legend-swatch ' + className;
    if (color) swatch.style.background = color;
    item.append(swatch, label);
    legend.appendChild(item);
  }
  [...types].sort().forEach(type => addKey(type, TYPE_COLORS[type] || COLORS.gray));
  addKey('No workout');
  if (first < earliest) addKey('No data', null, 'untracked');
}

// ---------------------------------------------------------------------------
// Performance charts
// ---------------------------------------------------------------------------

function renderPowerTrend(sessions) {
  const runs = sessions.filter(s => s.training_type === 'Running' && s.power_w);
  if (!runs.length) return;

  charts.powerTrend = new Chart(document.getElementById('powerTrend'), {
    type: 'line',
    data: {
      labels: runs.map(r => r.date),
      datasets: [{
        label: 'Power (W)',
        data: runs.map(r => r.power_w),
        borderColor: COLORS.green,
        backgroundColor: COLORS.green + '20',
        tension: 0.3,
        fill: false,
        pointRadius: 3,
      }],
    },
    options: {
      ...TIME_OPTIONS,
      plugins: { ...TIME_OPTIONS.plugins, legend: { display: false } },
    },
  });
}

function renderPowerHr(sessions) {
  const runs = sessions.filter(s => s.training_type === 'Running' && s.power_w && s.avg_hr);
  if (!runs.length) return;

  charts.powerHr = new Chart(document.getElementById('powerHr'), {
    type: 'line',
    data: {
      labels: runs.map(r => r.date),
      datasets: [
        {
          label: 'Power (W)',
          data: runs.map(r => r.power_w),
          borderColor: COLORS.green,
          tension: 0.3,
          fill: false,
          pointRadius: 3,
          yAxisID: 'y',
        },
        {
          label: 'Heart Rate',
          data: runs.map(r => r.avg_hr),
          borderColor: COLORS.red,
          tension: 0.3,
          fill: false,
          pointRadius: 3,
          yAxisID: 'y1',
        },
      ],
    },
    options: {
      ...TIME_OPTIONS,
      scales: {
        ...TIME_OPTIONS.scales,
        y: {
          ...TIME_OPTIONS.scales.y,
          position: 'left',
          title: { display: true, text: 'Power (W)', color: COLORS.green },
        },
        y1: {
          grid: { drawOnChartArea: false, color: COLORS.grid },
          ticks: { color: COLORS.textSecondary },
          position: 'right',
          title: { display: true, text: 'Heart Rate', color: COLORS.red },
        },
      },
    },
  });
}

// ---------------------------------------------------------------------------
// Training Load charts
// ---------------------------------------------------------------------------

function renderWeeklyRss(wRunning) {
  if (!wRunning.length) return;

  charts.weeklyRss = new Chart(document.getElementById('weeklyRss'), {
    type: 'bar',
    data: {
      labels: wRunning.map(w => w.week_start),
      datasets: [{
        label: 'Total RSS',
        data: wRunning.map(w => w.total_rss),
        backgroundColor: COLORS.red + 'cc',
        borderColor: COLORS.red,
        borderWidth: 1,
      }],
    },
    options: {
      ...TIME_OPTIONS,
      plugins: { ...TIME_OPTIONS.plugins, legend: { display: false } },
    },
  });
}

function renderWeeklyDistance(wRunning) {
  if (!wRunning.length) return;

  charts.weeklyDistance = new Chart(document.getElementById('weeklyDistance'), {
    type: 'bar',
    data: {
      labels: wRunning.map(w => w.week_start),
      datasets: [{
        label: 'Distance (km)',
        data: wRunning.map(w => w.total_km),
        backgroundColor: COLORS.green + 'cc',
        borderColor: COLORS.green,
        borderWidth: 1,
      }],
    },
    options: {
      ...TIME_OPTIONS,
      plugins: { ...TIME_OPTIONS.plugins, legend: { display: false } },
    },
  });
}

function renderDurationByType(wTraining, sessions) {
  if (!wTraining.length) return;

  // Compute duration by type per week from sessions
  const types = [...new Set(sessions.map(s => s.training_type).filter(Boolean))];
  const weekMap = {};
  wTraining.forEach(w => { weekMap[w.week_start] = {}; });

  sessions.forEach(s => {
    if (!s.date || !s.training_type || !s.duration_min) return;
    // Find which week this session belongs to (timezone-safe)
    const parts = s.date.split('-');
    const sessionDate = new Date(parts[0], parts[1] - 1, parts[2]);
    const day = sessionDate.getDay();
    const monday = new Date(sessionDate);
    monday.setDate(monday.getDate() - ((day + 6) % 7));
    const weekStart = monday.getFullYear() + '-' +
      String(monday.getMonth() + 1).padStart(2, '0') + '-' +
      String(monday.getDate()).padStart(2, '0');
    if (weekMap[weekStart]) {
      weekMap[weekStart][s.training_type] = (weekMap[weekStart][s.training_type] || 0) + s.duration_min;
    }
  });

  const weekStarts = wTraining.map(w => w.week_start);
  const datasets = types.map(type => ({
    label: type,
    data: weekStarts.map(ws => (weekMap[ws] && weekMap[ws][type]) || 0),
    backgroundColor: (TYPE_COLORS[type] || COLORS.gray) + 'cc',
    borderColor: TYPE_COLORS[type] || COLORS.gray,
    borderWidth: 1,
  }));

  charts.durationByType = new Chart(document.getElementById('durationByType'), {
    type: 'bar',
    data: { labels: weekStarts, datasets },
    options: {
      ...TIME_OPTIONS,
      scales: {
        ...TIME_OPTIONS.scales,
        x: { ...TIME_OPTIONS.scales.x, stacked: true },
        y: { ...TIME_OPTIONS.scales.y, stacked: true, title: { display: true, text: 'Minutes', color: COLORS.textSecondary } },
      },
    },
  });
}

function renderAcwrTrend(wLoad) {
  if (!wLoad.length) return;

  // ACWR zone band plugin
  const acwrZonePlugin = {
    id: 'acwrZones',
    beforeDraw(chart) {
      const { ctx, chartArea: { left, right, top, bottom }, scales: { y } } = chart;
      const zones = [
        { min: 0, max: 0.8, color: '#8b949e18' },
        { min: 0.8, max: 1.3, color: '#3fb95018' },
        { min: 1.3, max: 1.5, color: '#d2992218' },
        { min: 1.5, max: 3, color: '#f8514918' },
      ];
      zones.forEach(zone => {
        const yTop = y.getPixelForValue(Math.min(zone.max, y.max));
        const yBot = y.getPixelForValue(Math.max(zone.min, y.min));
        if (yTop < bottom && yBot > top) {
          ctx.fillStyle = zone.color;
          ctx.fillRect(left, Math.max(yTop, top), right - left, Math.min(yBot, bottom) - Math.max(yTop, top));
        }
      });
    },
  };

  charts.acwrTrend = new Chart(document.getElementById('acwrTrend'), {
    type: 'line',
    data: {
      labels: wLoad.map(w => w.week_start),
      datasets: [{
        label: 'ACWR',
        data: wLoad.map(w => w.acwr),
        borderColor: COLORS.yellow,
        backgroundColor: COLORS.yellow + '20',
        tension: 0.3,
        fill: false,
        pointRadius: 4,
        pointBackgroundColor: wLoad.map(w => {
          if (w.load_status === 'optimal') return COLORS.green;
          if (w.load_status === 'caution') return COLORS.yellow;
          if (w.load_status === 'danger') return COLORS.red;
          return COLORS.gray;
        }),
      }],
    },
    plugins: [acwrZonePlugin],
    options: {
      ...TIME_OPTIONS,
      scales: {
        ...TIME_OPTIONS.scales,
        y: {
          ...TIME_OPTIONS.scales.y,
          suggestedMin: 0,
          suggestedMax: 2,
          title: { display: true, text: 'ACWR', color: COLORS.textSecondary },
        },
      },
      plugins: {
        ...TIME_OPTIONS.plugins,
        legend: { display: false },
        annotation: {},
      },
    },
  });
}

// ---------------------------------------------------------------------------
// Strength charts
// ---------------------------------------------------------------------------

const GYM_TYPES = new Set(['Gym-Strength', 'Gym-Crossfit']);

function renderWeeklyGymVolume(wTraining) {
  const data = wTraining.filter(w => w.gym_volume > 0);
  if (!data.length) return;

  charts.weeklyGymVolume = new Chart(document.getElementById('weeklyGymVolume'), {
    type: 'bar',
    data: {
      labels: data.map(w => w.week_start),
      datasets: [{
        label: 'Volume (kg)',
        data: data.map(w => w.gym_volume),
        backgroundColor: COLORS.blue + 'cc',
        borderColor: COLORS.blue,
        borderWidth: 1,
      }],
    },
    options: {
      ...TIME_OPTIONS,
      plugins: { ...TIME_OPTIONS.plugins, legend: { display: false } },
      scales: {
        ...TIME_OPTIONS.scales,
        y: { ...TIME_OPTIONS.scales.y, title: { display: true, text: 'kg', color: COLORS.textSecondary } },
      },
    },
  });
}

function renderGymVolumePerSession(sessions) {
  const gym = sessions.filter(s => GYM_TYPES.has(s.training_type) && s.volume_kg);
  if (!gym.length) return;

  charts.gymVolumePerSession = new Chart(document.getElementById('gymVolumePerSession'), {
    type: 'line',
    data: {
      labels: gym.map(s => s.date),
      datasets: [{
        label: 'Volume (kg)',
        data: gym.map(s => s.volume_kg),
        borderColor: COLORS.blue,
        tension: 0.3,
        fill: false,
        pointRadius: 3,
      }],
    },
    options: {
      ...TIME_OPTIONS,
      plugins: { ...TIME_OPTIONS.plugins, legend: { display: false } },
      scales: {
        ...TIME_OPTIONS.scales,
        y: { ...TIME_OPTIONS.scales.y, title: { display: true, text: 'kg', color: COLORS.textSecondary } },
      },
    },
  });
}

function renderGymDuration(sessions) {
  const gym = sessions.filter(s => GYM_TYPES.has(s.training_type) && s.duration_min);
  if (!gym.length) return;

  charts.gymDuration = new Chart(document.getElementById('gymDuration'), {
    type: 'line',
    data: {
      labels: gym.map(s => s.date),
      datasets: [{
        label: 'Duration (min)',
        data: gym.map(s => s.duration_min),
        borderColor: COLORS.purple,
        tension: 0.3,
        fill: false,
        pointRadius: 3,
      }],
    },
    options: {
      ...TIME_OPTIONS,
      plugins: { ...TIME_OPTIONS.plugins, legend: { display: false } },
      scales: {
        ...TIME_OPTIONS.scales,
        y: { ...TIME_OPTIONS.scales.y, title: { display: true, text: 'min', color: COLORS.textSecondary } },
      },
    },
  });
}

// ---------------------------------------------------------------------------
// Running Form charts
// ---------------------------------------------------------------------------

function renderCadenceTrend(sessions) {
  const runs = sessions.filter(s => s.training_type === 'Running' && s.cadence_spm);
  if (!runs.length) return;

  charts.cadenceTrend = new Chart(document.getElementById('cadenceTrend'), {
    type: 'line',
    data: {
      labels: runs.map(r => r.date),
      datasets: [{
        label: 'Cadence (spm)',
        data: runs.map(r => r.cadence_spm),
        borderColor: COLORS.blue,
        tension: 0.3,
        fill: false,
        pointRadius: 3,
      }],
    },
    options: {
      ...TIME_OPTIONS,
      plugins: { ...TIME_OPTIONS.plugins, legend: { display: false } },
    },
  });
}

function renderGctTrend(sessions) {
  const runs = sessions.filter(s => s.training_type === 'Running' && s.ground_contact_ms);
  if (!runs.length) return;

  charts.gctTrend = new Chart(document.getElementById('gctTrend'), {
    type: 'line',
    data: {
      labels: runs.map(r => r.date),
      datasets: [{
        label: 'Ground Contact (ms)',
        data: runs.map(r => r.ground_contact_ms),
        borderColor: COLORS.orange,
        tension: 0.3,
        fill: false,
        pointRadius: 3,
      }],
    },
    options: {
      ...TIME_OPTIONS,
      plugins: { ...TIME_OPTIONS.plugins, legend: { display: false } },
    },
  });
}

function renderVoscTrend(sessions) {
  const runs = sessions.filter(s => s.training_type === 'Running' && s.vertical_oscillation_cm);
  if (!runs.length) return;

  charts.voscTrend = new Chart(document.getElementById('voscTrend'), {
    type: 'line',
    data: {
      labels: runs.map(r => r.date),
      datasets: [{
        label: 'Vertical Oscillation (cm)',
        data: runs.map(r => r.vertical_oscillation_cm),
        borderColor: COLORS.purple,
        tension: 0.3,
        fill: false,
        pointRadius: 3,
      }],
    },
    options: {
      ...TIME_OPTIONS,
      plugins: { ...TIME_OPTIONS.plugins, legend: { display: false } },
    },
  });
}

// ---------------------------------------------------------------------------
// Balance charts (donuts)
// ---------------------------------------------------------------------------

function renderTypeDistribution(sessions) {
  const counts = {};
  sessions.forEach(s => {
    if (s.training_type) counts[s.training_type] = (counts[s.training_type] || 0) + 1;
  });
  const labels = Object.keys(counts);
  if (!labels.length) return;

  charts.typeDistribution = new Chart(document.getElementById('typeDistribution'), {
    type: 'doughnut',
    data: {
      labels,
      datasets: [{
        data: labels.map(l => counts[l]),
        backgroundColor: labels.map(l => (TYPE_COLORS[l] || COLORS.gray) + 'cc'),
        borderColor: labels.map(l => TYPE_COLORS[l] || COLORS.gray),
        borderWidth: 1,
      }],
    },
    options: {
      responsive: true,
      aspectRatio: 1.8,
      plugins: {
        legend: { position: 'right', labels: { color: COLORS.text, padding: 12 } },
      },
    },
  });
}

function renderFeelingDistribution(sessions) {
  const counts = {};
  sessions.forEach(s => {
    if (s.feeling) counts[s.feeling] = (counts[s.feeling] || 0) + 1;
  });
  const order = ['Great', 'Good', 'Okay', 'Tired', 'Exhausted'];
  const labels = order.filter(f => counts[f]);
  if (!labels.length) return;

  charts.feelingDistribution = new Chart(document.getElementById('feelingDistribution'), {
    type: 'doughnut',
    data: {
      labels,
      datasets: [{
        data: labels.map(l => counts[l]),
        backgroundColor: labels.map(l => (FEELING_COLORS[l] || COLORS.gray) + 'cc'),
        borderColor: labels.map(l => FEELING_COLORS[l] || COLORS.gray),
        borderWidth: 1,
      }],
    },
    options: {
      responsive: true,
      aspectRatio: 1.8,
      plugins: {
        legend: { position: 'right', labels: { color: COLORS.text, padding: 12 } },
      },
    },
  });
}

// ---------------------------------------------------------------------------
// Recovery charts
// ---------------------------------------------------------------------------

function renderSleepTrend(health) {
  const data = health.filter(h => h.sleep_hours);
  if (!data.length) return;

  // 7h reference line plugin
  const sleepRefPlugin = {
    id: 'sleepRef',
    beforeDraw(chart) {
      const { ctx, chartArea: { left, right }, scales: { y } } = chart;
      const yPos = y.getPixelForValue(7);
      ctx.save();
      ctx.strokeStyle = COLORS.textSecondary + '60';
      ctx.lineWidth = 1;
      ctx.setLineDash([5, 5]);
      ctx.beginPath();
      ctx.moveTo(left, yPos);
      ctx.lineTo(right, yPos);
      ctx.stroke();
      ctx.restore();
    },
  };

  charts.sleepTrend = new Chart(document.getElementById('sleepTrend'), {
    type: 'line',
    plugins: [sleepRefPlugin],
    data: {
      labels: data.map(h => h.date),
      datasets: [{
        label: 'Sleep (h)',
        data: data.map(h => h.sleep_hours),
        borderColor: COLORS.blue,
        backgroundColor: COLORS.blue + '20',
        tension: 0.3,
        fill: true,
        pointRadius: 2,
      }],
    },
    options: {
      ...TIME_OPTIONS,
      plugins: { ...TIME_OPTIONS.plugins, legend: { display: false } },
      scales: {
        ...TIME_OPTIONS.scales,
        y: { ...TIME_OPTIONS.scales.y, suggestedMin: 5, suggestedMax: 10 },
      },
    },
  });
}

function renderRestingHrTrend(health) {
  const data = health.filter(h => h.resting_hr);
  if (!data.length) return;

  charts.restingHrTrend = new Chart(document.getElementById('restingHrTrend'), {
    type: 'line',
    data: {
      labels: data.map(h => h.date),
      datasets: [{
        label: 'Resting HR (bpm)',
        data: data.map(h => h.resting_hr),
        borderColor: COLORS.red,
        tension: 0.3,
        fill: false,
        pointRadius: 2,
      }],
    },
    options: {
      ...TIME_OPTIONS,
      plugins: { ...TIME_OPTIONS.plugins, legend: { display: false } },
    },
  });
}

function renderBodyBatteryTrend(health) {
  const data = health.filter(h => h.body_battery);
  if (!data.length) return;

  charts.bodyBatteryTrend = new Chart(document.getElementById('bodyBatteryTrend'), {
    type: 'line',
    data: {
      labels: data.map(h => h.date),
      datasets: [{
        label: 'Body Battery',
        data: data.map(h => h.body_battery),
        borderColor: COLORS.blue,
        backgroundColor: COLORS.blue + '15',
        tension: 0.3,
        fill: true,
        pointRadius: 2,
      }],
    },
    options: {
      ...TIME_OPTIONS,
      plugins: { ...TIME_OPTIONS.plugins, legend: { display: false } },
      scales: {
        ...TIME_OPTIONS.scales,
        y: { ...TIME_OPTIONS.scales.y, suggestedMin: 0, suggestedMax: 100 },
      },
    },
  });
}

// ---------------------------------------------------------------------------
// Activity chart
// ---------------------------------------------------------------------------

function renderStepsTrend(health) {
  const data = health.filter(h => h.steps);
  if (!data.length) return;

  charts.stepsTrend = new Chart(document.getElementById('stepsTrend'), {
    type: 'bar',
    data: {
      labels: data.map(h => h.date),
      datasets: [{
        label: 'Steps',
        data: data.map(h => h.steps),
        backgroundColor: COLORS.gray + '80',
        borderColor: COLORS.gray,
        borderWidth: 1,
      }],
    },
    options: {
      ...TIME_OPTIONS,
      aspectRatio: 3,
      plugins: { ...TIME_OPTIONS.plugins, legend: { display: false } },
    },
  });
}

// ---------------------------------------------------------------------------
// Start
// ---------------------------------------------------------------------------

document.addEventListener('DOMContentLoaded', init);
