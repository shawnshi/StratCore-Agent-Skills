async function domExtractSlide(idx, tabIndex) {
  const slideSel = document.querySelector('#deck > section.slide') ? '#deck > section.slide:not(.is-print-clone)' : '.slide:not(.is-print-clone)';
  const slides = Array.from(document.querySelectorAll(slideSel));
  const sl = slides[idx];
  if (!sl) return null;

  let _colorCanvasCtx = null;
  function parseRgb(str) {
    if (!str || str === 'none' || str === 'transparent') return null;
    const m = str.match(/rgba?\(\s*([\d.]+)\s*[,\s]\s*([\d.]+)\s*[,\s]\s*([\d.]+)(?:\s*[,/]\s*([\d.]+%?))?\s*\)/i);
    if (m) {
      let a = 1;
      if (m[4] !== undefined) {
        a = m[4].endsWith('%') ? parseFloat(m[4]) / 100 : Number(m[4]);
      }
      return {
        r: Math.max(0, Math.min(255, Number(m[1]))),
        g: Math.max(0, Math.min(255, Number(m[2]))),
        b: Math.max(0, Math.min(255, Number(m[3]))),
        a: Math.max(0, Math.min(1, Number.isNaN(a) ? 1 : a)),
      };
    }
    const sm = str.match(/color\(\s*srgb\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)(?:\s*\/\s*([\d.]+%?))?\s*\)/i);
    if (sm) {
      let a = 1;
      if (sm[4] !== undefined) {
        a = sm[4].endsWith('%') ? parseFloat(sm[4]) / 100 : Number(sm[4]);
      }
      return {
        r: Math.max(0, Math.min(255, Number(sm[1]) * 255)),
        g: Math.max(0, Math.min(255, Number(sm[2]) * 255)),
        b: Math.max(0, Math.min(255, Number(sm[3]) * 255)),
        a: Math.max(0, Math.min(1, Number.isNaN(a) ? 1 : a)),
      };
    }
    try {
      if (!_colorCanvasCtx) {
        const c = document.createElement('canvas');
        c.width = 1;
        c.height = 1;
        _colorCanvasCtx = c.getContext('2d', { willReadFrequently: true });
      }
      _colorCanvasCtx.clearRect(0, 0, 1, 1);
      _colorCanvasCtx.fillStyle = 'rgba(0,0,0,0)';
      _colorCanvasCtx.fillStyle = str;
      _colorCanvasCtx.fillRect(0, 0, 1, 1);
      const px = _colorCanvasCtx.getImageData(0, 0, 1, 1).data;
      if (px[3] === 0 && !str.includes('0)')) return null;
      return { r: px[0], g: px[1], b: px[2], a: px[3] / 255 };
    } catch (_) {
      return null;
    }
  }

  function colorDist(a, b) {
    if (!a || !b) return 9999;
    return Math.hypot(a.r - b.r, a.g - b.g, a.b - b.b);
  }

  function rgbToHex(rgb) {
    if (!rgb) return null;
    const to2 = (v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0');
    return `${to2(rgb.r)}${to2(rgb.g)}${to2(rgb.b)}`.toUpperCase();
  }

  function rgbLum(rgb) {
    if (!rgb) return 0;
    return 0.299 * rgb.r + 0.587 * rgb.g + 0.114 * rgb.b;
  }

  const probe = document.createElement('div');
  probe.style.cssText = 'position:absolute;left:-9999px;top:-9999px;width:1px;height:1px;visibility:hidden;pointer-events:none;';
  document.body.appendChild(probe);
  function resolveTokenRgb(varName) {
    probe.style.color = '';
    probe.style.color = `var(${varName})`;
    return parseRgb(getComputedStyle(probe).color);
  }
  const tokenRefs = {
    tx1: resolveTokenRgb('--text-primary'),
    tx2: resolveTokenRgb('--text-muted') || resolveTokenRgb('--text-secondary'),
    bg1: resolveTokenRgb('--bg-primary'),
    bg2: resolveTokenRgb('--svg-card') || resolveTokenRgb('--bg-secondary'),
    accent1: resolveTokenRgb('--accent'),
    accent2: resolveTokenRgb('--accent-secondary'),
    accent3: resolveTokenRgb('--accent-indigo'),
    accent4: resolveTokenRgb('--accent-amber'),
    accent5: resolveTokenRgb('--accent-rose'),
  };
  probe.remove();
  const slideIsDark = tokenRefs.bg1 ? rgbLum(tokenRefs.bg1) < 128 : true;

  function classifyColor(el, rgb, fallbackRole) {
    const cls = el && el.classList ? el.classList : null;
    if (cls) {
      if (cls.contains('t-accent') || cls.contains('c-metric-hammer') || cls.contains('c-metric-hammer-sm') || cls.contains('c-hammer-mega') || cls.contains('kpi-value')) return 'accent1';
      if (cls.contains('t-indigo')) return 'accent3';
      if (cls.contains('t-amber') || cls.contains('is-amber')) return 'accent4';
      if (cls.contains('t-rose') || cls.contains('is-rose')) return 'accent5';
      if (cls.contains('t-muted')) return 'tx2';
      if (cls.contains('t-secondary') || cls.contains('t-primary')) return 'tx1';
    }
    if (!rgb || rgb.a < 0.05) return fallbackRole;
    let bestRole = fallbackRole;
    let bestDist = 72;
    for (const [role, ref] of Object.entries(tokenRefs)) {
      if (!ref) continue;
      const d = colorDist(rgb, ref);
      if (d < bestDist) {
        bestDist = d;
        bestRole = role;
      }
    }
    return bestRole;
  }

  function isVisible(el) {
    if (!el || el.nodeType !== 1) return false;
    if (el.hasAttribute('hidden') || el.inert) return false;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) < 0.05) return false;
    const r = el.getBoundingClientRect();
    return r.width >= 2 && r.height >= 2;
  }

  const STRUCTURAL_SELECTOR = '.slide, .canvas-card, .stage-open, header, footer, main, .c-header, .meta-row, .is-grid-split, .is-grid-biostat, .c-bento-grid, .c-staircase-grid, .space-y-2, .space-y-3, .space-y-4, .flex, .grid, .c-tabs-bar, .c-tab-panels, .c-tab-panel';
  const CARD_CLASSES = new Set([
    'surface-card', 'surface-elevated', 'surface-highlight', 'bento-cell',
    'c-case-card', 'c-open-row', 'c-pitch-bad', 'c-pitch-good',
    'c-staircase-col', 'c-muted-item', 'eyebrow-pill', 'c-badge',
    'c-reveal-kicker', 'callout', 'c-demo-step'
  ]);
  const ATOMIC_VISUAL_SELECTOR = '.c-live-demo, .svg-stage, svg:not(.lucide)';
  const SKIP_TAGS = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'FOOTER']);

  function hasCardClass(el) {
    if (!el.classList) return false;
    for (const c of el.classList) {
      if (CARD_CLASSES.has(c)) return true;
    }
    return false;
  }

  function hasVisibleChrome(el) {
    if (hasCardClass(el)) return true;
    if (el.matches(STRUCTURAL_SELECTOR)) return false;
    const cs = getComputedStyle(el);
    const bg = parseRgb(cs.backgroundColor);
    const hasBg = bg && bg.a > 0.06 && colorDist(bg, tokenRefs.bg1) > 10;
    const hasGrad = cs.backgroundImage && cs.backgroundImage !== 'none' && cs.backgroundImage.includes('gradient');
    const bw = Math.max(
      parseFloat(cs.borderTopWidth) || 0,
      parseFloat(cs.borderRightWidth) || 0,
      parseFloat(cs.borderBottomWidth) || 0,
      parseFloat(cs.borderLeftWidth) || 0
    );
    const bc = parseRgb(cs.borderTopColor || cs.borderColor);
    const hasBorder = bw >= 0.8 && bc && bc.a > 0.08;
    return Boolean(hasBg || hasGrad || hasBorder);
  }

  function hasComplexDescendants(el) {
    const elBg = parseRgb(getComputedStyle(el).backgroundColor);
    for (const desc of el.querySelectorAll('*')) {
      if (!isVisible(desc)) continue;
      if (desc.matches(ATOMIC_VISUAL_SELECTOR) || desc.tagName === 'TABLE' || desc.tagName === 'IMG') {
        if (desc.tagName.toLowerCase() === 'svg') {
          const sr = desc.getBoundingClientRect();
          if (sr.width < 60 && sr.height < 40) continue;
        }
        return true;
      }
      if (hasCardClass(desc)) return true;
      const dcs = getComputedStyle(desc);
      if (dcs.display !== 'inline' && !dcs.display.startsWith('inline-') && hasVisibleChrome(desc)) {
        const dBg = parseRgb(dcs.backgroundColor);
        if (dBg && dBg.a >= 0.35 && (!elBg || colorDist(dBg, elBg) > 18)) {
          return true;
        }
      }
    }
    return false;
  }

  function hasDirectText(el) {
    for (const n of el.childNodes) {
      if (n.nodeType === 3 && n.nodeValue && n.nodeValue.trim().length > 0) return true;
    }
    return false;
  }

  const BLOCK_TAGS = new Set(['H1', 'H2', 'H3', 'H4', 'H5', 'H6', 'P', 'LI', 'UL', 'OL', 'BLOCKQUOTE', 'DIV', 'SECTION']);
  function isLeafTextElement(el) {
    if (el.tagName === 'UL' || el.tagName === 'OL') {
      return !hasComplexDescendants(el);
    }
    if (el.matches('h1, h2, h3, h4, h5, h6, p, li, blockquote, .eyebrow-rule, .kicker-rule, .c-sec-numeral, .c-hammer-mega, .c-metric-hammer, .c-metric-hammer-sm, .kpi-value, .kpi-label, .kpi-sub, .c-quote-monument')) {
      return !hasComplexDescendants(el);
    }
    if (!hasDirectText(el)) return false;
    for (const ch of el.children) {
      if (BLOCK_TAGS.has(ch.tagName) || ch.matches(ATOMIC_VISUAL_SELECTOR) || ch.tagName === 'TABLE' || ch.tagName === 'IMG') {
        return false;
      }
    }
    return true;
  }

  function collectRuns(rootEl, defaultColorRole, useLiteralColors = false) {
    const runs = [];
    const blockBreakTags = new Set(['H1', 'H2', 'H3', 'H4', 'H5', 'H6', 'P', 'LI', 'DIV', 'BR']);

    function pushText(txt, styleEl, isBullet) {
      const cleaned = txt.replace(/[ \t\r\n]+/g, ' ');
      if (!cleaned.trim()) return;
      const cs = getComputedStyle(styleEl);
      const fw = parseInt(cs.fontWeight, 10) || 400;
      const fsPx = parseFloat(cs.fontSize) || 18;
      const rgb = parseRgb(cs.color);
      const cRole = classifyColor(styleEl, rgb, defaultColorRole);
      const align = cs.textAlign === 'center' ? 'center' : (cs.textAlign === 'right' || cs.textAlign === 'end') ? 'right' : 'left';
      const runObj = {
        text: cleaned,
        bold: fw >= 600,
        fontSizePx: fsPx,
        colorRole: cRole,
        bullet: Boolean(isBullet),
        align,
        breakAfter: false,
      };
      if (useLiteralColors && rgb && rgb.a >= 0.05) {
        const hex = rgbToHex(rgb);
        if (hex) runObj.colorHex = hex;
      }
      runs.push(runObj);
    }

    function markBreak(spaceAfterPt) {
      if (runs.length > 0) {
        runs[runs.length - 1].breakAfter = true;
        if (spaceAfterPt && spaceAfterPt > 0) {
          runs[runs.length - 1].paraSpaceAfterPt = spaceAfterPt;
        }
      }
    }

    function visit(node, inLi) {
      if (node.nodeType === 3) {
        pushText(node.nodeValue || '', node.parentElement || rootEl, inLi);
        return;
      }
      if (node.nodeType !== 1 || !isVisible(node)) return;
      const tag = node.tagName;
      if (tag === 'BR') {
        markBreak(0);
        return;
      }
      if (tag === 'SVG' || node.classList.contains('visually-hidden')) return;

      const parentCs = node.parentElement ? getComputedStyle(node.parentElement) : null;
      const inRowFlex = Boolean(parentCs && parentCs.display.includes('flex') && !parentCs.flexDirection.startsWith('column'));
      const isBlk = !inRowFlex && (blockBreakTags.has(tag) || (node.classList && (
        node.classList.contains('item-title') || node.classList.contains('item-desc') ||
        node.classList.contains('case-name') || node.classList.contains('case-scene') || node.classList.contains('case-result') ||
        node.classList.contains('kpi-value') || node.classList.contains('kpi-label') || node.classList.contains('kpi-sub')
      )));
      const nextLi = inLi || tag === 'LI';
      const beforeLen = runs.length;
      for (const ch of node.childNodes) {
        visit(ch, nextLi);
      }
      if (inRowFlex && runs.length > beforeLen && node.nextElementSibling) {
        const last = runs[runs.length - 1];
        if (!last.text.endsWith(' ') && !last.breakAfter) last.text += ' ';
      }
      if (isBlk && runs.length > beforeLen) {
        let gapPt = 0;
        if (node.nextElementSibling && isVisible(node.nextElementSibling)) {
          const r1 = node.getBoundingClientRect();
          const r2 = node.nextElementSibling.getBoundingClientRect();
          if (r2.top > r1.bottom) gapPt = Math.min(18, Math.round((r2.top - r1.bottom) * 0.5));
        }
        markBreak(gapPt);
      }
    }

    visit(rootEl, rootEl.tagName === 'LI');
    if (runs.length > 0) {
      runs[runs.length - 1].breakAfter = false;
      runs[0].text = runs[0].text.replace(/^\s+/, '');
      runs[runs.length - 1].text = runs[runs.length - 1].text.replace(/\s+$/, '');
    }
    return runs.filter(r => r.text.trim().length > 0);
  }

  async function imageToPngDataUri(imgEl) {
    try {
      const nw = imgEl.naturalWidth || 1;
      const nh = imgEl.naturalHeight || 1;
      const scale = Math.min(1, 2400 / Math.max(nw, nh));
      const cw = Math.max(1, Math.round(nw * scale));
      const ch = Math.max(1, Math.round(nh * scale));
      const canvas = document.createElement('canvas');
      canvas.width = cw;
      canvas.height = ch;
      const ctx = canvas.getContext('2d');
      ctx.drawImage(imgEl, 0, 0, cw, ch);
      return canvas.toDataURL('image/png');
    } catch (_) {
      return null;
    }
  }

  async function extractBgStageUri() {
    const hasOverlay = Array.from(sl.querySelectorAll('.keynote-bg-overlay')).some(ov => {
      const ocs = getComputedStyle(ov);
      return ocs.display !== 'none' && ocs.visibility !== 'hidden' && parseFloat(ocs.opacity) >= 0.05;
    });
    const layers = Array.from(sl.querySelectorAll('.keynote-bg-stage, .keynote-bg-dark, .keynote-bg-light'));
    for (const layer of layers) {
      const cs = getComputedStyle(layer);
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) < 0.05) continue;
      const bgImg = cs.backgroundImage || '';
      const m =
        bgImg.match(/url\("(data:image\/[^"]+)"\)/i) ||
        bgImg.match(/url\('(data:image\/[^']+)'\)/i) ||
        bgImg.match(/url\((data:image\/[^)\s]+)\)/i);
      if (!m) continue;
      const rawUri = m[1];
      const rasterized = await new Promise((resolve) => {
        let settled = false;
        const finish = (val) => {
          if (settled) return;
          settled = true;
          resolve(val);
        };
        const timer = setTimeout(() => finish(null), 2000);
        const im = new Image();
        im.onload = () => {
          clearTimeout(timer);
          try {
            let avgLum = slideIsDark ? 20 : 235;
            let allOpaque = true;
            try {
              const sc = document.createElement('canvas');
              sc.width = 32;
              sc.height = 18;
              const sctx = sc.getContext('2d', { willReadFrequently: true });
              sctx.drawImage(im, 0, 0, 32, 18);
              const px = sctx.getImageData(0, 0, 32, 18).data;
              let lumSum = 0;
              let cnt = 0;
              for (let pi = 0; pi < px.length; pi += 4) {
                if (px[pi + 3] < 245) allOpaque = false;
                if (px[pi + 3] >= 16) {
                  lumSum += 0.299 * px[pi] + 0.587 * px[pi + 1] + 0.114 * px[pi + 2];
                  cnt++;
                }
              }
              if (cnt > 0) avgLum = lumSum / cnt;
            } catch (_) {
              allOpaque = false;
            }
            const needsScrim = slideIsDark ? (hasOverlay || avgLum > 75) : (hasOverlay || avgLum < 180);
            if (rawUri.startsWith('data:image/png;')) {
              finish({ uri: rawUri, needsScrim });
              return;
            }
            const c = document.createElement('canvas');
            c.width = rawUri.startsWith('data:image/svg+xml') ? 1920 : Math.min(1920, im.naturalWidth || 1920);
            c.height = rawUri.startsWith('data:image/svg+xml') ? 1080 : Math.min(1080, im.naturalHeight || 1080);
            c.getContext('2d').drawImage(im, 0, 0, c.width, c.height);
            const mime = (rawUri.startsWith('data:image/svg+xml') && allOpaque) ? 'image/jpeg' : 'image/png';
            const uri = mime === 'image/jpeg' ? c.toDataURL('image/jpeg', 0.92) : c.toDataURL('image/png');
            finish({ uri, needsScrim });
          } catch (_) {
            finish(null);
          }
        };
        im.onerror = () => {
          clearTimeout(timer);
          finish(null);
        };
        im.src = rawUri;
      });
      if (rasterized) return rasterized;
    }
    return null;
  }

  function cardRoles(el) {
    const cls = el.classList;
    const isHighlight = cls.contains('surface-highlight') || cls.contains('is-hero') || cls.contains('c-pitch-good') || cls.contains('c-reveal-kicker') || cls.contains('is-accent');
    const isRose = cls.contains('is-rose') || cls.contains('c-pitch-bad');
    const isAmber = cls.contains('is-amber');
    const isIndigo = cls.contains('is-indigo');
    let borderRole = 'tx2';
    if (isRose) borderRole = 'accent5';
    else if (isAmber) borderRole = 'accent4';
    else if (isIndigo) borderRole = 'accent3';
    else if (isHighlight) borderRole = 'accent1';
    return {
      fillRole: 'bg2',
      borderRole,
      isHighlight: Boolean(isHighlight || isRose || isAmber || isIndigo),
    };
  }

  const elements = [];
  let rasterSeq = 0;
  let grpSeq = 0;

  async function walk(el, activeGroupId, inInvertedSurface = false) {
    if (!isVisible(el) || SKIP_TAGS.has(el.tagName)) return;
    if (el.classList && (el.classList.contains('slide-num') || el.classList.contains('visually-hidden') || el.classList.contains('keynote-bg-layer') || el.classList.contains('keynote-bg-overlay'))) {
      return;
    }
    const r = el.getBoundingClientRect();

    // 1. Atomic visual region (.c-live-demo, .svg-stage, or chart <svg>)
    const tagL = el.tagName.toLowerCase();
    const isChartSvg = tagL === 'svg' && !el.classList.contains('lucide') && r.width >= 60 && r.height >= 40;
    if (el.matches('.c-live-demo, .svg-stage') || isChartSvg) {
      const svgEl = tagL === 'svg' ? el : el.querySelector('svg[data-chart-b64]');
      const chartB64 = svgEl ? svgEl.getAttribute('data-chart-b64') : null;
      if (chartB64 && !el.matches('.c-live-demo')) {
        try {
          const stdB64 = chartB64.replace(/-/g, '+').replace(/_/g, '/');
          const bin = atob(stdB64);
          const bytes = Uint8Array.from(bin, c => c.charCodeAt(0));
          const spec = JSON.parse(new TextDecoder('utf-8').decode(bytes));
          const ctype = spec.type || '';
          if (ctype === 'bar_cagr_bridge') {
            const bars = spec.bars || spec.items || [];
            if (bars.length > 0) {
              elements.push({
                kind: 'native_chart',
                chartType: 'bar',
                x: r.left, y: r.top, w: r.width, h: r.height,
                title: spec.cagr_badge || spec.title || '',
                series: [{
                  name: spec.cagr_badge || spec.title || '指标',
                  labels: bars.map(b => String(b.label || '')),
                  values: bars.map(b => Number(b.value) || 0),
                }],
              });
              return;
            }
          } else if (ctype === 'radar_polygon') {
            const axes = spec.axes || [];
            if (axes.length >= 3) {
              const ser = [];
              if (Array.isArray(spec.baseline_scores)) {
                ser.push({ name: spec.baseline_label || '基线', labels: axes, values: spec.baseline_scores.map(v => Number(v) || 0) });
              }
              if (Array.isArray(spec.target_scores)) {
                ser.push({ name: spec.target_label || '目标', labels: axes, values: spec.target_scores.map(v => Number(v) || 0) });
              }
              if (ser.length > 0) {
                elements.push({
                  kind: 'native_chart',
                  chartType: 'radar',
                  x: r.left, y: r.top, w: r.width, h: r.height,
                  title: spec.title || '',
                  series: ser,
                });
                return;
              }
            }
          } else if (ctype === 'kaplan_meier_step') {
            const rawSeries = spec.series || [];
            if (rawSeries.length > 0 && Array.isArray(rawSeries[0].points)) {
              const labels = rawSeries[0].points.map(pt => String(pt[0]));
              const ser = rawSeries.map(s => ({
                name: String(s.name || '队列'),
                labels,
                values: (s.points || []).map(pt => Number(pt[1]) || 0),
              }));
              elements.push({
                kind: 'native_chart',
                chartType: 'line',
                x: r.left, y: r.top, w: r.width, h: r.height,
                title: spec.title || '',
                series: ser,
              });
              return;
            }
          } else if (ctype === 'burndown_chart') {
            const lbls = (spec.labels || spec.days || spec.sprints || []).map(String);
            const actRaw = spec.actual || spec.points || [];
            if (lbls.length >= 2 && actRaw.length > 0) {
              const firstVal = Number(actRaw.find(v => v !== null && v !== undefined) ?? spec.scope_total ?? 100);
              const topScope = spec.scope_total !== undefined && spec.scope_total !== null ? Number(spec.scope_total) : firstVal;
              const idealVals = Array.isArray(spec.ideal) && spec.ideal.length >= 2
                ? lbls.map((_, i) => Number(spec.ideal[i] ?? 0))
                : lbls.map((_, i) => Number((topScope * (1 - i / Math.max(1, lbls.length - 1))).toFixed(1)));
              const validCount = Math.min(lbls.length, actRaw.length);
              const ser = [
                { name: '理想基线', labels: lbls, values: idealVals },
                {
                  name: '实际剩余',
                  labels: lbls.slice(0, validCount),
                  values: actRaw.slice(0, validCount).map(v => (v === null || v === undefined ? null : Number(v))),
                },
              ];
              elements.push({
                kind: 'native_chart',
                chartType: 'line',
                x: r.left, y: r.top, w: r.width, h: r.height,
                title: spec.status_badge || spec.title || '',
                series: ser,
              });
              return;
            }
          } else if (ctype === 'scissors_divergence') {
            const uPts = Array.isArray(spec.upper_points) && spec.upper_points.length > 0
              ? spec.upper_points.map(v => Number(v) || 0)
              : [18, 32, 56, 82, 96];
            const lPts = Array.isArray(spec.lower_points) && spec.lower_points.length > 0
              ? spec.lower_points.map(v => Number(v) || 0)
              : [18, 32, 32, 25, 18];
            const nPts = Math.min(uPts.length, lPts.length);
            if (nPts >= 2) {
              const xTicks = Array.isArray(spec.x_ticks) && spec.x_ticks.length >= nPts
                ? spec.x_ticks.slice(0, nPts).map(String)
                : Array.from({ length: nPts }, (_, i) => (i === 0 ? 'T0' : (i === nPts - 1 ? 'T+N' : `T+${i}`)));
              elements.push({
                kind: 'native_chart',
                chartType: 'line',
                x: r.left, y: r.top, w: r.width, h: r.height,
                title: spec.gap_callout || spec.title || '',
                series: [
                  { name: String(spec.upper_label || '业务动态演进需求'), labels: xTicks, values: uPts.slice(0, nPts) },
                  { name: String(spec.lower_label || '传统固化架构有效支撑力'), labels: xTicks, values: lPts.slice(0, nPts) },
                ],
              });
              return;
            }
          } else if (ctype === 'waterfall_bridge') {
            const steps = spec.steps || spec.items || [];
            if (Array.isArray(steps) && steps.length > 0) {
              const labels = [];
              const posBase = [], posTotal = [], posRise = [], posFall = [], negBase = [], negPart = [];
              let running = 0;
              let hasNeg = false;
              steps.forEach((st, sIdx) => {
                const lbl = String((st && st.label) || `Step ${sIdx + 1}`);
                const val = Number((st && st.value) || 0);
                const kind = String((st && st.kind) || (sIdx === 0 ? 'total' : 'gain')).toLowerCase();
                const isTot = Boolean(st && st.is_total) || ['total', 'start', 'end', 'subtotal'].includes(kind);
                labels.push(lbl);
                let pb = 0, pr = 0, pf = 0, pt = 0, nb = 0, np = 0;
                if (isTot) {
                  running = val;
                  if (val >= 0) pt = val;
                  else { hasNeg = true; np = val; }
                } else {
                  const prev = running;
                  const nxt = prev + val;
                  running = nxt;
                  const lo = Math.min(prev, nxt), hi = Math.max(prev, nxt);
                  if (lo >= 0) {
                    pb = lo;
                    if (val >= 0) pr = hi - lo; else pf = hi - lo;
                  } else if (hi <= 0) {
                    hasNeg = true;
                    nb = hi;
                    np = lo - hi;
                  } else {
                    hasNeg = true;
                    if (val >= 0) pr = hi; else pf = hi;
                    np = lo;
                  }
                }
                posBase.push(Number(pb.toFixed(4)));
                posTotal.push(Number(pt.toFixed(4)));
                posRise.push(Number(pr.toFixed(4)));
                posFall.push(Number(pf.toFixed(4)));
                negBase.push(Number(nb.toFixed(4)));
                negPart.push(Number(np.toFixed(4)));
              });
              const wfSeries = [
                { name: '_base_pos', labels, values: posBase, invisible: true },
                { name: '基线/总计', labels, values: posTotal, role: 'accent1' },
                { name: '正向贡献', labels, values: posRise, role: 'accent2' },
                { name: '负向压降', labels, values: posFall, role: 'accent5' },
              ];
              if (hasNeg) {
                wfSeries.push({ name: '_base_neg', labels, values: negBase, invisible: true });
                wfSeries.push({ name: '零轴下区间', labels, values: negPart, role: 'accent5' });
              }
              elements.push({
                kind: 'native_chart',
                chartType: 'waterfall',
                x: r.left, y: r.top, w: r.width, h: r.height,
                title: spec.title || '',
                series: wfSeries,
              });
              return;
            }
          } else if (ctype === 'quadrant_sweetspot') {
            const pts = spec.items || spec.points || [];
            if (Array.isArray(pts) && pts.length > 0) {
              const xs = pts.map(p => Number(p && p.x !== undefined ? p.x : 50) || 50);
              const ys = pts.map(p => Number(p && p.y !== undefined ? p.y : 50) || 50);
              const lbls = pts.map((p, pi) => String((p && (p.name || p.label)) || `P${pi + 1}`));
              const ptLabels = pts.map((p, pi) => ({
                text: lbls[pi],
                nx: Math.max(0.06, Math.min(0.90, xs[pi] / 100)),
                ny: Math.max(0.08, Math.min(0.88, 1 - (ys[pi] / 100))),
                isSweet: ['sweet', 'accent', 'primary'].includes(String((p && p.role) || '').toLowerCase()),
              }));
              elements.push({
                kind: 'native_chart',
                chartType: 'scatter',
                x: r.left, y: r.top, w: r.width, h: r.height,
                title: spec.title || spec.sweet_label || '',
                pointLabels: ptLabels,
                series: [
                  { name: 'X', values: xs },
                  { name: String(spec.sweet_label || '象限分布'), values: ys, labels: lbls },
                ],
              });
              return;
            }
          } else if (ctype === 'stacked_bar_100' || ctype === 'grouped_bar') {
            const cats = (spec.categories || spec.labels || []).map(String);
            const rawSer = Array.isArray(spec.series || spec.items) ? (spec.series || spec.items) : [];
            if (cats.length > 0 && rawSer.length > 0) {
              const orient = String(spec.orientation || 'vertical').toLowerCase();
              elements.push({
                kind: 'native_chart',
                chartType: 'bar',
                barDir: orient === 'horizontal' ? 'bar' : 'col',
                barGrouping: ctype === 'stacked_bar_100' ? 'percentStacked' : 'clustered',
                x: r.left, y: r.top, w: r.width, h: r.height,
                title: spec.title || '',
                series: rawSer.map((s, si) => ({
                  name: String((s && s.name) || `S${si + 1}`),
                  labels: cats,
                  values: ((s && s.values) || []).slice(0, cats.length).map(v => Number(v) || 0),
                })),
              });
              return;
            }
          } else if (ctype === 'multi_line') {
            const ticks = (spec.x_ticks || spec.labels || []).map(String);
            const rawSer = Array.isArray(spec.series || spec.items) ? (spec.series || spec.items) : [];
            if (ticks.length >= 2 && rawSer.length > 0) {
              elements.push({
                kind: 'native_chart',
                chartType: 'line',
                x: r.left, y: r.top, w: r.width, h: r.height,
                title: spec.title || '',
                series: rawSer.map((s, si) => ({
                  name: String((s && s.name) || `S${si + 1}`),
                  labels: ticks,
                  values: ((s && s.values) || []).slice(0, ticks.length).map(v => (v === null || v === undefined ? null : (Number(v) || 0))),
                })),
              });
              return;
            }
          } else if ([
            'architecture_d1', 'horizon_roadmap', 'swimlane_dag', 'value_chain_porter',
            'causal_kpi_tree', 'marimekko_matrix', 'gantt_schedule',
            'bar_table', 'dumbbell_gap', 'estimate_model', 'cost_curve', 'forest_plot',
            'deployment_topology', 'pyramid_hierarchy', 'er_schema', 'sequence_diagram'
          ].includes(ctype) && svgEl) {
            const svgGrp = `tg_svg_${idx}_${++grpSeq}`;
            const svgColorRole = (attrVal, fallback) => {
              const s = String(attrVal || '').toLowerCase();
              if (s.includes('rose')) return 'accent5';
              if (s.includes('amber')) return 'accent4';
              if (s.includes('indigo')) return 'accent3';
              if (s.includes('secondary')) return 'accent2';
              if (s.includes('accent')) return 'accent1';
              if (s.includes('muted')) return 'tx2';
              return fallback;
            };
            const svgToScreenPt = (elem, sxPt, syPt) => {
              try {
                const ctm = (elem && typeof elem.getScreenCTM === 'function' && elem.getScreenCTM()) || svgEl.getScreenCTM();
                if (ctm) {
                  const pt = svgEl.createSVGPoint();
                  pt.x = sxPt;
                  pt.y = syPt;
                  const res = pt.matrixTransform(ctm);
                  return { x: res.x, y: res.y };
                }
              } catch (_) {}
              const vb = svgEl.viewBox && svgEl.viewBox.baseVal && svgEl.viewBox.baseVal.width > 0
                ? svgEl.viewBox.baseVal
                : { x: 0, y: 0, width: 1, height: 1 };
              const sRect = svgEl.getBoundingClientRect();
              return {
                x: sRect.left + ((sxPt - vb.x) * sRect.width) / vb.width,
                y: sRect.top + ((syPt - vb.y) * sRect.height) / vb.height,
              };
            };
            const parsePolylinePath = (dStr) => {
              if (!dStr || /[CQSTA]/i.test(dStr)) return null;
              const tokens = dStr.match(/[MLHVZmlhvz]|[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?/g);
              if (!tokens || tokens.length < 3) return null;
              const pts = [];
              let cx = 0, cy = 0, cmd = '', i = 0;
              while (i < tokens.length) {
                const tk = tokens[i];
                if (/^[MLHVZmlhvz]$/.test(tk)) {
                  cmd = tk;
                  i++;
                  if (cmd === 'Z' || cmd === 'z') {
                    if (pts.length > 0) pts.push({ ...pts[0] });
                    continue;
                  }
                }
                if (cmd === 'M' || cmd === 'L') {
                  if (i + 1 >= tokens.length) break;
                  cx = parseFloat(tokens[i++]); cy = parseFloat(tokens[i++]);
                  pts.push({ x: cx, y: cy });
                  if (cmd === 'M') cmd = 'L';
                } else if (cmd === 'm' || cmd === 'l') {
                  if (i + 1 >= tokens.length) break;
                  cx += parseFloat(tokens[i++]); cy += parseFloat(tokens[i++]);
                  pts.push({ x: cx, y: cy });
                  if (cmd === 'm') cmd = 'l';
                } else if (cmd === 'H') {
                  cx = parseFloat(tokens[i++]); pts.push({ x: cx, y: cy });
                } else if (cmd === 'h') {
                  cx += parseFloat(tokens[i++]); pts.push({ x: cx, y: cy });
                } else if (cmd === 'V') {
                  cy = parseFloat(tokens[i++]); pts.push({ x: cx, y: cy });
                } else if (cmd === 'v') {
                  cy += parseFloat(tokens[i++]); pts.push({ x: cx, y: cy });
                } else {
                  return null;
                }
              }
              return pts.length >= 2 ? pts : null;
            };
            for (const prim of svgEl.querySelectorAll('rect, line, circle, polygon, path, text')) {
              if (prim.closest('defs') || prim.closest('marker')) continue;
              const pr = prim.getBoundingClientRect();
              if (pr.width < 0.5 && pr.height < 0.5) continue;
              const pcs = getComputedStyle(prim);
              const ptag = prim.tagName.toLowerCase();
              if (ptag === 'rect' && pr.width >= 6 && pr.height >= 6) {
                const fillAttr = prim.getAttribute('fill') || '';
                if (fillAttr === 'none' || fillAttr === 'transparent') continue;
                const fRole = svgColorRole(fillAttr, 'bg2');
                const strokeAttr = prim.getAttribute('stroke') || '';
                const bRole = svgColorRole(strokeAttr, fRole === 'bg2' ? 'tx2' : fRole);
                const rxVal = parseFloat(prim.getAttribute('rx') || '6') || 6;
                elements.push({
                  kind: 'panel',
                  x: pr.left, y: pr.top, w: pr.width, h: pr.height,
                  radiusPx: rxVal,
                  fillRole: fRole,
                  borderRole: bRole,
                  isHighlight: fRole !== 'bg2',
                  groupId: svgGrp,
                });
              } else if (ptag === 'circle' && pr.width >= 5 && pr.height >= 5) {
                const fillAttr = prim.getAttribute('fill') || '';
                if (fillAttr === 'none' || fillAttr === 'transparent') continue;
                const fRole = svgColorRole(fillAttr, 'accent1');
                const bRole = svgColorRole(prim.getAttribute('stroke') || '', fRole);
                elements.push({
                  kind: 'oval',
                  x: pr.left, y: pr.top, w: pr.width, h: pr.height,
                  fillRole: fRole,
                  borderRole: bRole,
                  groupId: svgGrp,
                });
              } else if (ptag === 'polygon' && pr.width >= 6 && pr.height >= 6) {
                const fillAttr = prim.getAttribute('fill') || '';
                if (fillAttr === 'none' || fillAttr === 'transparent') continue;
                const fRole = svgColorRole(fillAttr, 'accent1');
                const bRole = svgColorRole(prim.getAttribute('stroke') || '', fRole);
                const numTokens = (prim.getAttribute('points') || '').match(/[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?/g) || [];
                const polyPts = [];
                for (let pi = 0; pi + 1 < numTokens.length; pi += 2) {
                  polyPts.push([parseFloat(numTokens[pi]), parseFloat(numTokens[pi + 1])]);
                }
                let polyKind = 'diamond';
                if (polyPts.length === 3) {
                  polyKind = 'triangle';
                } else if (polyPts.length >= 5) {
                  polyKind = 'chevron';
                } else if (polyPts.length === 4) {
                  const xs = polyPts.map(p => p[0]);
                  const ys = polyPts.map(p => p[1]);
                  const minX = Math.min(...xs), maxX = Math.max(...xs);
                  const minY = Math.min(...ys), maxY = Math.max(...ys);
                  const midX = (minX + maxX) / 2, midY = (minY + maxY) / 2;
                  const tolX = Math.max(1e-3, (maxX - minX) * 0.18);
                  const tolY = Math.max(1e-3, (maxY - minY) * 0.18);
                  const midHits = polyPts.filter(p => Math.abs(p[0] - midX) <= tolX || Math.abs(p[1] - midY) <= tolY).length;
                  polyKind = midHits >= 3 ? 'diamond' : 'panel';
                }
                elements.push({
                  kind: polyKind,
                  x: pr.left, y: pr.top, w: pr.width, h: pr.height,
                  radiusPx: 4,
                  fillRole: fRole,
                  borderRole: bRole,
                  isHighlight: fRole !== 'bg2',
                  groupId: svgGrp,
                });
              } else if (ptag === 'path') {
                const strokeAttr = prim.getAttribute('stroke') || '';
                if (!strokeAttr || strokeAttr === 'none' || strokeAttr === 'transparent') continue;
                const dStr = prim.getAttribute('d') || '';
                let rawPts = parsePolylinePath(dStr);
                if (!rawPts && typeof prim.getTotalLength === 'function') {
                  try {
                    const totalLen = prim.getTotalLength();
                    if (Number.isFinite(totalLen) && totalLen >= 2) {
                      const steps = Math.min(16, Math.max(6, Math.ceil(totalLen / 45)));
                      rawPts = [];
                      for (let si = 0; si <= steps; si++) {
                        const pt = prim.getPointAtLength((si / steps) * totalLen);
                        rawPts.push({ x: pt.x, y: pt.y });
                      }
                    }
                  } catch (_) {
                    rawPts = null;
                  }
                }
                if (rawPts && rawPts.length >= 2) {
                  const hasArrow = Boolean(prim.getAttribute('marker-end'));
                  const cRole = svgColorRole(strokeAttr, 'tx2');
                  const wPx = parseFloat(prim.getAttribute('stroke-width') || '1.8') || 1.8;
                  const scrPts = rawPts.map(pt => svgToScreenPt(prim, pt.x, pt.y));
                  for (let si = 0; si < scrPts.length - 1; si++) {
                    const p1 = scrPts[si], p2 = scrPts[si + 1];
                    if (Math.hypot(p2.x - p1.x, p2.y - p1.y) < 1.5) continue;
                    elements.push({
                      kind: 'line',
                      x1: p1.x, y1: p1.y, x2: p2.x, y2: p2.y,
                      colorRole: cRole,
                      widthPx: wPx,
                      hasEndArrow: hasArrow && (si === scrPts.length - 2),
                      groupId: svgGrp,
                    });
                  }
                }
              } else if (ptag === 'line') {
                const p1 = svgToScreenPt(prim, parseFloat(prim.getAttribute('x1') || '0'), parseFloat(prim.getAttribute('y1') || '0'));
                const p2 = svgToScreenPt(prim, parseFloat(prim.getAttribute('x2') || '0'), parseFloat(prim.getAttribute('y2') || '0'));
                const strokeAttr = prim.getAttribute('stroke') || '';
                elements.push({
                  kind: 'line',
                  x1: p1.x, y1: p1.y, x2: p2.x, y2: p2.y,
                  colorRole: svgColorRole(strokeAttr, 'tx2'),
                  widthPx: parseFloat(prim.getAttribute('stroke-width') || '1.8') || 1.8,
                  hasEndArrow: Boolean(prim.getAttribute('marker-end')),
                  groupId: svgGrp,
                });
              } else if (ptag === 'text') {
                const tStr = (prim.textContent || '').replace(/\s+/g, ' ').trim();
                if (!tStr) continue;
                const anchor = prim.getAttribute('text-anchor') || 'start';
                const align = anchor === 'middle' ? 'center' : anchor === 'end' ? 'right' : 'left';
                const fsPx = Math.max(12, pr.height * 0.82);
                const fw = parseInt(pcs.fontWeight || prim.getAttribute('font-weight') || '400', 10) || 400;
                const fillAttr = prim.getAttribute('fill') || '';
                const cRole = svgColorRole(fillAttr, fillAttr.includes('on-color') ? 'bg1' : 'tx1');
                const padW = Math.max(16, pr.width * 0.14);
                const tx = align === 'center' ? pr.left - padW / 2 : (align === 'right' ? pr.left - padW : pr.left);
                elements.push({
                  kind: 'text',
                  x: Math.max(0, tx), y: Math.max(0, pr.top - 2),
                  w: pr.width + padW, h: pr.height + 6,
                  align, valign: 'middle', isHeading: false,
                  runs: [{ text: tStr, bold: fw >= 600, fontSizePx: fsPx, colorRole: cRole, bullet: false, align, breakAfter: false }],
                  groupId: svgGrp,
                });
              }
            }
            return;
          }
        } catch (_) {
          // Fall back cleanly to 2x PNG raster capture on malformed spec
        }
      }
      const x = Math.max(0, r.left - 4);
      const y = Math.max(0, r.top - 4);
      const w = Math.min(1920 - x, r.width + 8);
      const h = Math.min(1080 - y, r.height + 8);
      if (w >= 20 && h >= 20) {
        const cid = `raster_${idx}_${tabIndex}_${rasterSeq++}`;
        elements.push({ kind: 'raster', captureId: cid, x, y, w, h, groupId: activeGroupId || null });
      }
      return;
    }

    // 2. Native Table
    if (el.tagName === 'TABLE') {
      const trs = Array.from(el.rows || el.querySelectorAll('tr')).filter(tr => tr.closest('table') === el && isVisible(tr));
      let maxCols = 0;
      const colWidthsAcc = [];
      const rowOccupancies = trs.map(() => new Set());
      for (let rIdx = 0; rIdx < trs.length; rIdx++) {
        const cells = Array.from(trs[rIdx].children).filter(c => (c.tagName === 'TH' || c.tagName === 'TD') && isVisible(c));
        let colCursor = 0;
        for (const c of cells) {
          while (rowOccupancies[rIdx].has(colCursor)) colCursor++;
          const csSpan = Math.max(1, parseInt(c.getAttribute('colspan') || '1', 10) || 1);
          const rsSpan = Math.max(1, parseInt(c.getAttribute('rowspan') || '1', 10) || 1);
          for (let dr = 0; dr < rsSpan && rIdx + dr < trs.length; dr++) {
            for (let dc = 0; dc < csSpan; dc++) rowOccupancies[rIdx + dr].add(colCursor + dc);
          }
          if (csSpan === 1) {
            const cw = Math.max(24, c.getBoundingClientRect().width);
            if (colCursor >= colWidthsAcc.length) {
              while (colWidthsAcc.length <= colCursor) colWidthsAcc.push(0);
            }
            if (colWidthsAcc[colCursor] <= 0) colWidthsAcc[colCursor] = cw;
          }
          colCursor += csSpan;
          maxCols = Math.max(maxCols, colCursor);
        }
      }
      const fallbackW = Math.max(24, r.width / Math.max(1, maxCols));
      const colWidths = Array.from({ length: maxCols }, (_, ci) => (colWidthsAcc[ci] > 0 ? colWidthsAcc[ci] : fallbackW));
      const rows = [];
      const buildOcc = trs.map(() => new Set());
      for (let rIdx = 0; rIdx < trs.length; rIdx++) {
        const tr = trs[rIdx];
        const cells = Array.from(tr.children).filter(c => (c.tagName === 'TH' || c.tagName === 'TD') && isVisible(c));
        let colCursor = 0;
        const rowData = [];
        for (const c of cells) {
          while (buildOcc[rIdx].has(colCursor)) colCursor++;
          const rawCs = Math.max(1, parseInt(c.getAttribute('colspan') || '1', 10) || 1);
          const rawRs = Math.max(1, parseInt(c.getAttribute('rowspan') || '1', 10) || 1);
          const csSpan = Math.max(1, Math.min(rawCs, Math.max(1, maxCols - colCursor)));
          const rsSpan = Math.max(1, Math.min(rawRs, Math.max(1, trs.length - rIdx)));
          for (let dr = 0; dr < rsSpan; dr++) {
            for (let dc = 0; dc < csSpan; dc++) buildOcc[rIdx + dr].add(colCursor + dc);
          }
          colCursor += csSpan;
          const ccs = getComputedStyle(c);
          const isHdr = c.tagName === 'TH' || Boolean(tr.closest('thead'));
          const cRgb = parseRgb(ccs.color);
          const role = isHdr ? 'accent1' : classifyColor(c, cRgb, 'tx1');
          const align = ccs.textAlign === 'center' ? 'center' : (ccs.textAlign === 'right' || ccs.textAlign === 'end') ? 'right' : 'left';
          rowData.push({
            text: (c.textContent || '').replace(/[ \t\r\n]+/g, ' ').trim(),
            isHeader: isHdr,
            align,
            colspan: csSpan,
            rowspan: rsSpan,
            colorRole: role,
          });
        }
        if (rowData.length > 0) rows.push(rowData);
      }
      if (rows.length > 0) {
        elements.push({ kind: 'table', x: r.left, y: r.top, w: r.width, h: r.height, colWidths, rows });
      }
      return;
    }

    // 3. Embedded <img>
    if (el.tagName === 'IMG') {
      if (r.width >= 16 && r.height >= 16 && el.complete && el.naturalWidth > 0) {
        const pngUri = await imageToPngDataUri(el);
        if (pngUri) {
          elements.push({ kind: 'image', x: r.left, y: r.top, w: r.width, h: r.height, dataUri: pngUri, groupId: activeGroupId || null });
        } else {
          const cid = `raster_${idx}_${tabIndex}_${rasterSeq++}`;
          elements.push({ kind: 'raster', captureId: cid, x: Math.max(0, r.left), y: Math.max(0, r.top), w: Math.min(1920 - Math.max(0, r.left), r.width), h: Math.min(1080 - Math.max(0, r.top), r.height), groupId: activeGroupId || null });
        }
      }
      return;
    }

    // 4. Styled Card or Panel
    if (hasVisibleChrome(el)) {
      const cs = getComputedStyle(el);
      const radiusPx = parseFloat(cs.borderTopLeftRadius) || 10;
      const roles = cardRoles(el);
      const bgRgb = parseRgb(cs.backgroundColor);
      const isInvertedSurface = Boolean(
        inInvertedSurface ||
        (bgRgb && bgRgb.a >= 0.75 && ((slideIsDark && rgbLum(bgRgb) > 165) || (!slideIsDark && rgbLum(bgRgb) < 90)))
      );
      const fillHex = isInvertedSurface && bgRgb && bgRgb.a >= 0.25 ? rgbToHex(bgRgb) : null;
      const bwMax = Math.max(
        parseFloat(cs.borderTopWidth) || 0,
        parseFloat(cs.borderRightWidth) || 0,
        parseFloat(cs.borderBottomWidth) || 0,
        parseFloat(cs.borderLeftWidth) || 0
      );
      const bcRgb = bwMax >= 0.8 ? parseRgb(cs.borderTopColor || cs.borderColor) : null;
      const borderHex = isInvertedSurface && bcRgb && bcRgb.a >= 0.25 ? rgbToHex(bcRgb) : null;

      if (!hasComplexDescendants(el)) {
        const runs = collectRuns(
          el,
          roles.isHighlight && (el.classList.contains('eyebrow-pill') || el.classList.contains('c-badge')) ? 'accent1' : 'tx1',
          isInvertedSurface
        );
        if (runs.length > 0) {
          const padTop = parseFloat(cs.paddingTop) || 10;
          const padRight = parseFloat(cs.paddingRight) || 14;
          const padBottom = parseFloat(cs.paddingBottom) || 10;
          const padLeft = parseFloat(cs.paddingLeft) || 14;
          const hasSinglePara = !runs.some(rn => rn.breakAfter);
          const maxFs = runs.reduce((m, rn) => Math.max(m, rn.fontSizePx || 16), 12);
          const isPill = Boolean(
            el.classList.contains('eyebrow-pill') ||
            el.classList.contains('c-badge') ||
            el.classList.contains('c-reveal-kicker') ||
            (hasSinglePara && r.height <= 46 && r.width <= 460 && (radiusPx >= 8 || r.height <= maxFs * 2.1))
          );
          const isTopNavPill = Boolean(isPill && r.top < 64 && r.left >= 1360 && r.height <= 36);
          const isSingleLine = Boolean(isPill || (hasSinglePara && r.height <= maxFs * 1.65));
          const cardObj = {
            kind: 'card_text',
            x: r.left, y: r.top, w: r.width, h: r.height,
            radiusPx,
            fillRole: roles.fillRole,
            borderRole: roles.borderRole,
            isHighlight: roles.isHighlight,
            valign: isPill ? 'middle' : 'top',
            isPill,
            isTopNavPill,
            isSingleLine,
            padPx: [padTop, padRight, padBottom, padLeft],
            runs,
            groupId: activeGroupId || null,
          };
          if (fillHex) cardObj.fillHex = fillHex;
          if (borderHex) cardObj.borderHex = borderHex;
          elements.push(cardObj);
          return;
        }
      }
      // Composite card: wrap panel + child elements into an OOXML <p:grpSp> if no nested TABLE exists
      const canGroup = !activeGroupId && !el.querySelector('table') && r.width < 1760 && r.height < 920;
      const nextGroupId = canGroup ? `tg_${idx}_${++grpSeq}` : (activeGroupId || null);
      const panelObj = {
        kind: 'panel',
        x: r.left, y: r.top, w: r.width, h: r.height,
        radiusPx,
        fillRole: roles.fillRole,
        borderRole: roles.borderRole,
        isHighlight: roles.isHighlight,
        groupId: nextGroupId,
      };
      if (fillHex) panelObj.fillHex = fillHex;
      if (borderHex) panelObj.borderHex = borderHex;
      elements.push(panelObj);
      for (const ch of el.children) {
        await walk(ch, nextGroupId, isInvertedSurface);
      }
      return;
    }

    // 5. Leaf Text Block (including aggregated <ul>/<ol>)
    if (isLeafTextElement(el)) {
      const runs = collectRuns(el, 'tx1', inInvertedSurface);
      if (runs.length > 0) {
        const cs = getComputedStyle(el);
        let align = cs.textAlign === 'center' ? 'center' : (cs.textAlign === 'right' || cs.textAlign === 'end') ? 'right' : 'left';
        const isHeading = /^H[1-3]$/.test(el.tagName) || el.classList.contains('stage-keynote-title');
        const hasSinglePara = !runs.some(rn => rn.breakAfter);
        const maxFs = runs.reduce((m, rn) => Math.max(m, rn.fontSizePx || 16), 12);
        const isSingleLine = Boolean(hasSinglePara && (cs.whiteSpace === 'nowrap' || r.height <= maxFs * 1.65));
        if (isSingleLine && align === 'left' && el.parentElement) {
          const pcs = getComputedStyle(el.parentElement);
          if (pcs.display.includes('flex') && !pcs.flexDirection.startsWith('column') && (pcs.justifyContent === 'space-between' || pcs.justifyContent === 'flex-end')) {
            const pr = el.parentElement.getBoundingClientRect();
            const pRight = pr.right - (parseFloat(pcs.paddingRight) || 0);
            if (Math.abs(pRight - r.right) <= 12 && r.left > pr.left + pr.width * 0.5) {
              align = 'right';
              for (const rn of runs) {
                if (rn.align === 'left') rn.align = 'right';
              }
            }
          }
        }
        elements.push({
          kind: 'text',
          x: r.left, y: r.top, w: r.width, h: r.height,
          align,
          valign: isHeading && align === 'center' ? 'middle' : 'top',
          isHeading,
          isSingleLine,
          runs,
          groupId: activeGroupId || null,
        });
      }
      return;
    }

    // 6. Structural container -> recurse
    for (const ch of el.children) {
      await walk(ch, activeGroupId, inInvertedSurface);
    }
  }

  for (const ch of sl.children) {
    await walk(ch, null);
  }

  // Stitch horizontally adjacent inline floating text blocks on the same row
  const stitched = [];
  for (let i = 0; i < elements.length; i++) {
    const cur = elements[i];
    if (cur.kind !== 'text' || cur.isHeading || stitched.length === 0) {
      stitched.push(cur);
      continue;
    }
    const prev = stitched[stitched.length - 1];
    if (
      prev.kind === 'text' &&
      !prev.isHeading &&
      prev.groupId === cur.groupId &&
      Math.abs((prev.y + prev.h / 2) - (cur.y + cur.h / 2)) <= 12 &&
      cur.x >= prev.x - 4 &&
      (cur.x - (prev.x + prev.w)) <= 28
    ) {
      const gap = cur.x - (prev.x + prev.w);
      if (gap > 6 && prev.runs.length > 0 && !prev.runs[prev.runs.length - 1].text.endsWith(' ')) {
        prev.runs[prev.runs.length - 1].text += ' ';
      }
      prev.runs.push(...cur.runs);
      const right = Math.max(prev.x + prev.w, cur.x + cur.w);
      const bot = Math.max(prev.y + prev.h, cur.y + cur.h);
      prev.x = Math.min(prev.x, cur.x);
      prev.y = Math.min(prev.y, cur.y);
      prev.w = right - prev.x;
      prev.h = bot - prev.y;
    } else {
      stitched.push(cur);
    }
  }

  const bgStage = await extractBgStageUri();
  const sourceEl = sl.querySelector('footer .source-note');
  const sourceText = sourceEl ? (sourceEl.textContent || '').replace(/\s+/g, ' ').trim() : '';
  let footerOrg = '';
  const footer = sl.querySelector('footer');
  if (footer) {
    for (const ch of footer.querySelectorAll('*')) {
      if (ch.closest('.source-note, .slide-num')) continue;
      if (ch.children.length === 0) {
        const t = (ch.textContent || '').replace(/\s+/g, ' ').trim();
        if (t) { footerOrg = t; break; }
      }
    }
  }
  if (!footerOrg) {
    footerOrg = (sl.getAttribute('data-foot') || '').replace(/\s+/g, ' ').trim();
  }

  return {
    id: sl.getAttribute('data-slide-id') || `slide-${idx + 1}`,
    layout: sl.getAttribute('data-layout') || 'split',
    role: sl.getAttribute('data-page-role') || 'content',
    chapter: sl.getAttribute('data-chapter') || 'Main',
    notes: sl.getAttribute('data-notes') || '',
    sourceText,
    footerOrg,
    bgImage: bgStage ? bgStage.uri : null,
    bgNeedsScrim: bgStage ? Boolean(bgStage.needsScrim) : true,
    elements: stitched,
  };
}

