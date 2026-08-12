/* Aufbau der Seite aus DASHBOARD_DATA.
 *
 * Alle Rohwerte kommen metrisch aus Python (Distanz in Metern, Tempo in
 * Sekunden pro Kilometer, Dauer in Sekunden). Umgerechnet wird ausschliesslich
 * hier — deshalb schaltet der km/mi-Umschalter Diagramme, Tabellen und
 * Einheitentexte gleichzeitig um.
 */
(function () {
  'use strict';

  var D = window.DASHBOARD_DATA || {};
  var C = window.Charts;
  var el = C.html;
  var setText = C.text;
  var css = C.css;

  var state = {
    unit: (D.units && D.units.default) === 'mi' ? 'mi' : 'km',
    tab: 'today',
    charts: [],
    modes: {}
  };

  var STORAGE_UNIT = 'gdash.unit';
  var STORAGE_THEME = 'gdash.theme';

  try {
    var storedUnit = localStorage.getItem(STORAGE_UNIT);
    if (storedUnit === 'km' || storedUnit === 'mi') state.unit = storedUnit;
  } catch (e) { /* privates Fenster: Voreinstellung bleibt */ }

  /* --------------------------------------------------------- Formatierung */

  var UNITS = {
    km: { per: 1000, name: 'km', paceSuffix: '/km', paceFactor: 1 },
    mi: { per: 1609.344, name: 'mi', paceSuffix: '/mi', paceFactor: 1.609344 }
  };

  function u() { return UNITS[state.unit]; }

  function num(value, digits) {
    if (value === null || value === undefined || !isFinite(value)) return '–';
    return Number(value).toLocaleString('de-DE', {
      minimumFractionDigits: digits || 0,
      maximumFractionDigits: digits === undefined ? 1 : digits
    });
  }

  function distValue(meters) {
    if (meters === null || meters === undefined || !isFinite(meters)) return NaN;
    return meters / u().per;
  }

  function fmtDist(meters, digits) {
    var v = distValue(meters);
    if (!isFinite(v)) return '–';
    return num(v, digits === undefined ? 1 : digits) + ' ' + u().name;
  }

  /* Kurze Distanzen: Intervalllaengen liest man in Metern, nicht in 0,4 km. */
  function fmtShortDist(meters) {
    if (!isFinite(meters)) return '–';
    if (state.unit === 'km') {
      return meters < 2000 ? num(meters, 0) + ' m' : num(meters / 1000, 1) + ' km';
    }
    var miles = meters / UNITS.mi.per;
    return num(miles, miles < 1 ? 2 : 1) + ' mi';
  }

  function fmtPace(secPerKm) {
    if (!secPerKm || !isFinite(secPerKm) || secPerKm <= 0) return '–';
    var total = Math.round(secPerKm * u().paceFactor);
    var m = Math.floor(total / 60);
    var s = total % 60;
    return m + ':' + (s < 10 ? '0' : '') + s + u().paceSuffix;
  }

  function paceValue(secPerKm) {
    if (!secPerKm || !isFinite(secPerKm)) return NaN;
    return secPerKm * u().paceFactor;
  }

  function fmtPaceAxis(secPerUnit) {
    if (!isFinite(secPerUnit)) return '–';
    var total = Math.round(secPerUnit);
    var m = Math.floor(total / 60);
    var s = total % 60;
    return m + ':' + (s < 10 ? '0' : '') + s;
  }

  function fmtDuration(seconds) {
    if (seconds === null || seconds === undefined || !isFinite(seconds)) return '–';
    var total = Math.round(seconds);
    var h = Math.floor(total / 3600);
    var m = Math.floor((total % 3600) / 60);
    var s = total % 60;
    if (h > 0) return h + ':' + (m < 10 ? '0' : '') + m + ':' + (s < 10 ? '0' : '') + s;
    return m + ':' + (s < 10 ? '0' : '') + s;
  }

  function fmtHoursMinutes(seconds) {
    if (seconds === null || seconds === undefined || !isFinite(seconds)) return '–';
    var total = Math.round(seconds / 60);
    var hours = Math.floor(total / 60);
    return hours ? hours + ' h ' + (total % 60) + ' min' : (total % 60) + ' min';
  }

  /* Achsenbeschriftung: die Nachkommastellen richten sich nach der Schrittweite. */
  function axisNum(value, step) {
    if (!isFinite(step)) return num(value, 0);
    if (step >= 1) return num(value, 0);
    if (step >= 0.1) return num(value, 1);
    return num(value, 2);
  }

  function fmtPercent(value, digits) {
    if (value === null || value === undefined || !isFinite(value)) return '–';
    return num(value, digits === undefined ? 0 : digits) + ' %';
  }

  function fmtSigned(value, digits) {
    if (value === null || value === undefined || !isFinite(value)) return '–';
    var body = num(Math.abs(value), digits === undefined ? 1 : digits);
    if (value > 0) return '+' + body;
    if (value < 0) return '−' + body;
    return body;
  }

  var WEEKDAYS = ['Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag', 'Samstag', 'Sonntag'];
  var WEEKDAYS_SHORT = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So'];

  function dateOf(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ''));
    return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null;
  }

  function fmtDate(iso) {
    var d = dateOf(iso);
    return d ? C.shortDate(d.getTime()) : '–';
  }

  function fmtDateFull(iso) {
    var d = dateOf(iso);
    if (!d) return '–';
    return WEEKDAYS_SHORT[(d.getDay() + 6) % 7] + ', ' + C.shortDate(d.getTime());
  }

  function fmtClock(seconds) {
    if (!isFinite(seconds) || seconds <= 0) return '–';
    var total = Math.round(seconds);
    var h = Math.floor(total / 3600);
    var m = Math.floor((total % 3600) / 60);
    var s = total % 60;
    var mm = (m < 10 ? '0' : '') + m;
    var ss = (s < 10 ? '0' : '') + s;
    return h > 0 ? h + ':' + mm + ':' + ss : mm + ':' + ss;
  }

  function weekKey(iso) {
    var d = dateOf(iso);
    if (!d) return '';
    var offset = (d.getDay() + 6) % 7;
    d.setDate(d.getDate() - offset);
    var mm = String(d.getMonth() + 1).padStart(2, '0');
    var dd = String(d.getDate()).padStart(2, '0');
    return d.getFullYear() + '-' + mm + '-' + dd;
  }

  /* ------------------------------------------------------- Einheiten-Texte */

  var TYPE_NAMES = {
    rest: 'Ruhetag',
    off: 'Ruhetag',
    recovery: 'Regeneration',
    easy: 'Lockerer Dauerlauf',
    long: 'Long Run',
    tempo: 'Tempolauf',
    intervals: 'Intervalle',
    race: 'Wettkampf',
    cross: 'Alternativtraining'
  };

  var GRADE_NAMES = { easy: 'Easy', moderate: 'Moderate', hard: 'Hard' };
  var GRADE_COLORS = {
    easy: function () { return css('--grade-easy'); },
    moderate: function () { return css('--grade-moderate'); },
    hard: function () { return css('--grade-hard'); }
  };
  var GRADE_SHAPES = { easy: 'circle', moderate: 'square', hard: 'triangle' };

  /* Der Trainingstext wird hier gebaut, nicht in Python — sonst waere er
   * nach dem Umschalten auf Meilen falsch. */
  function sessionText(session) {
    if (!session) return 'Keine Einheit geplant.';
    var type = session.type || 'easy';
    if (type === 'rest' || type === 'off') return 'Ruhetag – keine Einheit geplant.';
    if (type === 'cross') return 'Alternativtraining' + (session.duration_s ? ' über ' + fmtDuration(session.duration_s) : '') + '.';

    var parts = [];
    if (session.warmup_m) parts.push(fmtShortDist(session.warmup_m) + ' einlaufen');

    if (type === 'intervals' && session.reps && session.rep_distance_m) {
      var core = session.reps + ' × ' + fmtShortDist(session.rep_distance_m);
      if (session.rep_pace_s_per_km) core += ' bei ' + fmtPace(session.rep_pace_s_per_km);
      if (session.recovery_s) core += ' mit ' + fmtDuration(session.recovery_s) + ' Trabpause';
      parts.push(core);
    } else if (session.steady_m) {
      var steady = fmtShortDist(session.steady_m) + ' am Stück';
      if (session.steady_pace_s_per_km) steady += ' bei ' + fmtPace(session.steady_pace_s_per_km);
      parts.push(steady);
    } else if (session.distance_m) {
      var body = fmtDist(session.distance_m);
      if (session.pace_s_per_km) body += ' bei ' + fmtPace(session.pace_s_per_km);
      parts.push(body);
    }

    if (session.cooldown_m) parts.push(fmtShortDist(session.cooldown_m) + ' auslaufen');

    var label = TYPE_NAMES[type] || type;
    if (!parts.length) return label + '.';
    if (type === 'easy' || type === 'long' || type === 'recovery' || type === 'race') {
      return label + ' über ' + parts.join(', ') + '.';
    }
    return label + ': ' + parts.join(', ') + '.';
  }

  function sessionShort(session) {
    if (!session) return '–';
    var type = session.type || 'easy';
    if (type === 'rest' || type === 'off') return 'Ruhetag';
    return TYPE_NAMES[type] || type;
  }

  /* Platzhalter in Empfehlungstexten mit der aktiven Einheit fuellen. */
  function fillTemplate(template, values) {
    return String(template || '').replace(/\{(\d+)\}/g, function (match, index) {
      var entry = values[+index];
      if (!entry) return match;
      switch (entry.kind) {
        case 'distance': return fmtDist(entry.v);
        case 'pace': return fmtPace(entry.v);
        case 'percent': return fmtPercent(entry.v, Math.abs(entry.v) < 10 ? 1 : 0);
        case 'duration': return fmtHoursMinutes(entry.v);
        case 'date': return fmtDate(entry.v);
        default:
          return num(entry.v, Number.isInteger(entry.v) ? 0 : 1) + (entry.unit ? ' ' + entry.unit : '');
      }
    });
  }

  /* --------------------------------------------------------------- Gerüst */

  function mount(id) {
    var node = document.getElementById(id);
    if (node) node.textContent = '';
    return node;
  }

  function renderHeader() {
    var host = mount('head-meta');
    if (!host) return;
    var name = (D.athlete && D.athlete.name) || '';
    var title = document.getElementById('page-title');
    if (title) setText(title, name ? name + ' · Training' : 'Training');

    var bits = [];
    if (D.synced_at) bits.push('Garmin-Sync ' + new Date(D.synced_at).toLocaleString('de-DE'));
    if (D.generated_at) bits.push('Seite gebaut ' + new Date(D.generated_at).toLocaleString('de-DE'));
    setText(host, bits.join(' · '));
  }

  function renderRace() {
    var host = mount('race');
    if (!host) return;
    var race = D.race || {};

    var card = el('div', 'race-card', host);
    if (race.date) {
      setText(el('p', 'race-label', card), race.name || 'Wettkampf');
      var days = race.days_to_go;
      var figure = el('p', 'hero-figure', card);
      setText(figure, days === null || days === undefined ? '–' : (days > 0 ? days : Math.abs(days)));
      var sub = el('p', 'race-sub', card);
      if (days > 0) {
        setText(sub, 'Tage bis ' + fmtDateFull(race.date) + ' · ' + num(race.weeks_to_go, 1) + ' Wochen');
      } else if (days === 0) {
        setText(sub, 'Heute ist Renntag.');
      } else {
        setText(sub, 'Tage seit dem Rennen am ' + fmtDateFull(race.date));
      }
      if (race.goal_time_s) {
        var goal = el('p', 'race-sub', card);
        setText(goal, 'Ziel ' + fmtClock(race.goal_time_s) + ' über ' + fmtDist(race.distance_m) +
          ' · ' + fmtPace(race.goal_time_s / (race.distance_m / 1000)));
      }
    } else {
      setText(el('p', 'race-label', card), 'Kein Wettkampf hinterlegt');
      setText(el('p', 'race-sub', card), 'Datum in config.toml unter [race] eintragen.');
    }

    var predCard = el('div', 'race-card predictions', host);
    setText(el('p', 'race-label', predCard), 'Garmins Prognose');
    var p = D.predictions || {};
    var entries = [
      ['5 km', p.time_5k_s],
      ['10 km', p.time_10k_s],
      ['Halbmarathon', p.time_half_s],
      ['Marathon', p.time_marathon_s]
    ];
    var grid = el('div', 'pred-grid', predCard);
    entries.forEach(function (entry) {
      var cell = el('div', 'pred', grid);
      setText(el('span', 'pred-label', cell), entry[0]);
      setText(el('span', 'pred-value', cell), fmtClock(entry[1]));
    });
    var note = el('p', 'race-sub', predCard);
    setText(note, p.date ? 'Stand ' + fmtDate(p.date) : 'Noch keine Prognose von Garmin.');
  }

  function tileValueText(tile) {
    switch (tile.kind) {
      case 'distance': return fmtDist(tile.value);
      case 'duration': return fmtHoursMinutes(tile.value);
      case 'signed': return fmtSigned(tile.value, 1);
      case 'bpm': return num(tile.value, 0) + ' bpm';
      case 'ms': return num(tile.value, 0) + ' ms';
      default: return num(tile.value, 1);
    }
  }

  function tileDeltaText(tile) {
    if (tile.delta === null || tile.delta === undefined) return '';
    var body;
    if (tile.delta_kind === 'distance') {
      body = (tile.delta >= 0 ? '+' : '−') + fmtDist(Math.abs(tile.delta));
    } else if (tile.delta_kind === 'duration') {
      body = (tile.delta >= 0 ? '+' : '−') + fmtHoursMinutes(Math.abs(tile.delta));
    } else if (tile.delta_kind === 'bpm') {
      body = fmtSigned(tile.delta, 1) + ' bpm';
    } else if (tile.delta_kind === 'ms') {
      body = fmtSigned(tile.delta, 1) + ' ms';
    } else {
      body = fmtSigned(tile.delta, 1);
    }
    return body + ' · ' + tile.delta_label;
  }

  function renderTiles() {
    var host = mount('tiles');
    if (!host) return;
    (D.tiles || []).forEach(function (tile) {
      var card = el('div', 'tile', host);
      card.title = tile.hint || '';
      setText(el('div', 'tile-label', card), tile.label);
      setText(el('div', 'tile-value', card), tileValueText(tile));

      var foot = el('div', 'tile-foot', card);
      var delta = el('div', 'tile-delta', foot);
      setText(delta, tileDeltaText(tile));
      if (tile.delta !== null && tile.delta !== undefined && tile.good !== 'none' && tile.delta !== 0) {
        var rising = tile.delta > 0;
        var isGood = (tile.good === 'up') === rising;
        delta.className = 'tile-delta ' + (isGood ? 'up' : 'down');
      }
      var spark = el('div', 'tile-spark', foot);
      C.sparkline(spark, tile.spark || [], { width: 96, height: 28 });
    });
  }

  /* ---------------------------------------------------------- Empfehlungen */

  var SEV_ICON = { 4: '▲', 3: '▲', 2: '●', 1: '✓' };
  var SEV_WORD = { 4: 'Dringend', 3: 'Wichtig', 2: 'Beobachten', 1: 'Passt' };

  function renderAdvice(hostId) {
    var host = mount(hostId);
    if (!host) return;
    var list = el('div', 'advice', host);
    (D.advice || []).forEach(function (tip) {
      var item = el('div', 'advice-item sev-' + tip.severity, list);
      /* Statusfarbe kommt nie allein: Symbol und Wort stehen daneben. */
      setText(el('div', 'advice-icon', item), SEV_ICON[tip.severity] || '●');
      var body = el('div', null, item);
      setText(el('p', 'advice-title', body), tip.title);
      setText(el('p', 'advice-text', body), fillTemplate(tip.text, tip.values || []));
      setText(el('div', 'advice-rank', body), SEV_WORD[tip.severity] || '');
    });
    if (!(D.advice || []).length) {
      setText(el('p', 'empty', host), 'Noch zu wenig Daten für Empfehlungen.');
    }
  }

  /* ------------------------------------------------------------ Heute-Tab */

  function renderToday() {
    var host = mount('today-session');
    if (!host) return;
    var session = D.todays_session;
    var card = el('div', 'session-card', host);

    setText(el('span', 'session-kind', card), 'Heute · ' + fmtDateFull(D.today));
    setText(el('p', 'session-text', card), sessionText(session));
    if (session && session.note) setText(el('p', 'session-note', card), session.note);

    var meta = el('div', 'session-meta', card);
    var runs = D.todays_runs || [];
    if (runs.length) {
      runs.forEach(function (run) {
        var span = el('span', null, meta);
        setText(span, 'Gelaufen: ');
        var b = el('b', null, span);
        setText(b, fmtDist(run.distance_m) + ' in ' + fmtDuration(run.duration_s) +
          ' · ' + fmtPace(run.pace_s_per_km) + (run.avg_hr ? ' · ' + run.avg_hr + ' bpm' : ''));
      });
    } else if (session && session.type !== 'rest' && session.type !== 'off') {
      setText(el('span', null, meta), 'Noch nichts aufgezeichnet.');
    }

    var next = D.next_session;
    if (next) {
      var nextCard = el('div', 'session-card', host);
      setText(el('span', 'session-kind', nextCard), 'Als Nächstes · ' + fmtDateFull(next.date));
      setText(el('p', 'session-text', nextCard), sessionText(next));
      if (next.note) setText(el('p', 'session-note', nextCard), next.note);
    }
  }

  var STATUS_WORD = {
    done: 'erledigt',
    partial: 'teilweise',
    short: 'zu kurz',
    missed: 'verpasst',
    upcoming: 'offen',
    rest: 'Ruhetag',
    extra: 'extra gelaufen'
  };

  function dayCard(host, row) {
    var day = dateOf(row.date);
    var card = el('div', 'day ' + (row.status || ''), host);
    if (row.is_today) card.classList.add('today');
    setText(el('div', 'day-name', card), day ? WEEKDAYS_SHORT[(day.getDay() + 6) % 7] + ' ' + day.getDate() + '.' : '');
    setText(el('div', 'day-type', card), sessionShort(row));
    if (row.distance_m) setText(el('div', 'day-dist', card), fmtDist(row.distance_m));

    var status = el('div', 'day-status', card);
    el('span', 'status-dot s-' + (row.status || 'rest'), status);
    var word = STATUS_WORD[row.status] || '';
    if (row.actual_distance_m > 0 && row.status !== 'rest') {
      word += ' · ' + fmtDist(row.actual_distance_m);
    }
    setText(el('span', null, status), word);
    return card;
  }

  function renderWeekStrip() {
    var host = mount('today-week');
    if (!host) return;
    var rows = (D.plan && D.plan.current_week) || [];
    if (!rows.length) {
      setText(el('p', 'empty', host), 'Für diese Woche steht nichts im Plan.');
      return;
    }
    var strip = el('div', 'week-strip', host);
    rows.forEach(function (row) { dayCard(strip, row); });
  }

  /* ------------------------------------------------------------- Plan-Tab */

  function renderPlan() {
    var host = mount('plan-body');
    if (!host) return;
    var plan = D.plan || {};

    if (plan.missing) {
      var card = el('div', 'card', host);
      setText(el('h3', 'card-title', card), 'Kein Plan hinterlegt');
      setText(el('p', 'card-sub', card),
        'plan.example.toml nach plan.toml kopieren und anpassen — dann steht hier der ' +
        'Wochenplan samt Soll-Ist-Abgleich.');
      return;
    }

    var adherence = plan.adherence || {};
    var summary = el('div', 'card', host);
    setText(el('h3', 'card-title', summary), plan.name || 'Trainingsplan');
    setText(el('p', 'card-sub', summary),
      'Bisher ' + fmtDist(adherence.actual_distance_m) + ' von geplanten ' +
      fmtDist(adherence.planned_distance_m) +
      (adherence.ratio !== null && adherence.ratio !== undefined
        ? ' · ' + fmtPercent(adherence.ratio * 100) + ' des Solls' : '') +
      ' · ' + (adherence.sessions_done || 0) + ' Einheiten erledigt, ' +
      (adherence.sessions_missed || 0) + ' verpasst');

    var next = el('div', 'card', host);
    setText(el('h3', 'card-title', next), 'Die nächsten 10 Tage');
    var strip = el('div', 'week-strip', next);
    strip.style.gridTemplateColumns = 'repeat(auto-fill, minmax(150px, 1fr))';
    (plan.upcoming || []).forEach(function (row) {
      var card = dayCard(strip, row);
      setText(el('p', 'day-text', card), sessionText(row));
      if (row.note) setText(el('p', 'day-note', card), row.note);
    });
    if (!(plan.upcoming || []).length) setText(el('p', 'empty', next), 'Der Plan ist durch.');

    var weeksCard = el('div', 'card', host);
    setText(el('h3', 'card-title', weeksCard), 'Woche für Woche');
    setText(el('p', 'card-sub', weeksCard), 'Soll gegen Ist, jede Woche des Plans.');
    (plan.weeks || []).forEach(function (week) {
      var row = el('div', 'plan-week', weeksCard);
      setText(el('span', 'no', row), 'Woche ' + week.number);
      setText(el('span', 'focus', row), week.focus || '');
      var bar = el('span', 'bar-mini', row);
      var fill = el('span', null, bar);
      var ratio = week.completion === null || week.completion === undefined ? 0 : week.completion;
      fill.style.width = Math.max(0, Math.min(1, ratio)) * 100 + '%';
      var figs = el('span', 'figs', row);
      var strong = el('b', null, figs);
      setText(strong, fmtDist(week.actual_distance_m));
      var tail = ' von ' + fmtDist(week.planned_distance_m) + ' · ';
      if (week.upcoming >= week.planned_sessions && week.planned_sessions > 0) {
        tail += week.planned_sessions + ' Einheiten stehen noch aus';
      } else {
        tail += week.done + '/' + week.planned_sessions + ' Einheiten erledigt';
        if (week.upcoming) tail += ', ' + week.upcoming + ' offen';
      }
      setText(el('span', null, figs), tail);
    });

    renderPlanTable(host);
  }

  function renderPlanTable(host) {
    var rows = (D.plan && D.plan.sessions) || [];
    var chart = addChart(host, {
      id: 'chart-plan-table',
      title: 'Jede geplante Einheit gegen die Realität',
      subtitle: 'Alle Tage des Plans mit dem, was tatsächlich in Garmin gelandet ist.',
      rows: [],
      empty: 'Kein Plan geladen.',
      hover: false,
      layers: [],
      table: {
        rows: function () { return rows; },
        columns: [
          { label: 'Datum', value: function (r) { return fmtDateFull(r.date); } },
          { label: 'Geplant', value: function (r) { return sessionText(r); } },
          { label: 'Soll', numeric: true, value: function (r) { return r.distance_m ? fmtDist(r.distance_m) : '–'; } },
          { label: 'Ist', numeric: true, value: function (r) { return r.actual_distance_m ? fmtDist(r.actual_distance_m) : '–'; } },
          { label: 'Tempo', numeric: true, value: function (r) { return fmtPace(r.actual_pace_s_per_km); } },
          { label: 'HF', numeric: true, value: function (r) { return r.actual_avg_hr ? r.actual_avg_hr + ' bpm' : '–'; } },
          { label: 'Status', value: function (r) { return STATUS_WORD[r.status] || '–'; } }
        ]
      }
    });
    /* Diese Karte ist von Haus aus eine Tabelle. */
    chart.toggleTable();
    chart.toggleBtn.hidden = true;
  }

  /* ------------------------------------------------------------- Diagramme */

  function addChart(host, spec) {
    var chart = new C.Chart(host, spec);
    if (state.modes[spec.id] === 'table') chart.toggleTable();
    state.charts.push(chart);
    return chart;
  }

  function renderFitness() {
    var host = mount('fitness-body');
    if (!host) return;
    var load = D.load || [];
    var weeks = D.weeks || [];

    addChart(host, {
      id: 'chart-load',
      title: 'Fitness gegen Fatigue',
      subtitle: 'Chronische und akute Belastung über ' + (D.settings.history_weeks || 12) + ' Wochen. ' +
        'Fitness wächst langsam, Fatigue folgt jedem harten Tag.',
      rows: load,
      height: 280,
      x: { type: 'time', value: function (r) { return r.date; } },
      y: { fmt: axisNum },
      layers: [
        { type: 'line', value: function (r) { return r.fitness; }, color: css('--series-1') },
        { type: 'line', value: function (r) { return r.fatigue; }, color: css('--series-2') }
      ],
      legend: [
        { name: 'Fitness (' + (D.settings.fitness_days || 42) + 'd)', color: css('--series-1'), shape: 'line' },
        { name: 'Fatigue (' + (D.settings.fatigue_days || 7) + 'd)', color: css('--series-2'), shape: 'line' }
      ],
      tooltipTitle: function (r) { return fmtDateFull(r.date); },
      tooltipRows: function (r) {
        return [
          { color: css('--series-1'), value: num(r.fitness, 1), label: 'Fitness' },
          { color: css('--series-2'), value: num(r.fatigue, 1), label: 'Fatigue' },
          { value: num(r.load, 0), label: 'Belastung des Tages' }
        ];
      },
      table: {
        columns: [
          { label: 'Datum', value: function (r) { return fmtDate(r.date); } },
          { label: 'Fitness', numeric: true, value: function (r) { return num(r.fitness, 1); } },
          { label: 'Fatigue', numeric: true, value: function (r) { return num(r.fatigue, 1); } },
          { label: 'Form', numeric: true, value: function (r) { return fmtSigned(r.form, 1); } },
          { label: 'Belastung', numeric: true, value: function (r) { return num(r.load, 0); } }
        ]
      }
    });

    addChart(host, {
      id: 'chart-form',
      title: 'Form',
      subtitle: 'Fitness minus Fatigue. Über der Linie bist du frisch, darunter trägst du Last.',
      rows: load,
      height: 240,
      x: { type: 'time', value: function (r) { return r.date; } },
      y: { fmt: function (v) { return fmtSigned(v, 0); }, zero: false },
      layers: [
        {
          type: 'area', endDot: false, color: css('--diverge-pos'),
          value: function (r) { return r.form > 0 ? r.form : 0; }
        },
        {
          type: 'area', endDot: false, color: css('--diverge-neg'),
          value: function (r) { return r.form < 0 ? r.form : 0; }
        },
        { type: 'line', value: function (r) { return r.form; }, color: css('--text-secondary') }
      ],
      legend: [
        { name: 'frisch (Form über 0)', color: css('--diverge-pos'), shape: 'rect' },
        { name: 'belastet (Form unter 0)', color: css('--diverge-neg'), shape: 'rect' }
      ],
      tooltipTitle: function (r) { return fmtDateFull(r.date); },
      tooltipRows: function (r) {
        return [
          { value: fmtSigned(r.form, 1), label: r.form >= 0 ? 'Form — frisch' : 'Form — belastet' }
        ];
      },
      table: {
        columns: [
          { label: 'Datum', value: function (r) { return fmtDate(r.date); } },
          { label: 'Form', numeric: true, value: function (r) { return fmtSigned(r.form, 1); } },
          { label: 'Zustand', value: function (r) { return r.form >= 0 ? 'frisch' : 'belastet'; } }
        ]
      }
    });

    addChart(host, {
      id: 'chart-weekly',
      title: 'Wochenumfang',
      subtitle: 'Balken je Kalenderwoche, dazu die Trendlinie über den Zeitraum.' +
        (D.ramp_pct !== null && D.ramp_pct !== undefined
          ? ' Letzte abgeschlossene Woche: ' + fmtSigned(D.ramp_pct, 1) + ' % zur Vorwoche.' : ''),
      rows: weeks,
      height: 260,
      maxBar: 24,
      x: {
        type: 'band',
        value: function (r, i) { return i; },
        label: function (r) { return fmtDate(r.week_start); }
      },
      y: { fmt: function (v) { return num(distValue(v), 0); } },
      layers: [
        { type: 'bars', value: function (r) { return r.distance_m; }, color: css('--series-1') },
        { type: 'line', endDot: false, value: function (r) { return r.trend_distance_m; }, color: css('--series-2') }
      ],
      legend: [
        { name: 'Wochenumfang', color: css('--series-1'), shape: 'rect' },
        { name: 'Trend', color: css('--series-2'), shape: 'line' }
      ],
      tooltipTitle: function (r) { return 'Woche ab ' + fmtDate(r.week_start); },
      tooltipRows: function (r) {
        return [
          { color: css('--series-1'), value: fmtDist(r.distance_m), label: 'Umfang' },
          { value: fmtDuration(r.duration_s), label: 'Zeit' },
          { value: r.runs, label: 'Läufe' }
        ];
      },
      table: {
        columns: [
          { label: 'Woche ab', value: function (r) { return fmtDate(r.week_start); } },
          { label: 'Distanz', numeric: true, value: function (r) { return fmtDist(r.distance_m); } },
          { label: 'Zeit', numeric: true, value: function (r) { return fmtDuration(r.duration_s); } },
          { label: 'Läufe', numeric: true, value: function (r) { return r.runs; } },
          { label: 'Belastung', numeric: true, value: function (r) { return num(r.load, 0); } }
        ]
      }
    });
  }

  function weeklyEffortRows() {
    var buckets = {};
    var order = [];
    (D.window_runs || []).forEach(function (run) {
      var key = weekKey(run.date);
      if (!key) return;
      if (!buckets[key]) {
        buckets[key] = { week_start: key, easy: 0, moderate: 0, hard: 0, total: 0 };
        order.push(key);
      }
      var grade = run.grade;
      if (!grade || !(grade in buckets[key])) return;
      var d = run.distance_m || 0;
      buckets[key][grade] += d;
      buckets[key].total += d;
    });
    order.sort();
    return order.map(function (key) {
      var b = buckets[key];
      return {
        week_start: key,
        easy: b.total ? b.easy / b.total : 0,
        moderate: b.total ? b.moderate / b.total : 0,
        hard: b.total ? b.hard / b.total : 0,
        easy_m: b.easy, moderate_m: b.moderate, hard_m: b.hard,
        total: b.total
      };
    });
  }

  function renderEffort() {
    var host = mount('effort-body');
    if (!host) return;
    var dist = D.distribution || { share_distance: {}, distance_m: {}, time_s: {}, count: {} };
    var runs = (D.window_runs || []).slice().reverse();   /* chronologisch */
    var threshold = D.settings.threshold_hr;

    var shares = dist.share_distance || {};
    var summary = 'Easy ' + fmtPercent((shares.easy || 0) * 100) +
      ' · Moderate ' + fmtPercent((shares.moderate || 0) * 100) +
      ' · Hard ' + fmtPercent((shares.hard || 0) * 100) +
      ' (Ziel: mindestens ' + fmtPercent((D.settings.target_easy_share || 0.8) * 100) + ' locker)';

    addChart(host, {
      id: 'chart-effort-weeks',
      title: 'Sind die lockeren Tage wirklich locker?',
      subtitle: 'Anteil des Wochenumfangs je Belastungsstufe. ' + summary,
      rows: weeklyEffortRows(),
      height: 260,
      maxBar: 24,
      x: {
        type: 'band',
        value: function (r, i) { return i; },
        label: function (r) { return fmtDate(r.week_start); }
      },
      y: { fmt: function (v) { return fmtPercent(v * 100); }, max: 1 },
      layers: [{
        type: 'stack',
        keys: ['easy', 'moderate', 'hard'],
        colors: [GRADE_COLORS.easy(), GRADE_COLORS.moderate(), GRADE_COLORS.hard()],
        value: function (r, key) { return r[key]; }
      }],
      legend: [
        { name: 'Easy', color: GRADE_COLORS.easy(), shape: 'rect' },
        { name: 'Moderate', color: GRADE_COLORS.moderate(), shape: 'rect' },
        { name: 'Hard', color: GRADE_COLORS.hard(), shape: 'rect' }
      ],
      hover: 'mark',
      tooltipTitle: function (r) { return 'Woche ab ' + fmtDate(r.week_start); },
      tooltipRows: function (r) {
        return [
          { color: GRADE_COLORS.easy(), value: fmtPercent(r.easy * 100), label: 'Easy · ' + fmtDist(r.easy_m) },
          { color: GRADE_COLORS.moderate(), value: fmtPercent(r.moderate * 100), label: 'Moderate · ' + fmtDist(r.moderate_m) },
          { color: GRADE_COLORS.hard(), value: fmtPercent(r.hard * 100), label: 'Hard · ' + fmtDist(r.hard_m) }
        ];
      },
      table: {
        columns: [
          { label: 'Woche ab', value: function (r) { return fmtDate(r.week_start); } },
          { label: 'Easy', numeric: true, value: function (r) { return fmtPercent(r.easy * 100) + ' (' + fmtDist(r.easy_m) + ')'; } },
          { label: 'Moderate', numeric: true, value: function (r) { return fmtPercent(r.moderate * 100) + ' (' + fmtDist(r.moderate_m) + ')'; } },
          { label: 'Hard', numeric: true, value: function (r) { return fmtPercent(r.hard * 100) + ' (' + fmtDist(r.hard_m) + ')'; } },
          { label: 'Gesamt', numeric: true, value: function (r) { return fmtDist(r.total); } }
        ]
      }
    });

    addChart(host, {
      id: 'chart-run-effort',
      title: 'Jeder Lauf, eingestuft',
      subtitle: 'Zeitanteil oberhalb der Schwelle von ' + threshold + ' bpm. Unter ' +
        fmtPercent((D.settings.easy_max_ratio || 0.05) * 100) + ' gilt ein Lauf als Easy, über ' +
        fmtPercent((D.settings.hard_min_ratio || 0.25) * 100) + ' als Hard.',
      rows: runs.filter(function (r) { return r.hard_ratio !== null && r.hard_ratio !== undefined; }),
      height: 240,
      maxBar: 18,
      x: {
        type: 'band',
        value: function (r, i) { return i; },
        label: function (r) { return fmtDate(r.date); }
      },
      y: { fmt: function (v) { return fmtPercent(v * 100); } },
      layers: [{
        type: 'bars',
        value: function (r) { return r.hard_ratio; },
        colorFor: function (r) { return (GRADE_COLORS[r.grade] || GRADE_COLORS.easy)(); }
      }],
      legend: [
        { name: 'Easy', color: GRADE_COLORS.easy(), shape: 'rect' },
        { name: 'Moderate', color: GRADE_COLORS.moderate(), shape: 'rect' },
        { name: 'Hard', color: GRADE_COLORS.hard(), shape: 'rect' }
      ],
      tooltipTitle: function (r) { return fmtDateFull(r.date) + ' · ' + (r.name || ''); },
      tooltipRows: function (r) {
        return [
          { color: (GRADE_COLORS[r.grade] || GRADE_COLORS.easy)(), value: fmtPercent(r.hard_ratio * 100), label: 'über Schwelle · ' + (GRADE_NAMES[r.grade] || '') },
          { value: fmtDist(r.distance_m), label: 'Distanz' },
          { value: fmtPace(r.pace_s_per_km), label: 'Tempo' }
        ];
      },
      table: {
        columns: [
          { label: 'Datum', value: function (r) { return fmtDate(r.date); } },
          { label: 'Lauf', value: function (r) { return r.name || '–'; } },
          { label: 'Über Schwelle', numeric: true, value: function (r) { return fmtPercent(r.hard_ratio * 100, 1); } },
          { label: 'Stufe', value: function (r) { return GRADE_NAMES[r.grade] || '–'; } },
          { label: 'Distanz', numeric: true, value: function (r) { return fmtDist(r.distance_m); } }
        ]
      }
    });

    var scatterRows = (D.window_runs || []).filter(function (r) {
      return r.avg_hr && r.pace_s_per_km;
    });

    addChart(host, {
      id: 'chart-pace-hr',
      title: 'Tempo gegen Herzfrequenz',
      subtitle: 'Jeder Lauf ein Punkt. Links ist schnell. Wandert die Wolke nach links unten, ' +
        'läufst du dasselbe Tempo mit weniger Puls.',
      rows: scatterRows,
      height: 300,
      x: {
        type: 'linear',
        pad: 0.06,
        value: function (r) { return paceValue(r.pace_s_per_km); },
        tickFormat: fmtPaceAxis
      },
      y: { fmt: axisNum, zero: false },
      hover: 'mark',
      layers: [{
        type: 'dots',
        radius: 4.5,
        value: function (r) { return r.avg_hr; },
        colorFor: function (r) { return (GRADE_COLORS[r.grade] || GRADE_COLORS.moderate)(); },
        shapeFor: function (r) { return GRADE_SHAPES[r.grade] || 'circle'; }
      }],
      legend: [
        { name: 'Easy (Kreis)', color: GRADE_COLORS.easy(), shape: 'dot' },
        { name: 'Moderate (Quadrat)', color: GRADE_COLORS.moderate(), shape: 'rect' },
        { name: 'Hard (Dreieck)', color: GRADE_COLORS.hard(), shape: 'dot' }
      ],
      tooltipTitle: function (r) { return fmtDateFull(r.date); },
      tooltipRows: function (r) {
        return [
          { value: fmtPace(r.pace_s_per_km), label: 'Tempo' },
          { value: r.avg_hr + ' bpm', label: 'Ø Herzfrequenz' },
          { value: fmtDist(r.distance_m), label: 'Distanz' },
          { value: GRADE_NAMES[r.grade] || '–', label: 'Stufe' }
        ];
      },
      table: {
        columns: [
          { label: 'Datum', value: function (r) { return fmtDate(r.date); } },
          { label: 'Tempo', numeric: true, value: function (r) { return fmtPace(r.pace_s_per_km); } },
          { label: 'Ø HF', numeric: true, value: function (r) { return r.avg_hr + ' bpm'; } },
          { label: 'Distanz', numeric: true, value: function (r) { return fmtDist(r.distance_m); } },
          { label: 'Stufe', value: function (r) { return GRADE_NAMES[r.grade] || '–'; } }
        ]
      }
    });

    addChart(host, {
      id: 'chart-easy-hr',
      title: 'Herzfrequenz der lockeren Läufe',
      subtitle: 'Nur die als Easy eingestuften Läufe. Sinkt die Kurve bei gleichem Tempo, ' +
        'wächst die Grundlagenausdauer.',
      rows: D.easy_hr || [],
      height: 240,
      x: { type: 'time', value: function (r) { return r.date; } },
      y: { fmt: axisNum, zero: false },
      layers: [
        { type: 'line', value: function (r) { return r.avg_hr; }, color: css('--series-1') }
      ],
      tooltipTitle: function (r) { return fmtDateFull(r.date); },
      tooltipRows: function (r) {
        return [
          { color: css('--series-1'), value: r.avg_hr + ' bpm', label: 'Ø Herzfrequenz' },
          { value: fmtPace(r.pace_s_per_km), label: 'Tempo' },
          { value: fmtDist(r.distance_m), label: 'Distanz' }
        ];
      },
      empty: 'Noch keine als Easy eingestuften Läufe im Zeitraum.',
      table: {
        columns: [
          { label: 'Datum', value: function (r) { return fmtDate(r.date); } },
          { label: 'Ø HF', numeric: true, value: function (r) { return r.avg_hr + ' bpm'; } },
          { label: 'Tempo', numeric: true, value: function (r) { return fmtPace(r.pace_s_per_km); } },
          { label: 'Distanz', numeric: true, value: function (r) { return fmtDist(r.distance_m); } }
        ]
      }
    });

    var warn = D.settings.decoupling_warn_pct || 5;
    addChart(host, {
      id: 'chart-decoupling',
      title: 'Aerobes Decoupling im Long Run',
      subtitle: 'Wie stark die Herzfrequenz in der zweiten Hälfte davonläuft, während das Tempo hält. ' +
        'Unter ' + fmtPercent(warn) + ' gilt die Grundlage als tragfähig.',
      rows: D.decoupling || [],
      height: 240,
      x: { type: 'time', value: function (r) { return r.date; }, pad: 0.04 },
      y: { fmt: function (v) { return fmtPercent(v); }, zero: false },
      hover: 'mark',
      layers: [
        { type: 'rule', rule: warn, name: fmtPercent(warn) + ' Schwelle', color: css('--baseline') },
        { type: 'dots', radius: 5, value: function (r) { return r.decoupling_pct; }, color: css('--series-1') }
      ],
      tooltipTitle: function (r) { return fmtDateFull(r.date); },
      tooltipRows: function (r) {
        return [
          { color: css('--series-1'), value: fmtPercent(r.decoupling_pct, 1), label: 'Decoupling' },
          { value: num(r.first_half_hr, 0) + ' → ' + num(r.second_half_hr, 0) + ' bpm', label: 'HF erste zu zweiter Hälfte' },
          { value: fmtDist(r.distance_m), label: 'Distanz' }
        ];
      },
      empty: 'Noch keine langen Läufe mit auswertbarem Verlauf.',
      table: {
        columns: [
          { label: 'Datum', value: function (r) { return fmtDate(r.date); } },
          { label: 'Decoupling', numeric: true, value: function (r) { return fmtPercent(r.decoupling_pct, 1); } },
          { label: 'HF 1. Hälfte', numeric: true, value: function (r) { return num(r.first_half_hr, 0) + ' bpm'; } },
          { label: 'HF 2. Hälfte', numeric: true, value: function (r) { return num(r.second_half_hr, 0) + ' bpm'; } },
          { label: 'Distanz', numeric: true, value: function (r) { return fmtDist(r.distance_m); } },
          { label: 'Dauer', numeric: true, value: function (r) { return fmtDuration(r.duration_s); } }
        ]
      }
    });
  }

  function renderRecovery() {
    var host = mount('recovery-body');
    if (!host) return;
    var recovery = D.recovery || [];

    addChart(host, {
      id: 'chart-hrv',
      title: 'HRV gegen deinen Normalbereich',
      subtitle: 'Die Fläche ist Garmins persönlicher Referenzbereich. Fällt die Linie mehrere ' +
        'Tage darunter, ist Erholung fällig.',
      rows: recovery,
      height: 260,
      x: { type: 'time', value: function (r) { return r.date; } },
      y: { fmt: axisNum, zero: false },
      layers: [
        {
          type: 'band', color: css('--series-1'),
          low: function (r) { return r.hrv_baseline_low; },
          high: function (r) { return r.hrv_baseline_high; }
        },
        { type: 'line', value: function (r) { return r.hrv; }, color: css('--series-1') }
      ],
      legend: [
        { name: 'HRV letzte Nacht', color: css('--series-1'), shape: 'line' },
        { name: 'Normalbereich', color: css('--series-1'), shape: 'rect' }
      ],
      tooltipTitle: function (r) { return fmtDateFull(r.date); },
      tooltipRows: function (r) {
        return [
          { color: css('--series-1'), value: r.hrv ? num(r.hrv, 0) + ' ms' : '–', label: 'HRV' },
          {
            value: (r.hrv_baseline_low ? num(r.hrv_baseline_low, 0) : '–') + '–' +
              (r.hrv_baseline_high ? num(r.hrv_baseline_high, 0) : '–') + ' ms',
            label: 'Normalbereich'
          }
        ];
      },
      table: {
        columns: [
          { label: 'Datum', value: function (r) { return fmtDate(r.date); } },
          { label: 'HRV', numeric: true, value: function (r) { return r.hrv ? num(r.hrv, 0) + ' ms' : '–'; } },
          { label: 'Untergrenze', numeric: true, value: function (r) { return r.hrv_baseline_low ? num(r.hrv_baseline_low, 0) : '–'; } },
          { label: 'Obergrenze', numeric: true, value: function (r) { return r.hrv_baseline_high ? num(r.hrv_baseline_high, 0) : '–'; } }
        ]
      }
    });

    addChart(host, {
      id: 'chart-rhr',
      title: 'Ruhepuls',
      subtitle: 'Tageswerte grau, der Sieben-Tage-Schnitt als Linie. Der Schnitt zeigt den Trend, ' +
        'die Punkte zeigen die Ausreißer.',
      rows: recovery,
      height: 240,
      x: { type: 'time', value: function (r) { return r.date; } },
      y: { fmt: axisNum, zero: false },
      layers: [
        { type: 'dots', radius: 2.5, value: function (r) { return r.resting_hr; }, color: css('--muted') },
        { type: 'line', value: function (r) { return r.resting_hr_7d; }, color: css('--series-1') }
      ],
      legend: [
        { name: 'Tageswert', color: css('--muted'), shape: 'dot' },
        { name: '7-Tage-Schnitt', color: css('--series-1'), shape: 'line' }
      ],
      tooltipTitle: function (r) { return fmtDateFull(r.date); },
      tooltipRows: function (r) {
        return [
          { color: css('--series-1'), value: r.resting_hr_7d ? num(r.resting_hr_7d, 1) + ' bpm' : '–', label: '7-Tage-Schnitt' },
          { color: css('--muted'), value: r.resting_hr ? num(r.resting_hr, 0) + ' bpm' : '–', label: 'Tageswert' }
        ];
      },
      table: {
        columns: [
          { label: 'Datum', value: function (r) { return fmtDate(r.date); } },
          { label: 'Ruhepuls', numeric: true, value: function (r) { return r.resting_hr ? num(r.resting_hr, 0) + ' bpm' : '–'; } },
          { label: '7-Tage-Schnitt', numeric: true, value: function (r) { return r.resting_hr_7d ? num(r.resting_hr_7d, 1) + ' bpm' : '–'; } }
        ]
      }
    });

    var nights = recovery.slice(-30);
    addChart(host, {
      id: 'chart-sleep',
      title: 'Schlaf nach Phasen',
      subtitle: 'Die letzten 30 Nächte, aufgeteilt in Tief-, Leicht- und REM-Schlaf sowie Wachzeit.',
      rows: nights,
      height: 260,
      maxBar: 18,
      x: {
        type: 'band',
        value: function (r, i) { return i; },
        label: function (r) { return fmtDate(r.date); }
      },
      y: { fmt: function (v) { return num(v / 3600, 0) + ' h'; } },
      hover: 'mark',
      layers: [{
        type: 'stack',
        keys: ['sleep_deep_s', 'sleep_light_s', 'sleep_rem_s', 'sleep_awake_s'],
        colors: [css('--series-1'), css('--series-2'), css('--series-3'), css('--series-4')],
        value: function (r, key) { return r[key]; }
      }],
      legend: [
        { name: 'Tief', color: css('--series-1'), shape: 'rect' },
        { name: 'Leicht', color: css('--series-2'), shape: 'rect' },
        { name: 'REM', color: css('--series-3'), shape: 'rect' },
        { name: 'Wach', color: css('--series-4'), shape: 'rect' }
      ],
      tooltipTitle: function (r) { return fmtDateFull(r.date); },
      tooltipRows: function (r) {
        return [
          { value: fmtHoursMinutes(r.sleep_total_s), label: 'Gesamt' },
          { color: css('--series-1'), value: fmtHoursMinutes(r.sleep_deep_s), label: 'Tief' },
          { color: css('--series-2'), value: fmtHoursMinutes(r.sleep_light_s), label: 'Leicht' },
          { color: css('--series-3'), value: fmtHoursMinutes(r.sleep_rem_s), label: 'REM' },
          { color: css('--series-4'), value: fmtHoursMinutes(r.sleep_awake_s), label: 'Wach' }
        ];
      },
      table: {
        columns: [
          { label: 'Nacht', value: function (r) { return fmtDate(r.date); } },
          { label: 'Gesamt', numeric: true, value: function (r) { return fmtHoursMinutes(r.sleep_total_s); } },
          { label: 'Tief', numeric: true, value: function (r) { return fmtHoursMinutes(r.sleep_deep_s); } },
          { label: 'Leicht', numeric: true, value: function (r) { return fmtHoursMinutes(r.sleep_light_s); } },
          { label: 'REM', numeric: true, value: function (r) { return fmtHoursMinutes(r.sleep_rem_s); } },
          { label: 'Wach', numeric: true, value: function (r) { return fmtHoursMinutes(r.sleep_awake_s); } },
          { label: 'Score', numeric: true, value: function (r) { return r.sleep_score ? num(r.sleep_score, 0) : '–'; } }
        ]
      }
    });

    addChart(host, {
      id: 'chart-vo2',
      title: 'VO₂max',
      subtitle: 'Garmins Schätzung. Sie bewegt sich träge — was zählt, ist die Richtung über Wochen.',
      rows: recovery,
      height: 220,
      x: { type: 'time', value: function (r) { return r.date; } },
      y: { fmt: axisNum, zero: false },
      layers: [
        { type: 'line', value: function (r) { return r.vo2max; }, color: css('--series-1') }
      ],
      tooltipTitle: function (r) { return fmtDateFull(r.date); },
      tooltipRows: function (r) {
        return [{ color: css('--series-1'), value: r.vo2max ? num(r.vo2max, 1) : '–', label: 'VO₂max' }];
      },
      table: {
        columns: [
          { label: 'Datum', value: function (r) { return fmtDate(r.date); } },
          { label: 'VO₂max', numeric: true, value: function (r) { return r.vo2max ? num(r.vo2max, 1) : '–'; } }
        ]
      }
    });
  }

  function renderRuns() {
    var host = mount('runs-body');
    if (!host) return;
    var runs = D.runs || [];
    var chart = addChart(host, {
      id: 'chart-runs',
      title: 'Läufe der letzten ' + (D.settings.runs_window_days || 28) + ' Tage',
      subtitle: runs.length + ' Läufe · ' +
        fmtDist(runs.reduce(function (a, r) { return a + (r.distance_m || 0); }, 0)) + ' gesamt',
      rows: [],
      layers: [],
      hover: false,
      empty: 'Keine Läufe im Zeitraum.',
      table: {
        rows: function () { return runs; },
        columns: [
          { label: 'Datum', value: function (r) { return fmtDateFull(r.date); } },
          { label: 'Lauf', value: function (r) { return r.name || '–'; } },
          { label: 'Distanz', numeric: true, value: function (r) { return fmtDist(r.distance_m); } },
          { label: 'Zeit', numeric: true, value: function (r) { return fmtDuration(r.duration_s); } },
          { label: 'Tempo', numeric: true, value: function (r) { return fmtPace(r.pace_s_per_km); } },
          { label: 'Ø HF', numeric: true, value: function (r) { return r.avg_hr ? r.avg_hr + ' bpm' : '–'; } },
          { label: 'Max HF', numeric: true, value: function (r) { return r.max_hr ? r.max_hr + ' bpm' : '–'; } },
          {
            label: 'Über Schwelle', numeric: true,
            value: function (r) {
              return r.hard_ratio === null || r.hard_ratio === undefined ? '–' : fmtPercent(r.hard_ratio * 100, 1);
            }
          },
          { label: 'Belastung', numeric: true, value: function (r) { return num(r.load, 0); } },
          { label: 'Stufe', value: function (r) { return GRADE_NAMES[r.grade] || '–'; } }
        ]
      }
    });
    chart.toggleTable();
    chart.toggleBtn.hidden = true;
  }

  /* -------------------------------------------------------------- Steuerung */

  function renderAll() {
    /* Modus der Tabellenansichten über den Neuaufbau retten. */
    state.charts.forEach(function (chart) {
      if (chart.spec.id) state.modes[chart.spec.id] = chart.mode;
      if (chart.observer) chart.observer.disconnect();
    });
    state.charts = [];

    renderHeader();
    renderRace();
    renderTiles();
    renderToday();
    renderWeekStrip();
    renderAdvice('today-advice');
    renderPlan();
    renderFitness();
    renderEffort();
    renderRecovery();
    renderRuns();
    drawVisibleCharts();
  }

  function drawVisibleCharts() {
    state.charts.forEach(function (chart) {
      if (chart.mode === 'chart') chart.renderIfVisible();
    });
  }

  function selectTab(name) {
    state.tab = name;
    document.querySelectorAll('.panel').forEach(function (panel) {
      panel.classList.toggle('active', panel.dataset.tab === name);
    });
    document.querySelectorAll('.tabs button').forEach(function (button) {
      button.setAttribute('aria-selected', button.dataset.tab === name ? 'true' : 'false');
    });
    drawVisibleCharts();
  }

  function setUnit(unit) {
    if (unit !== 'km' && unit !== 'mi') return;
    state.unit = unit;
    try { localStorage.setItem(STORAGE_UNIT, unit); } catch (e) { /* egal */ }
    document.querySelectorAll('[data-unit]').forEach(function (button) {
      button.setAttribute('aria-pressed', button.dataset.unit === unit ? 'true' : 'false');
    });
    renderAll();
  }

  function setTheme(theme) {
    if (theme === 'auto') document.documentElement.removeAttribute('data-theme');
    else document.documentElement.setAttribute('data-theme', theme);
    try { localStorage.setItem(STORAGE_THEME, theme); } catch (e) { /* egal */ }
    document.querySelectorAll('[data-theme-set]').forEach(function (button) {
      button.setAttribute('aria-pressed', button.dataset.themeSet === theme ? 'true' : 'false');
    });
    /* Farben kommen aus CSS-Variablen — nach dem Wechsel neu zeichnen. */
    renderAll();
  }

  function boot() {
    document.querySelectorAll('.tabs button').forEach(function (button) {
      button.addEventListener('click', function () { selectTab(button.dataset.tab); });
    });
    document.querySelectorAll('[data-unit]').forEach(function (button) {
      button.addEventListener('click', function () { setUnit(button.dataset.unit); });
      button.setAttribute('aria-pressed', button.dataset.unit === state.unit ? 'true' : 'false');
    });

    var storedTheme = 'auto';
    try { storedTheme = localStorage.getItem(STORAGE_THEME) || 'auto'; } catch (e) { /* egal */ }
    if (storedTheme !== 'auto') document.documentElement.setAttribute('data-theme', storedTheme);
    document.querySelectorAll('[data-theme-set]').forEach(function (button) {
      button.addEventListener('click', function () { setTheme(button.dataset.themeSet); });
      button.setAttribute('aria-pressed', button.dataset.themeSet === storedTheme ? 'true' : 'false');
    });

    renderAll();
    selectTab(state.tab);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
