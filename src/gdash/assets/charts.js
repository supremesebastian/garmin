/* Minimale SVG-Chart-Engine.
 *
 * Kein CDN, keine Abhaengigkeit: die HTML-Datei muss offline funktionieren.
 * Jedes Diagramm bekommt Achsen, Legende, Fadenkreuz-Tooltip und eine
 * Tabellenansicht mit denselben Zahlen — Tooltips ergaenzen, sie sind nie
 * der einzige Weg zu einem Wert.
 */
(function (global) {
  'use strict';

  var NS = 'http://www.w3.org/2000/svg';
  var DAY = 86400000;

  function el(name, attrs, parent) {
    var node = document.createElementNS(NS, name);
    if (attrs) {
      for (var key in attrs) {
        if (attrs[key] === null || attrs[key] === undefined) continue;
        node.setAttribute(key, attrs[key]);
      }
    }
    if (parent) parent.appendChild(node);
    return node;
  }

  function html(name, className, parent) {
    var node = document.createElement(name);
    if (className) node.className = className;
    if (parent) parent.appendChild(node);
    return node;
  }

  /* Serienname und Kategorien kommen aus Garmin-Daten: immer als Text setzen. */
  function text(node, value) {
    node.textContent = value === null || value === undefined ? '' : String(value);
    return node;
  }

  function css(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  function isFiniteNum(v) {
    return typeof v === 'number' && isFinite(v);
  }

  function extent(values) {
    var min = Infinity;
    var max = -Infinity;
    for (var i = 0; i < values.length; i++) {
      var v = values[i];
      if (!isFiniteNum(v)) continue;
      if (v < min) min = v;
      if (v > max) max = v;
    }
    if (min === Infinity) return null;
    return [min, max];
  }

  /* Achsenticks auf runde Zahlen. */
  function niceTicks(min, max, count) {
    if (!isFiniteNum(min) || !isFiniteNum(max)) return [];
    if (min === max) {
      var pad = Math.abs(min) > 1 ? Math.abs(min) * 0.1 : 1;
      min -= pad;
      max += pad;
    }
    var span = max - min;
    var step = Math.pow(10, Math.floor(Math.log(span / count) / Math.LN10));
    var err = span / count / step;
    if (err >= 7.5) step *= 10;
    else if (err >= 3.5) step *= 5;
    else if (err >= 1.5) step *= 2;
    var start = Math.ceil(min / step) * step;
    var out = [];
    for (var v = start; v <= max + step * 1e-6; v += step) {
      out.push(Math.abs(v) < step * 1e-6 ? 0 : v);
    }
    return out;
  }

  function timeTicks(min, max, count) {
    var span = max - min;
    if (!(span > 0)) return [min];
    var steps = [DAY, 2 * DAY, 7 * DAY, 14 * DAY, 28 * DAY, 56 * DAY, 91 * DAY, 182 * DAY, 365 * DAY];
    var target = span / count;
    var step = steps[steps.length - 1];
    for (var i = 0; i < steps.length; i++) {
      if (steps[i] >= target) { step = steps[i]; break; }
    }
    var out = [];
    var first = Math.ceil(min / step) * step;
    for (var t = first; t <= max; t += step) out.push(t);
    if (!out.length) out.push(min, max);
    return out;
  }

  function parseDate(value) {
    if (value instanceof Date) return value.getTime();
    if (typeof value === 'number') return value;
    var s = String(value || '');
    if (!s) return NaN;
    /* Lokale Mitternacht, damit die Achse nicht um eine Zeitzone verrutscht. */
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s);
    if (m) return new Date(+m[1], +m[2] - 1, +m[3]).getTime();
    return new Date(s).getTime();
  }

  var MONTHS = ['Jan', 'Feb', 'Mär', 'Apr', 'Mai', 'Jun', 'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Dez'];

  function shortDate(ms) {
    var d = new Date(ms);
    return d.getDate() + '. ' + MONTHS[d.getMonth()];
  }

  /* ------------------------------------------------------------------ Chart */

  var DEFAULT_MARGIN = { top: 16, right: 20, bottom: 34, left: 52 };

  function Chart(host, spec) {
    this.host = host;
    this.spec = spec;
    this.mode = 'chart';
    this.width = 0;
    this.height = spec.height || 260;
    this.build();
  }

  Chart.prototype.build = function () {
    var self = this;
    var spec = this.spec;
    var card = html('section', 'card chart-card', this.host);
    card.id = spec.id || '';
    this.card = card;

    var head = html('header', 'card-head', card);
    var titles = html('div', 'card-titles', head);
    text(html('h3', 'card-title', titles), spec.title);
    if (spec.subtitle) text(html('p', 'card-sub', titles), spec.subtitle);

    var actions = html('div', 'card-actions', head);
    var toggle = html('button', 'ghost-btn', actions);
    toggle.type = 'button';
    toggle.setAttribute('aria-pressed', 'false');
    text(toggle, 'Tabelle');
    toggle.addEventListener('click', function () { self.toggleTable(); });
    this.toggleBtn = toggle;

    this.legendHost = html('div', 'legend', card);
    this.plotHost = html('div', 'plot', card);
    this.tableHost = html('div', 'table-wrap', card);
    this.tableHost.hidden = true;

    this.tip = html('div', 'tip', this.plotHost);
    this.tip.hidden = true;

    if (window.ResizeObserver) {
      this.observer = new ResizeObserver(function () { self.renderIfVisible(); });
      this.observer.observe(this.plotHost);
    } else {
      window.addEventListener('resize', function () { self.renderIfVisible(); });
    }
  };

  Chart.prototype.toggleTable = function () {
    this.mode = this.mode === 'chart' ? 'table' : 'chart';
    var showTable = this.mode === 'table';
    this.tableHost.hidden = !showTable;
    this.plotHost.hidden = showTable;
    this.legendHost.hidden = showTable;
    this.toggleBtn.setAttribute('aria-pressed', showTable ? 'true' : 'false');
    text(this.toggleBtn, showTable ? 'Diagramm' : 'Tabelle');
    if (showTable) this.renderTable();
    else this.renderIfVisible();
  };

  Chart.prototype.renderIfVisible = function () {
    var width = this.plotHost.clientWidth;
    if (!width) return;   /* verstecktes Tab: spaeter neu versuchen */
    this.width = width;
    this.render();
  };

  Chart.prototype.refresh = function () {
    if (this.mode === 'table') this.renderTable();
    else this.renderIfVisible();
  };

  /* --------------------------------------------------------------- Skalen */

  Chart.prototype.buildScales = function () {
    var spec = this.spec;
    var rows = spec.rows || [];
    var m = Object.assign({}, DEFAULT_MARGIN, spec.margin || {});
    var innerW = Math.max(80, this.width - m.left - m.right);
    var innerH = Math.max(60, this.height - m.top - m.bottom);
    var xType = (spec.x && spec.x.type) || 'band';

    var xs = [];
    if (xType === 'time') {
      for (var i = 0; i < rows.length; i++) xs.push(parseDate(spec.x.value(rows[i], i)));
    } else if (xType === 'linear') {
      for (var j = 0; j < rows.length; j++) xs.push(spec.x.value(rows[j], j));
    }

    var xScale;
    var bandWidth = 0;
    if (xType === 'band') {
      var n = Math.max(1, rows.length);
      var slot = innerW / n;
      bandWidth = Math.min(spec.maxBar || 24, Math.max(2, slot - 4));
      xScale = function (row, i) { return m.left + slot * (i + 0.5); };
      xScale.slot = slot;
    } else {
      var dom = extent(xs) || [0, 1];
      var lo = dom[0];
      var hi = dom[1];
      if (lo === hi) { lo -= DAY; hi += DAY; }
      if (spec.x.pad) {
        var padX = (hi - lo) * spec.x.pad;
        lo -= padX;
        hi += padX;
      }
      xScale = function (row, i) {
        var v = xType === 'time' ? parseDate(spec.x.value(row, i)) : spec.x.value(row, i);
        return m.left + ((v - lo) / (hi - lo)) * innerW;
      };
      xScale.domain = [lo, hi];
      xScale.at = function (v) { return m.left + ((v - lo) / (hi - lo)) * innerW; };
      xScale.invert = function (px) { return lo + ((px - m.left) / innerW) * (hi - lo); };
    }

    /* y-Domain aus allen Layern. */
    var values = [];
    (spec.layers || []).forEach(function (layer) {
      rows.forEach(function (row, i) {
        if (layer.type === 'stack') {
          var total = 0;
          layer.keys.forEach(function (k) {
            var v = layer.value(row, k, i);
            if (isFiniteNum(v)) total += v;
          });
          values.push(total);
          values.push(0);
        } else if (layer.type === 'band') {
          values.push(layer.low(row, i), layer.high(row, i));
        } else if (typeof layer.value === 'function') {
          values.push(layer.value(row, i));
        }
      });
      if (isFiniteNum(layer.rule)) values.push(layer.rule);
    });
    if (isFiniteNum(spec.y && spec.y.min)) values.push(spec.y.min);
    if (isFiniteNum(spec.y && spec.y.max)) values.push(spec.y.max);

    var yDom = extent(values) || [0, 1];
    var yLo = yDom[0];
    var yHi = yDom[1];
    if (spec.y && spec.y.zero !== false && yLo > 0 && !(spec.y && spec.y.tight)) yLo = 0;
    if (yLo === yHi) { yLo -= 1; yHi += 1; }
    var padY = (yHi - yLo) * 0.08;
    if (!(spec.y && spec.y.tight === false)) { yHi += padY; }
    if (spec.y && spec.y.padLow !== false && yLo !== 0) yLo -= padY;
    if (isFiniteNum(spec.y && spec.y.min)) yLo = spec.y.min;
    if (isFiniteNum(spec.y && spec.y.max)) yHi = spec.y.max;

    var yScale = function (v) {
      return m.top + innerH - ((v - yLo) / (yHi - yLo)) * innerH;
    };
    yScale.domain = [yLo, yHi];
    var invertY = (spec.y && spec.y.invert) === true;
    if (invertY) {
      yScale = function (v) { return m.top + ((v - yLo) / (yHi - yLo)) * innerH; };
      yScale.domain = [yLo, yHi];
    }

    return { m: m, innerW: innerW, innerH: innerH, x: xScale, y: yScale, xType: xType, bandWidth: bandWidth };
  };

  /* ------------------------------------------------------------- Rendering */

  Chart.prototype.render = function () {
    var spec = this.spec;
    var rows = spec.rows || [];
    if (this.svg) this.svg.remove();
    this.tip.hidden = true;

    var svg = el('svg', {
      width: this.width,
      height: this.height,
      viewBox: '0 0 ' + this.width + ' ' + this.height,
      role: 'img',
      'aria-label': spec.title
    });
    this.plotHost.insertBefore(svg, this.tip);
    this.svg = svg;

    if (!rows.length) {
      text(html('p', 'empty', this.plotHost), spec.empty || 'Noch keine Daten.');
      return;
    }

    var s = this.buildScales();
    this.scales = s;
    var grid = css('--gridline');
    var axis = css('--baseline');
    var muted = css('--muted');
    var surface = css('--surface-1');

    /* y-Gitter und Ticks */
    var yTicks = niceTicks(s.y.domain[0], s.y.domain[1], spec.yTickCount || 4);
    var yFmt = (spec.y && spec.y.fmt) || function (v) { return String(Math.round(v)); };
    /* Die Schrittweite geht an den Formatierer: enge Skalen brauchen
     * Nachkommastellen, sonst stehen zweimal dieselben Ticks da. */
    var yStep = yTicks.length > 1 ? Math.abs(yTicks[1] - yTicks[0]) : NaN;
    yTicks.forEach(function (t) {
      var py = s.y(t);
      el('line', { x1: s.m.left, x2: s.m.left + s.innerW, y1: py, y2: py, stroke: grid, 'stroke-width': 1 }, svg);
      var label = el('text', { x: s.m.left - 8, y: py + 4, 'text-anchor': 'end', class: 'tick' }, svg);
      label.setAttribute('fill', muted);
      text(label, yFmt(t, yStep));
    });

    /* Nulllinie hervorheben, wo sie Bedeutung hat */
    if (s.y.domain[0] < 0 && s.y.domain[1] > 0) {
      var zeroY = s.y(0);
      el('line', { x1: s.m.left, x2: s.m.left + s.innerW, y1: zeroY, y2: zeroY, stroke: axis, 'stroke-width': 1 }, svg);
    }

    /* Basislinie */
    el('line', {
      x1: s.m.left, x2: s.m.left + s.innerW,
      y1: s.m.top + s.innerH, y2: s.m.top + s.innerH,
      stroke: axis, 'stroke-width': 1
    }, svg);

    this.renderXAxis(svg, s, muted);

    var self = this;
    (spec.layers || []).forEach(function (layer) {
      self.renderLayer(svg, s, layer, surface);
    });

    this.renderLegend();
    this.attachPointer(svg, s);
  };

  Chart.prototype.renderXAxis = function (svg, s, muted) {
    var spec = this.spec;
    var rows = spec.rows || [];
    var baseY = s.m.top + s.innerH + 16;

    if (s.xType === 'band') {
      var minGap = 62;
      var every = Math.ceil(rows.length / Math.max(2, Math.floor(s.innerW / 74)));
      var lastX = -Infinity;
      rows.forEach(function (row, i) {
        var isLast = i === rows.length - 1;
        if (i % every !== 0 && !isLast) return;
        var px = s.x(row, i);
        /* Das erzwungene letzte Label darf nicht ins vorige laufen. */
        if (px - lastX < minGap) return;
        lastX = px;
        var label = el('text', { x: px, y: baseY, 'text-anchor': 'middle', class: 'tick' }, svg);
        label.setAttribute('fill', muted);
        text(label, spec.x.label(row, i));
      });
      return;
    }

    var ticks = s.xType === 'time'
      ? timeTicks(s.x.domain[0], s.x.domain[1], Math.max(2, Math.floor(s.innerW / 96)))
      : niceTicks(s.x.domain[0], s.x.domain[1], Math.max(2, Math.floor(s.innerW / 96)));
    var fmt = (spec.x && spec.x.tickFormat) || (s.xType === 'time' ? shortDate : function (v) { return String(Math.round(v)); });
    ticks.forEach(function (t) {
      var px = s.x.at(t);
      if (px < s.m.left - 1 || px > s.m.left + s.innerW + 1) return;
      var label = el('text', { x: px, y: baseY, 'text-anchor': 'middle', class: 'tick' }, svg);
      label.setAttribute('fill', muted);
      text(label, fmt(t));
    });
  };

  Chart.prototype.renderLayer = function (svg, s, layer, surface) {
    var rows = this.spec.rows || [];
    var color = layer.color;

    if (layer.type === 'rule') {
      var y = s.y(layer.rule);
      el('line', {
        x1: s.m.left, x2: s.m.left + s.innerW, y1: y, y2: y,
        stroke: layer.color || css('--baseline'), 'stroke-width': 1
      }, svg);
      if (layer.name) {
        var t = el('text', { x: s.m.left + s.innerW, y: y - 6, 'text-anchor': 'end', class: 'tick' }, svg);
        t.setAttribute('fill', css('--muted'));
        text(t, layer.name);
      }
      return;
    }

    if (layer.type === 'band') {
      var upper = [];
      var lower = [];
      rows.forEach(function (row, i) {
        var lo = layer.low(row, i);
        var hi = layer.high(row, i);
        if (!isFiniteNum(lo) || !isFiniteNum(hi)) return;
        var px = s.x(row, i);
        upper.push(px + ',' + s.y(hi));
        lower.push(px + ',' + s.y(lo));
      });
      if (upper.length > 1) {
        el('polygon', {
          points: upper.concat(lower.reverse()).join(' '),
          fill: color, 'fill-opacity': 0.14, stroke: 'none'
        }, svg);
      }
      return;
    }

    if (layer.type === 'stack') {
      var slot = s.x.slot || (s.innerW / Math.max(1, rows.length));
      var barW = Math.min(this.spec.maxBar || 24, Math.max(2, slot - 4));
      var self = this;
      rows.forEach(function (row, i) {
        var cx = s.x(row, i);
        var acc = 0;
        layer.keys.forEach(function (key, ki) {
          var v = layer.value(row, key, i);
          if (!isFiniteNum(v) || v <= 0) return;
          var y0 = s.y(acc);
          var y1 = s.y(acc + v);
          acc += v;
          var h = Math.max(0, y0 - y1);
          /* 2px Flaeche in Oberflaechenfarbe trennt die Segmente. */
          var gap = ki === 0 ? 0 : 2;
          var rect = el('rect', {
            x: cx - barW / 2, y: y1, width: barW,
            height: Math.max(0, h - gap),
            fill: layer.colors[ki], rx: 0
          }, svg);
          rect.dataset.stackKey = key;
          self.markHit(rect, i);
        });
      });
      return;
    }

    if (layer.type === 'bars') {
      var slotB = s.x.slot || (s.innerW / Math.max(1, rows.length));
      var wB = Math.min(this.spec.maxBar || 24, Math.max(2, slotB - 4));
      var base = s.y(Math.max(0, s.y.domain[0]));
      var selfB = this;
      rows.forEach(function (row, i) {
        var v = layer.value(row, i);
        if (!isFiniteNum(v)) return;
        var py = s.y(v);
        var top = Math.min(py, base);
        var h = Math.abs(base - py);
        var fill = layer.colorFor ? layer.colorFor(row, i) : color;
        /* 4px gerundetes Datenende, quadratisch an der Basislinie. */
        var r = Math.min(4, wB / 2, h);
        var x0 = s.x(row, i) - wB / 2;
        var path = h <= r
          ? 'M' + x0 + ',' + top + 'h' + wB + 'v' + h + 'h' + (-wB) + 'Z'
          : 'M' + x0 + ',' + (top + h) + 'V' + (top + r) +
            'a' + r + ',' + r + ' 0 0 1 ' + r + ',' + (-r) +
            'h' + (wB - 2 * r) +
            'a' + r + ',' + r + ' 0 0 1 ' + r + ',' + r +
            'V' + (top + h) + 'Z';
        var node = el('path', { d: path, fill: fill }, svg);
        selfB.markHit(node, i);
      });
      return;
    }

    if (layer.type === 'dots') {
      var selfD = this;
      rows.forEach(function (row, i) {
        var v = layer.value(row, i);
        if (!isFiniteNum(v)) return;
        var fill = layer.colorFor ? layer.colorFor(row, i) : color;
        var cx = s.x(row, i);
        var cy = s.y(v);
        var shape = layer.shapeFor ? layer.shapeFor(row, i) : 'circle';
        var node = selfD.drawMark(svg, shape, cx, cy, layer.radius || 4, fill, surface);
        selfD.markHit(node, i);
      });
      return;
    }

    /* line / area */
    var points = [];
    var segments = [];
    rows.forEach(function (row, i) {
      var v = layer.value(row, i);
      if (!isFiniteNum(v)) {
        if (points.length) segments.push(points);
        points = [];
        return;
      }
      points.push([s.x(row, i), s.y(v)]);
    });
    if (points.length) segments.push(points);

    if (layer.type === 'area') {
      var baseline = s.y(Math.max(s.y.domain[0], 0));
      segments.forEach(function (seg) {
        if (seg.length < 2) return;
        var d = 'M' + seg.map(function (p) { return p[0] + ',' + p[1]; }).join('L') +
          'L' + seg[seg.length - 1][0] + ',' + baseline + 'L' + seg[0][0] + ',' + baseline + 'Z';
        el('path', { d: d, fill: color, 'fill-opacity': 0.10, stroke: 'none' }, svg);
      });
    }

    segments.forEach(function (seg) {
      if (seg.length === 1) {
        el('circle', { cx: seg[0][0], cy: seg[0][1], r: 4, fill: color }, svg);
        return;
      }
      el('path', {
        d: 'M' + seg.map(function (p) { return p[0] + ',' + p[1]; }).join('L'),
        fill: 'none', stroke: color, 'stroke-width': 2,
        'stroke-linejoin': 'round', 'stroke-linecap': 'round'
      }, svg);
    });

    /* Endmarker mit 2px Ring in Oberflaechenfarbe */
    if (layer.endDot !== false && segments.length) {
      var lastSeg = segments[segments.length - 1];
      var last = lastSeg[lastSeg.length - 1];
      el('circle', { cx: last[0], cy: last[1], r: 4, fill: color, stroke: surface, 'stroke-width': 2 }, svg);
    }
  };

  Chart.prototype.drawMark = function (svg, shape, cx, cy, r, fill, surface) {
    if (shape === 'square') {
      return el('rect', {
        x: cx - r, y: cy - r, width: r * 2, height: r * 2,
        fill: fill, stroke: surface, 'stroke-width': 2
      }, svg);
    }
    if (shape === 'triangle') {
      var h = r * 1.6;
      return el('polygon', {
        points: cx + ',' + (cy - h) + ' ' + (cx + h) + ',' + (cy + h * 0.8) + ' ' + (cx - h) + ',' + (cy + h * 0.8),
        fill: fill, stroke: surface, 'stroke-width': 2
      }, svg);
    }
    return el('circle', { cx: cx, cy: cy, r: r, fill: fill, stroke: surface, 'stroke-width': 2 }, svg);
  };

  Chart.prototype.markHit = function (node, index) {
    var self = this;
    node.style.cursor = 'pointer';
    node.addEventListener('pointerenter', function (ev) { self.showTip(index, ev); });
    node.addEventListener('pointerleave', function () { self.hideTip(); });
  };

  /* --------------------------------------------------------------- Legende */

  Chart.prototype.renderLegend = function () {
    var items = this.spec.legend || [];
    this.legendHost.textContent = '';
    if (items.length < 2) { this.legendHost.hidden = true; return; }
    this.legendHost.hidden = false;
    var host = this.legendHost;
    items.forEach(function (item) {
      var row = html('span', 'legend-item', host);
      var key = html('span', 'legend-key legend-' + (item.shape || 'line'), row);
      key.style.background = item.color;
      text(html('span', 'legend-label', row), item.name);
    });
  };

  /* --------------------------------------------------------------- Tooltip */

  Chart.prototype.attachPointer = function (svg, s) {
    var self = this;
    var spec = this.spec;
    if (spec.hover === false) return;

    if (spec.hover === 'mark') return;  /* Marken tragen ihren Tooltip selbst */

    var overlay = el('rect', {
      x: s.m.left, y: s.m.top, width: s.innerW, height: s.innerH,
      fill: 'transparent', style: 'cursor:crosshair'
    }, svg);
    this.crosshair = el('line', {
      y1: s.m.top, y2: s.m.top + s.innerH,
      stroke: css('--baseline'), 'stroke-width': 1, visibility: 'hidden'
    }, svg);

    overlay.addEventListener('pointermove', function (ev) {
      var rect = svg.getBoundingClientRect();
      var px = ev.clientX - rect.left;
      var index = self.nearestIndex(px, s);
      if (index < 0) return;
      var cx = s.x(spec.rows[index], index);
      self.crosshair.setAttribute('x1', cx);
      self.crosshair.setAttribute('x2', cx);
      self.crosshair.setAttribute('visibility', 'visible');
      self.showTip(index, ev);
    });
    overlay.addEventListener('pointerleave', function () {
      self.crosshair.setAttribute('visibility', 'hidden');
      self.hideTip();
    });
  };

  Chart.prototype.nearestIndex = function (px, s) {
    var rows = this.spec.rows || [];
    var best = -1;
    var bestDist = Infinity;
    for (var i = 0; i < rows.length; i++) {
      var d = Math.abs(s.x(rows[i], i) - px);
      if (d < bestDist) { bestDist = d; best = i; }
    }
    return best;
  };

  Chart.prototype.showTip = function (index, ev) {
    var spec = this.spec;
    var row = (spec.rows || [])[index];
    if (!row) return;
    var tip = this.tip;
    tip.textContent = '';
    tip.hidden = false;

    text(html('div', 'tip-head', tip), spec.tooltipTitle ? spec.tooltipTitle(row, index) : '');
    var rowsOut = spec.tooltipRows ? spec.tooltipRows(row, index) : [];
    rowsOut.forEach(function (entry) {
      if (!entry) return;
      var line = html('div', 'tip-row', tip);
      var key = html('span', 'tip-key', line);
      if (entry.color) key.style.background = entry.color;
      else key.style.visibility = 'hidden';
      text(html('span', 'tip-value', line), entry.value);
      text(html('span', 'tip-label', line), entry.label);
    });

    var hostRect = this.plotHost.getBoundingClientRect();
    var left = ev.clientX - hostRect.left + 14;
    var top = ev.clientY - hostRect.top + 14;
    if (left + tip.offsetWidth > hostRect.width) left = hostRect.width - tip.offsetWidth - 4;
    if (top + tip.offsetHeight > hostRect.height) top = hostRect.height - tip.offsetHeight - 4;
    tip.style.left = Math.max(0, left) + 'px';
    tip.style.top = Math.max(0, top) + 'px';
  };

  Chart.prototype.hideTip = function () {
    this.tip.hidden = true;
  };

  /* -------------------------------------------------------------- Tabelle */

  Chart.prototype.renderTable = function () {
    var spec = this.spec;
    var host = this.tableHost;
    host.textContent = '';
    var columns = (spec.table && spec.table.columns) || [];
    var rows = (spec.table && spec.table.rows ? spec.table.rows() : spec.rows) || [];
    if (!columns.length || !rows.length) {
      text(html('p', 'empty', host), 'Keine Werte.');
      return;
    }
    var table = html('table', 'data-table', host);
    var thead = html('thead', null, table);
    var hrow = html('tr', null, thead);
    columns.forEach(function (col) {
      var th = html('th', col.numeric ? 'num' : null, hrow);
      text(th, col.label);
    });
    var tbody = html('tbody', null, table);
    rows.forEach(function (row, i) {
      var tr = html('tr', null, tbody);
      columns.forEach(function (col) {
        var td = html('td', col.numeric ? 'num' : null, tr);
        text(td, col.value(row, i));
      });
    });
  };

  /* ------------------------------------------------------------ Sparkline */

  function sparkline(host, values, options) {
    options = options || {};
    var w = options.width || 96;
    var h = options.height || 28;
    host.textContent = '';
    var present = values.filter(isFiniteNum);
    if (present.length < 2) return;

    var svg = el('svg', { width: w, height: h, viewBox: '0 0 ' + w + ' ' + h, 'aria-hidden': 'true' }, host);
    var dom = extent(values);
    var lo = dom[0];
    var hi = dom[1];
    if (lo === hi) { lo -= 1; hi += 1; }
    var stepX = w / Math.max(1, values.length - 1);
    var pad = 4;
    var points = [];
    values.forEach(function (v, i) {
      if (!isFiniteNum(v)) return;
      points.push([i * stepX, pad + (h - 2 * pad) * (1 - (v - lo) / (hi - lo))]);
    });
    if (points.length < 2) return;

    el('path', {
      d: 'M' + points.map(function (p) { return p[0].toFixed(1) + ',' + p[1].toFixed(1); }).join('L'),
      fill: 'none',
      stroke: options.muted || css('--muted'),
      'stroke-width': 1.5,
      'stroke-linecap': 'round',
      'stroke-linejoin': 'round'
    }, svg);

    /* Der aktuelle Punkt traegt die Akzentfarbe. */
    var last = points[points.length - 1];
    el('circle', {
      cx: last[0], cy: last[1], r: 2.5,
      fill: options.accent || css('--series-1'),
      stroke: css('--surface-1'), 'stroke-width': 1.5
    }, svg);
  }

  global.Charts = {
    Chart: Chart,
    sparkline: sparkline,
    el: el,
    html: html,
    text: text,
    css: css,
    parseDate: parseDate,
    shortDate: shortDate,
    niceTicks: niceTicks,
    isFiniteNum: isFiniteNum
  };
})(window);
