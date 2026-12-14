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
      if (
        cls.contains('t-accent') || cls.contains('c-metric-hammer') || cls.contains('c-metric-hammer-sm') ||
        cls.contains('c-hammer-mega') || cls.contains('kpi-value') || cls.contains('c-hero-gradient') ||
        cls.contains('c-delta-pill')
      ) return 'accent1';
      if (cls.contains('t-indigo')) return 'accent3';
      if (cls.contains('t-amber') || cls.contains('is-amber') || cls.contains('c-proof-gold') || cls.contains('c-proof-tag')) return 'accent4';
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
    'c-reveal-kicker', 'callout', 'c-demo-step',
    'c-pillar', 'c-proof-banner', 'c-proof-tag', 'c-delta-pill',
    'c-pathway-node', 'pdca-step', 'journey-stage',
    'c-matrix-col-bad', 'c-matrix-col-good', 'c-module-box'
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
    if (el.matches('h1, h2, h3, h4, h5, h6, p, li, blockquote, .eyebrow-rule, .kicker-rule, .c-sec-numeral, .c-hammer-mega, .c-metric-hammer, .c-metric-hammer-sm, .kpi-value, .kpi-label, .kpi-sub, .c-kpi-value, .c-kpi-label, .c-action-title, .c-governing-sub, .c-pillar-title, .c-pillar-body, .c-statement-text, .c-statement-sub, .c-footnote, .c-quote-monument')) {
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
    const isHighlight = (
      cls.contains('surface-highlight') || cls.contains('is-hero') || cls.contains('c-pitch-good') ||
      cls.contains('c-reveal-kicker') || cls.contains('is-accent') || cls.contains('highlight') ||
      cls.contains('core') || cls.contains('c-matrix-col-good') || cls.contains('c-delta-pill')
    );
    const isRose = cls.contains('is-rose') || cls.contains('c-pitch-bad');
    const isAmber = cls.contains('is-amber') || cls.contains('c-proof-tag');
    const isIndigo = cls.contains('is-indigo');
    const isSec = cls.contains('c-proof-banner');
    let borderRole = 'tx2';
    if (isRose) borderRole = 'accent5';
    else if (isAmber) borderRole = 'accent4';
    else if (isIndigo) borderRole = 'accent3';
    else if (isSec) borderRole = 'accent2';
    else if (isHighlight) borderRole = 'accent1';
    return {
      fillRole: 'bg2',
      borderRole,
      isHighlight: Boolean(isHighlight || isRose || isAmber || isIndigo || isSec),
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
      const matchSemanticColorAttr = (attrVal) => {
        const s = String(attrVal || '').toLowerCase();
        if (!s) return null;
        if (s.includes('rose')) return 'accent5';
        if (s.includes('amber')) return 'accent4';
        if (s.includes('indigo')) return 'accent3';
        if (s.includes('secondary')) return 'accent2';
        if (s.includes('accent')) return 'accent1';
        if (s.includes('muted') || s.includes('border')) return 'tx2';
        if (s.includes('on-color') || s.includes('btn-contrast')) return 'bg1';
        if (s.includes('svg-card') || s.includes('svg-elevated') || s.includes('svg-surface')) return 'bg2';
        if (s.includes('text-primary') || s.includes('text-secondary')) return 'tx1';
        return null;
      };
      const resolveSvgPaint = (elem, pcs, attrName, cssProp, fallbackRole) => {
        let rawAttr = (elem.getAttribute(attrName) || '').trim();
        if (!rawAttr && attrName === 'fill' && elem.tagName.toLowerCase() === 'tspan' && elem.parentElement) {
          rawAttr = (elem.parentElement.getAttribute('fill') || '').trim();
        }
        const csVal = (pcs && pcs.getPropertyValue(cssProp) || '').trim();
        if (rawAttr === 'none' || rawAttr === 'transparent') {
          return { none: true, role: fallbackRole, hex: null, transparency: undefined };
        }
        if (!rawAttr && (!csVal || csVal === 'none' || csVal === 'transparent')) {
          return { none: true, role: fallbackRole, hex: null, transparency: undefined };
        }
        const rgbSrc = (csVal && !csVal.includes('url(')) ? csVal : rawAttr;
        const rgb = parseRgb(rgbSrc);
        const opElem = parseFloat((pcs && pcs.opacity) || elem.getAttribute('opacity') || '1');
        const opProp = parseFloat(
          (pcs && pcs.getPropertyValue(cssProp === 'fill' ? 'fill-opacity' : 'stroke-opacity')) ||
          elem.getAttribute(cssProp === 'fill' ? 'fill-opacity' : 'stroke-opacity') ||
          '1'
        );
        const effA = (rgb ? rgb.a : 1) * (Number.isFinite(opElem) ? opElem : 1) * (Number.isFinite(opProp) ? opProp : 1);
        if (rgb && effA < 0.03) {
          return { none: true, role: fallbackRole, hex: null, transparency: undefined };
        }
        let role = matchSemanticColorAttr(rawAttr);
        let hex = null;
        if (!role) {
          if (rgb) {
            let minDist = 9999;
            for (const ref of Object.values(tokenRefs)) {
              if (ref) minDist = Math.min(minDist, colorDist(rgb, ref));
            }
            role = classifyColor(elem, rgb, fallbackRole);
            if (!rawAttr.includes('var(') && minDist >= 64) {
              hex = rgbToHex(rgb);
            }
          } else {
            role = fallbackRole;
          }
        }
        const transparency = effA < 0.88 ? Math.max(5, Math.min(95, Math.round((1 - effA) * 100))) : undefined;
        return { none: false, role, hex, transparency };
      };
      const resolveSvgDash = (elem, pcs) => {
        const da = (elem.getAttribute('stroke-dasharray') || (pcs && pcs.strokeDasharray) || '').trim();
        if (!da || da === 'none' || da === '0' || da === '0px') return undefined;
        return da;
      };
      const svgToScreenPtFor = (rootSvg, elem, sxPt, syPt) => {
        try {
          const ctm = (elem && typeof elem.getScreenCTM === 'function' && elem.getScreenCTM()) || rootSvg.getScreenCTM();
          if (ctm) {
            const pt = rootSvg.createSVGPoint();
            pt.x = sxPt;
            pt.y = syPt;
            const res = pt.matrixTransform(ctm);
            return { x: res.x, y: res.y };
          }
        } catch (_) {}
        const vb = rootSvg.viewBox && rootSvg.viewBox.baseVal && rootSvg.viewBox.baseVal.width > 0
          ? rootSvg.viewBox.baseVal
          : { x: 0, y: 0, width: 1, height: 1 };
        const sRect = rootSvg.getBoundingClientRect();
        return {
          x: sRect.left + ((sxPt - vb.x) * sRect.width) / vb.width,
          y: sRect.top + ((syPt - vb.y) * sRect.height) / vb.height,
        };
      };
      const extractSvgTextElementFor = (rootSvg, textEl, pr, pcs, targetGroupId) => {
        const ctm = (typeof textEl.getScreenCTM === 'function' && textEl.getScreenCTM()) || rootSvg.getScreenCTM();
        const ctmScale = ctm ? Math.max(0.1, Math.hypot(ctm.a, ctm.b)) : 1;
        const anchor = textEl.getAttribute('text-anchor') || (pcs && pcs.textAnchor) || 'start';
        const align = anchor === 'middle' ? 'center' : anchor === 'end' ? 'right' : 'left';
        const tspans = Array.from(textEl.querySelectorAll('tspan'));
        const runs = [];
        let hasMultiLine = false;

        if (tspans.length === 0) {
          const tStr = (textEl.textContent || '').replace(/\s+/g, ' ').trim();
          if (!tStr) return null;
          const rawFs = parseFloat((pcs && pcs.fontSize) || textEl.getAttribute('font-size') || '0');
          const fsPx = rawFs > 0 ? Math.max(11, rawFs * ctmScale) : Math.max(12, pr.height * 0.82);
          const fwRaw = (pcs && pcs.fontWeight) || textEl.getAttribute('font-weight') || '400';
          const fw = fwRaw === 'bold' ? 700 : (parseInt(fwRaw, 10) || 400);
          const fp = resolveSvgPaint(textEl, pcs, 'fill', 'fill', 'tx1');
          const runObj = {
            text: tStr,
            bold: fw >= 600,
            fontSizePx: fsPx,
            colorRole: fp.role || 'tx1',
            bullet: false,
            align,
            breakAfter: false,
          };
          if (fp.hex) runObj.colorHex = fp.hex;
          runs.push(runObj);
        } else {
          let prevTop = null;
          let prevBottom = null;
          let prevYAttr = textEl.getAttribute('y');
          for (const child of textEl.childNodes) {
            if (child.nodeType === 3) {
              const txt = (child.nodeValue || '').replace(/[ \t\r\n]+/g, ' ');
              if (!txt.trim()) continue;
              const rawFs = parseFloat((pcs && pcs.fontSize) || textEl.getAttribute('font-size') || '16') || 16;
              const fwRaw = (pcs && pcs.fontWeight) || textEl.getAttribute('font-weight') || '400';
              const fw = fwRaw === 'bold' ? 700 : (parseInt(fwRaw, 10) || 400);
              const fp = resolveSvgPaint(textEl, pcs, 'fill', 'fill', 'tx1');
              const runObj = {
                text: txt,
                bold: fw >= 600,
                fontSizePx: Math.max(11, rawFs * ctmScale),
                colorRole: fp.role || 'tx1',
                bullet: false,
                align,
                breakAfter: false,
              };
              if (fp.hex) runObj.colorHex = fp.hex;
              runs.push(runObj);
            } else if (child.nodeType === 1 && child.tagName.toLowerCase() === 'tspan') {
              const txt = (child.textContent || '').replace(/[ \t\r\n]+/g, ' ');
              if (!txt.trim()) continue;
              const scs = getComputedStyle(child);
              const sr = child.getBoundingClientRect();
              const dyAttr = child.getAttribute('dy');
              const yAttr = child.getAttribute('y');
              const dyVal = dyAttr ? parseFloat(dyAttr) : 0;
              const isNewLine = runs.length > 0 && (
                (Number.isFinite(dyVal) && Math.abs(dyVal) > 1.5) ||
                (yAttr !== null && prevYAttr !== null && Math.abs(parseFloat(yAttr) - parseFloat(prevYAttr)) > 2) ||
                (prevTop !== null && prevBottom !== null && sr.height > 1 && sr.top >= prevTop + (prevBottom - prevTop) * 0.55)
              );
              if (isNewLine) {
                runs[runs.length - 1].breakAfter = true;
                runs[runs.length - 1].text = runs[runs.length - 1].text.replace(/\s+$/, '');
                hasMultiLine = true;
              }
              if (yAttr !== null) prevYAttr = yAttr;
              if (sr.height > 1) {
                prevTop = sr.top;
                prevBottom = sr.bottom;
              }
              const rawFs = parseFloat((scs && scs.fontSize) || child.getAttribute('font-size') || (pcs && pcs.fontSize) || '16') || 16;
              const fwRaw = (scs && scs.fontWeight) || child.getAttribute('font-weight') || (pcs && pcs.fontWeight) || '400';
              const fw = fwRaw === 'bold' ? 700 : (parseInt(fwRaw, 10) || 400);
              const fp = resolveSvgPaint(child, scs, 'fill', 'fill', 'tx1');
              const runObj = {
                text: isNewLine ? txt.replace(/^\s+/, '') : txt,
                bold: fw >= 600,
                fontSizePx: Math.max(11, rawFs * ctmScale),
                colorRole: fp.role || 'tx1',
                bullet: false,
                align,
                breakAfter: false,
              };
              if (fp.hex) runObj.colorHex = fp.hex;
              runs.push(runObj);
            }
          }
          if (runs.length > 0) {
            runs[0].text = runs[0].text.replace(/^\s+/, '');
            runs[runs.length - 1].text = runs[runs.length - 1].text.replace(/\s+$/, '');
          }
        }
        const validRuns = runs.filter(rn => rn.text.trim().length > 0);
        if (validRuns.length === 0) return null;
        const padW = Math.max(16, pr.width * 0.14);
        const tx = align === 'center' ? pr.left - padW / 2 : (align === 'right' ? pr.left - padW : pr.left);
        return {
          kind: 'text',
          x: Math.max(0, tx),
          y: Math.max(0, pr.top - 1),
          w: pr.width + padW,
          h: pr.height + (hasMultiLine ? 6 : 3),
          rawW: pr.width,
          rawX: pr.left,
          align,
          valign: hasMultiLine ? 'top' : 'middle',
          isHeading: false,
          isSingleLine: !hasMultiLine,
          isSvgLabel: true,
          runs: validRuns,
          groupId: targetGroupId,
        };
      };

      const decollideSvgTexts = (tList) => {
        for (let i = 0; i < tList.length; i++) {
          const a = tList[i];
          for (let j = i + 1; j < tList.length; j++) {
            const b = tList[j];
            let ix = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
            let iy = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
            if (ix <= 3.5 || iy <= 3.5) continue;
            let minA = Math.max(1, Math.min(a.w * a.h, b.w * b.h));
            if ((ix * iy) / minA <= 0.30) continue;
            // First tighten artificial horizontal padding back toward raw measured box
            for (const t of [a, b]) {
              if (t.rawW && t.w > t.rawW + 4) {
                const tightPad = 4;
                t.w = t.rawW + tightPad;
                t.x = t.align === 'center' ? Math.max(0, t.rawX - tightPad / 2) : (t.align === 'right' ? Math.max(0, t.rawX - tightPad) : t.rawX);
              }
            }
            ix = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
            iy = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
            minA = Math.max(1, Math.min(a.w * a.h, b.w * b.h));
            if (ix > 3.5 && iy > 3.5 && (ix * iy) / minA > 0.30) {
              if (a.y < b.y && b.y - a.y >= 8) {
                a.h = Math.max(8, b.y - a.y - 1);
              } else if (b.y < a.y && a.y - b.y >= 8) {
                b.h = Math.max(8, a.y - b.y - 1);
              }
            }
          }
        }
      };

      const rasterizeInlinedSvgUnderlay = async (rootSvg, stripText) => {
        try {
          const sr = rootSvg.getBoundingClientRect();
          if (sr.width < 8 || sr.height < 8) return { uri: null, empty: true, failed: false };
          const clone = rootSvg.cloneNode(true);
          clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
          clone.setAttribute('width', String(Math.max(1, Math.round(sr.width))));
          clone.setAttribute('height', String(Math.max(1, Math.round(sr.height))));
          if (!clone.getAttribute('viewBox')) {
            clone.setAttribute('viewBox', `0 0 ${Math.max(1, sr.width)} ${Math.max(1, sr.height)}`);
          }
          const svgProps = [
            'fill', 'fill-opacity', 'stroke', 'stroke-width', 'stroke-opacity',
            'stroke-dasharray', 'stroke-linecap', 'stroke-linejoin',
            'opacity', 'stop-color', 'stop-opacity', 'color', 'display', 'visibility',
          ];
          const foProps = [
            'background-color', 'background-image', 'border-top', 'border-right', 'border-bottom', 'border-left',
            'border-radius', 'box-shadow', 'padding', 'margin', 'display', 'flex-direction',
            'align-items', 'justify-content', 'width', 'height', 'box-sizing', 'opacity', 'visibility',
          ];
          const origNodes = [rootSvg, ...rootSvg.querySelectorAll('*')];
          const cloneNodes = [clone, ...clone.querySelectorAll('*')];
          const normalizeUrlRef = (val) => {
            const m = String(val || '').match(/url\([^)]*(#[A-Za-z0-9_.:-]+)[^)]*\)/);
            return m ? `url(${m[1]})` : null;
          };
          for (let ni = 0; ni < origNodes.length && ni < cloneNodes.length; ni++) {
            const o = origNodes[ni];
            const c = cloneNodes[ni];
            if (!o || !c || !c.style) continue;
            const ocs = getComputedStyle(o);
            const inFo = Boolean(o.closest('foreignObject'));
            const props = inFo ? foProps : svgProps;
            for (const p of props) {
              const rawA = o.getAttribute(p) || '';
              if (rawA.includes('url(')) {
                const loc = normalizeUrlRef(rawA);
                if (loc) c.setAttribute(p, loc);
                continue;
              }
              const cv = ocs.getPropertyValue(p);
              if (!cv) continue;
              if (cv.includes('url(') && !inFo) {
                const loc = normalizeUrlRef(cv);
                if (loc) c.style.setProperty(p, loc);
                continue;
              }
              c.style.setProperty(p, cv);
            }
          }
          clone.style.margin = '0';
          clone.style.transform = 'none';
          if (stripText) {
            clone.querySelectorAll('text').forEach(tn => {
              if (!tn.closest('defs, marker')) tn.remove();
            });
            clone.querySelectorAll('foreignObject, foreignObject *').forEach(fn => {
              if (fn.style) {
                fn.style.setProperty('color', 'transparent', 'important');
                fn.style.setProperty('text-shadow', 'none', 'important');
                fn.style.setProperty('-webkit-text-fill-color', 'transparent', 'important');
              }
            });
          }
          const xml = new XMLSerializer().serializeToString(clone);
          const svgUri = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(xml);
          return await new Promise((resolve) => {
            let settled = false;
            const done = (val) => { if (!settled) { settled = true; resolve(val); } };
            const timer = setTimeout(() => done({ uri: null, empty: false, failed: true }), 2500);
            const im = new Image();
            im.onload = () => {
              clearTimeout(timer);
              try {
                const scale = Math.min(3.0, Math.max(2.0, 2200 / Math.max(sr.width, sr.height, 1)));
                const cw = Math.max(4, Math.round(sr.width * scale));
                const ch = Math.max(4, Math.round(sr.height * scale));
                const cv = document.createElement('canvas');
                cv.width = cw;
                cv.height = ch;
                const ctx = cv.getContext('2d', { willReadFrequently: true });
                ctx.drawImage(im, 0, 0, cw, ch);
                let hasPixels = true;
                if (stripText) {
                  const data = ctx.getImageData(0, 0, cw, ch).data;
                  hasPixels = false;
                  for (let pi = 3; pi < data.length; pi += 16) {
                    if (data[pi] >= 6) { hasPixels = true; break; }
                  }
                }
                if (!hasPixels) {
                  done({ uri: null, empty: true, failed: false });
                  return;
                }
                done({ uri: cv.toDataURL('image/png'), empty: false, failed: false });
              } catch (_) {
                done({ uri: null, empty: false, failed: true });
              }
            };
            im.onerror = () => {
              clearTimeout(timer);
              done({ uri: null, empty: false, failed: true });
            };
            im.src = svgUri;
          });
        } catch (_) {
          return { uri: null, empty: false, failed: true };
        }
      };

      const arcToCubicCurves = (x1, y1, rxIn, ryIn, phiDeg, fA, fS, x2, y2) => {
        if ((Math.abs(x1 - x2) < 1e-5 && Math.abs(y1 - y2) < 1e-5) || rxIn <= 0 || ryIn <= 0) {
          return [['L', [x2, y2]]];
        }
        let rx = Math.abs(rxIn), ry = Math.abs(ryIn);
        const phi = (phiDeg % 360) * (Math.PI / 180);
        const cosPhi = Math.cos(phi), sinPhi = Math.sin(phi);
        const dx2 = (x1 - x2) / 2, dy2 = (y1 - y2) / 2;
        const x1p = cosPhi * dx2 + sinPhi * dy2;
        const y1p = -sinPhi * dx2 + cosPhi * dy2;
        const lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry);
        if (lam > 1) {
          const s = Math.sqrt(lam);
          rx *= s; ry *= s;
        }
        const rx2 = rx * rx, ry2 = ry * ry, x1p2 = x1p * x1p, y1p2 = y1p * y1p;
        const num = Math.max(0, rx2 * ry2 - rx2 * y1p2 - ry2 * x1p2);
        const den = rx2 * y1p2 + ry2 * x1p2;
        const coef = (fA === fS ? -1 : 1) * Math.sqrt(den > 1e-9 ? num / den : 0);
        const cxp = coef * ((rx * y1p) / ry);
        const cyp = coef * (-(ry * x1p) / rx);
        const cx = cosPhi * cxp - sinPhi * cyp + (x1 + x2) / 2;
        const cy = sinPhi * cxp + cosPhi * cyp + (y1 + y2) / 2;
        const vecAngle = (ux, uy, vx, vy) => {
          const dot = ux * vx + uy * vy;
          const len = Math.hypot(ux, uy) * Math.hypot(vx, vy);
          const ang = Math.acos(Math.max(-1, Math.min(1, len > 1e-9 ? dot / len : 1)));
          return (ux * vy - uy * vx < 0) ? -ang : ang;
        };
        const ux = (x1p - cxp) / rx, uy = (y1p - cyp) / ry;
        const vx = (-x1p - cxp) / rx, vy = (-y1p - cyp) / ry;
        const theta1 = vecAngle(1, 0, ux, uy);
        let dTheta = vecAngle(ux, uy, vx, vy);
        if (!fS && dTheta > 0) dTheta -= 2 * Math.PI;
        else if (fS && dTheta < 0) dTheta += 2 * Math.PI;
        const segs = Math.max(1, Math.ceil(Math.abs(dTheta) / (Math.PI / 2)));
        const delta = dTheta / segs;
        const alpha = (4 / 3) * Math.tan(delta / 4);
        const out = [];
        for (let i = 0; i < segs; i++) {
          const t1 = theta1 + i * delta;
          const t2 = t1 + delta;
          const c1 = Math.cos(t1), s1 = Math.sin(t1);
          const c2 = Math.cos(t2), s2 = Math.sin(t2);
          const mapPt = (px, py) => [
            cosPhi * rx * px - sinPhi * ry * py + cx,
            sinPhi * rx * px + cosPhi * ry * py + cy,
          ];
          const p1 = mapPt(c1 - alpha * s1, s1 + alpha * c1);
          const p2 = mapPt(c2 + alpha * s2, s2 - alpha * c2);
          const p = mapPt(c2, s2);
          out.push(['C', [p1[0], p1[1], p2[0], p2[1], p[0], p[1]]]);
        }
        return out;
      };

      const parseSvgPathCommands = (dStr) => {
        if (!dStr) return null;
        const tokens = dStr.match(/[MLHVCSQTAZmlhvcsqtaz]|[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?/g);
        if (!tokens || tokens.length < 3) return null;
        const cmds = [];
        let cx = 0, cy = 0, sx0 = 0, sy0 = 0;
        let lastC2x = 0, lastC2y = 0, lastQx = 0, lastQy = 0;
        let prevCmd = '', cmd = '', i = 0;
        const hasNums = (n) => {
          if (i + n > tokens.length) return false;
          for (let k = 0; k < n; k++) {
            if (/^[A-Za-z]$/.test(tokens[i + k])) return false;
          }
          return true;
        };
        while (i < tokens.length) {
          const tk = tokens[i];
          if (/^[MLHVCSQTAZmlhvcsqtaz]$/.test(tk)) {
            cmd = tk;
            i++;
            if (cmd === 'Z' || cmd === 'z') {
              cmds.push(['Z', []]);
              cx = sx0; cy = sy0;
              prevCmd = 'Z';
              continue;
            }
          }
          if (cmd === 'M' || cmd === 'm') {
            if (!hasNums(2)) break;
            const nx = parseFloat(tokens[i++]), ny = parseFloat(tokens[i++]);
            cx = cmd === 'm' ? cx + nx : nx;
            cy = cmd === 'm' ? cy + ny : ny;
            sx0 = cx; sy0 = cy;
            cmds.push(['M', [cx, cy]]);
            prevCmd = cmd;
            cmd = cmd === 'm' ? 'l' : 'L';
          } else if (cmd === 'L' || cmd === 'l') {
            if (!hasNums(2)) break;
            const nx = parseFloat(tokens[i++]), ny = parseFloat(tokens[i++]);
            cx = cmd === 'l' ? cx + nx : nx;
            cy = cmd === 'l' ? cy + ny : ny;
            cmds.push(['L', [cx, cy]]);
            prevCmd = cmd;
          } else if (cmd === 'H' || cmd === 'h') {
            if (!hasNums(1)) break;
            const nx = parseFloat(tokens[i++]);
            cx = cmd === 'h' ? cx + nx : nx;
            cmds.push(['L', [cx, cy]]);
            prevCmd = cmd;
          } else if (cmd === 'V' || cmd === 'v') {
            if (!hasNums(1)) break;
            const ny = parseFloat(tokens[i++]);
            cy = cmd === 'v' ? cy + ny : ny;
            cmds.push(['L', [cx, cy]]);
            prevCmd = cmd;
          } else if (cmd === 'C' || cmd === 'c') {
            if (!hasNums(6)) break;
            const v0 = parseFloat(tokens[i++]), v1 = parseFloat(tokens[i++]);
            const v2 = parseFloat(tokens[i++]), v3 = parseFloat(tokens[i++]);
            const v4 = parseFloat(tokens[i++]), v5 = parseFloat(tokens[i++]);
            const x1 = cmd === 'c' ? cx + v0 : v0, y1 = cmd === 'c' ? cy + v1 : v1;
            const x2 = cmd === 'c' ? cx + v2 : v2, y2 = cmd === 'c' ? cy + v3 : v3;
            const x = cmd === 'c' ? cx + v4 : v4, y = cmd === 'c' ? cy + v5 : v5;
            cmds.push(['C', [x1, y1, x2, y2, x, y]]);
            lastC2x = x2; lastC2y = y2;
            cx = x; cy = y;
            prevCmd = cmd;
          } else if (cmd === 'S' || cmd === 's') {
            if (!hasNums(4)) break;
            const v0 = parseFloat(tokens[i++]), v1 = parseFloat(tokens[i++]);
            const v2 = parseFloat(tokens[i++]), v3 = parseFloat(tokens[i++]);
            const x1 = /^[CcSs]$/.test(prevCmd) ? (2 * cx - lastC2x) : cx;
            const y1 = /^[CcSs]$/.test(prevCmd) ? (2 * cy - lastC2y) : cy;
            const x2 = cmd === 's' ? cx + v0 : v0, y2 = cmd === 's' ? cy + v1 : v1;
            const x = cmd === 's' ? cx + v2 : v2, y = cmd === 's' ? cy + v3 : v3;
            cmds.push(['C', [x1, y1, x2, y2, x, y]]);
            lastC2x = x2; lastC2y = y2;
            cx = x; cy = y;
            prevCmd = cmd;
          } else if (cmd === 'Q' || cmd === 'q') {
            if (!hasNums(4)) break;
            const v0 = parseFloat(tokens[i++]), v1 = parseFloat(tokens[i++]);
            const v2 = parseFloat(tokens[i++]), v3 = parseFloat(tokens[i++]);
            const qx = cmd === 'q' ? cx + v0 : v0, qy = cmd === 'q' ? cy + v1 : v1;
            const x = cmd === 'q' ? cx + v2 : v2, y = cmd === 'q' ? cy + v3 : v3;
            cmds.push(['Q', [qx, qy, x, y]]);
            lastQx = qx; lastQy = qy;
            cx = x; cy = y;
            prevCmd = cmd;
          } else if (cmd === 'T' || cmd === 't') {
            if (!hasNums(2)) break;
            const v0 = parseFloat(tokens[i++]), v1 = parseFloat(tokens[i++]);
            const qx = /^[QqTt]$/.test(prevCmd) ? (2 * cx - lastQx) : cx;
            const qy = /^[QqTt]$/.test(prevCmd) ? (2 * cy - lastQy) : cy;
            const x = cmd === 't' ? cx + v0 : v0, y = cmd === 't' ? cy + v1 : v1;
            cmds.push(['Q', [qx, qy, x, y]]);
            lastQx = qx; lastQy = qy;
            cx = x; cy = y;
            prevCmd = cmd;
          } else if (cmd === 'A' || cmd === 'a') {
            if (!hasNums(7)) break;
            const arx = parseFloat(tokens[i++]), ary = parseFloat(tokens[i++]);
            const rot = parseFloat(tokens[i++]);
            const laf = parseFloat(tokens[i++]) !== 0 ? 1 : 0;
            const sf = parseFloat(tokens[i++]) !== 0 ? 1 : 0;
            const v5 = parseFloat(tokens[i++]), v6 = parseFloat(tokens[i++]);
            const x = cmd === 'a' ? cx + v5 : v5, y = cmd === 'a' ? cy + v6 : v6;
            const arcSegs = arcToCubicCurves(cx, cy, arx, ary, rot, laf, sf, x, y);
            for (const seg of arcSegs) cmds.push(seg);
            cx = x; cy = y;
            prevCmd = cmd;
          } else {
            break;
          }
        }
        return cmds.length >= 2 ? cmds : null;
      };

      const transformPathCmdsToScreen = (rootSvg, elem, cmds) => {
        let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
        const outCmds = [];
        for (const [op, nums] of cmds) {
          if (op === 'Z') {
            outCmds.push(['Z', []]);
            continue;
          }
          const tNums = [];
          for (let k = 0; k + 1 < nums.length; k += 2) {
            const sp = svgToScreenPtFor(rootSvg, elem, nums[k], nums[k + 1]);
            tNums.push(sp.x, sp.y);
            if (sp.x < minX) minX = sp.x;
            if (sp.x > maxX) maxX = sp.x;
            if (sp.y < minY) minY = sp.y;
            if (sp.y > maxY) maxY = sp.y;
          }
          outCmds.push([op, tNums]);
        }
        if (!Number.isFinite(minX) || !Number.isFinite(minY)) return null;
        return {
          x: minX,
          y: minY,
          w: Math.max(2, maxX - minX),
          h: Math.max(2, maxY - minY),
          cmds: outCmds,
        };
      };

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
            const svgToScreenPt = (elem, sxPt, syPt) => svgToScreenPtFor(svgEl, elem, sxPt, syPt);
            const extractSvgTextElement = (textEl, pr, pcs, targetGroupId) =>
              extractSvgTextElementFor(svgEl, textEl, pr, pcs, targetGroupId);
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
            for (const prim of svgEl.querySelectorAll('rect, line, circle, ellipse, polyline, polygon, path, text')) {
              if (prim.closest('defs') || prim.closest('marker') || prim.closest('clipPath') || prim.closest('mask')) continue;
              const pr = prim.getBoundingClientRect();
              if (pr.width < 0.5 && pr.height < 0.5) continue;
              const pcs = getComputedStyle(prim);
              if (pcs.display === 'none' || pcs.visibility === 'hidden' || parseFloat(pcs.opacity) < 0.03) continue;
              const ptag = prim.tagName.toLowerCase();
              if (ptag === 'rect' && pr.width >= 6 && pr.height >= 6) {
                const fp = resolveSvgPaint(prim, pcs, 'fill', 'fill', 'bg2');
                const sp = resolveSvgPaint(prim, pcs, 'stroke', 'stroke', fp.none ? 'tx2' : (fp.role === 'bg2' ? 'tx2' : fp.role));
                if (fp.none && sp.none) continue;
                const rxVal = parseFloat(prim.getAttribute('rx') || prim.getAttribute('ry') || '6') || 0;
                const swPx = parseFloat(prim.getAttribute('stroke-width') || pcs.strokeWidth || '1.2') || 1.2;
                const panelObj = {
                  kind: 'panel',
                  x: pr.left, y: pr.top, w: pr.width, h: pr.height,
                  radiusPx: rxVal,
                  noFill: fp.none,
                  fillRole: fp.role || 'bg2',
                  fillTransparency: fp.transparency,
                  noStroke: sp.none,
                  borderRole: sp.role || 'tx2',
                  strokeTransparency: sp.transparency,
                  strokeWidthPx: swPx,
                  dash: resolveSvgDash(prim, pcs),
                  isHighlight: (!fp.none && fp.role !== 'bg2') || (!sp.none && sp.role !== 'tx2'),
                  groupId: svgGrp,
                };
                if (fp.hex) panelObj.fillHex = fp.hex;
                if (sp.hex) panelObj.borderHex = sp.hex;
                elements.push(panelObj);
              } else if ((ptag === 'circle' || ptag === 'ellipse') && pr.width >= 5 && pr.height >= 5) {
                const fp = resolveSvgPaint(prim, pcs, 'fill', 'fill', 'accent1');
                const sp = resolveSvgPaint(prim, pcs, 'stroke', 'stroke', fp.none ? 'accent1' : fp.role);
                if (fp.none && sp.none) continue;
                const swPx = parseFloat(prim.getAttribute('stroke-width') || pcs.strokeWidth || '1.2') || 1.2;
                const ovalObj = {
                  kind: 'oval',
                  x: pr.left, y: pr.top, w: pr.width, h: pr.height,
                  noFill: fp.none,
                  fillRole: fp.role || 'accent1',
                  fillTransparency: fp.transparency,
                  noStroke: sp.none,
                  borderRole: sp.role || fp.role || 'accent1',
                  strokeTransparency: sp.transparency,
                  strokeWidthPx: swPx,
                  dash: resolveSvgDash(prim, pcs),
                  groupId: svgGrp,
                };
                if (fp.hex) ovalObj.fillHex = fp.hex;
                if (sp.hex) ovalObj.borderHex = sp.hex;
                elements.push(ovalObj);
              } else if (ptag === 'polyline') {
                const sp = resolveSvgPaint(prim, pcs, 'stroke', 'stroke', 'tx2');
                if (sp.none) continue;
                const numTokens = (prim.getAttribute('points') || '').match(/[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?/g) || [];
                const rawPts = [];
                for (let pi = 0; pi + 1 < numTokens.length; pi += 2) {
                  rawPts.push(svgToScreenPt(prim, parseFloat(numTokens[pi]), parseFloat(numTokens[pi + 1])));
                }
                if (rawPts.length >= 2) {
                  const hasEndArrow = Boolean(prim.getAttribute('marker-end'));
                  const hasStartArrow = Boolean(prim.getAttribute('marker-start'));
                  const wPx = parseFloat(prim.getAttribute('stroke-width') || pcs.strokeWidth || '1.8') || 1.8;
                  const dash = resolveSvgDash(prim, pcs);
                  for (let si = 0; si < rawPts.length - 1; si++) {
                    const p1 = rawPts[si], p2 = rawPts[si + 1];
                    if (Math.hypot(p2.x - p1.x, p2.y - p1.y) < 1.0) continue;
                    const lnObj = {
                      kind: 'line',
                      x1: p1.x, y1: p1.y, x2: p2.x, y2: p2.y,
                      colorRole: sp.role || 'tx2',
                      strokeTransparency: sp.transparency,
                      widthPx: wPx,
                      dash,
                      hasStartArrow: hasStartArrow && (si === 0),
                      hasEndArrow: hasEndArrow && (si === rawPts.length - 2),
                      groupId: svgGrp,
                    };
                    if (sp.hex) lnObj.colorHex = sp.hex;
                    elements.push(lnObj);
                  }
                }
              } else if (ptag === 'polygon' && pr.width >= 6 && pr.height >= 6) {
                const fp = resolveSvgPaint(prim, pcs, 'fill', 'fill', 'accent1');
                const sp = resolveSvgPaint(prim, pcs, 'stroke', 'stroke', fp.none ? 'accent1' : fp.role);
                if (fp.none && sp.none) continue;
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
                const swPx = parseFloat(prim.getAttribute('stroke-width') || pcs.strokeWidth || '1.2') || 1.2;
                const polyObj = {
                  kind: polyKind,
                  x: pr.left, y: pr.top, w: pr.width, h: pr.height,
                  radiusPx: 4,
                  noFill: fp.none,
                  fillRole: fp.role || 'accent1',
                  fillTransparency: fp.transparency,
                  noStroke: sp.none,
                  borderRole: sp.role || fp.role || 'accent1',
                  strokeTransparency: sp.transparency,
                  strokeWidthPx: swPx,
                  dash: resolveSvgDash(prim, pcs),
                  isHighlight: (!fp.none && fp.role !== 'bg2') || (!sp.none && sp.role !== 'tx2'),
                  groupId: svgGrp,
                };
                if (fp.hex) polyObj.fillHex = fp.hex;
                if (sp.hex) polyObj.borderHex = sp.hex;
                elements.push(polyObj);
              } else if (ptag === 'path') {
                const fp = resolveSvgPaint(prim, pcs, 'fill', 'fill', 'accent1');
                const sp = resolveSvgPaint(prim, pcs, 'stroke', 'stroke', 'tx2');
                if (fp.none && sp.none) continue;
                const dStr = prim.getAttribute('d') || '';
                const hasCurveOrClose = /[CQSTAZ]/i.test(dStr);
                if (fp.none && !hasCurveOrClose) {
                  const rawPts = parsePolylinePath(dStr);
                  if (rawPts && rawPts.length >= 2) {
                    const hasArrow = Boolean(prim.getAttribute('marker-end'));
                    const hasStartArrow = Boolean(prim.getAttribute('marker-start'));
                    const wPx = parseFloat(prim.getAttribute('stroke-width') || pcs.strokeWidth || '1.8') || 1.8;
                    const dash = resolveSvgDash(prim, pcs);
                    const scrPts = rawPts.map(pt => svgToScreenPt(prim, pt.x, pt.y));
                    for (let si = 0; si < scrPts.length - 1; si++) {
                      const p1 = scrPts[si], p2 = scrPts[si + 1];
                      if (Math.hypot(p2.x - p1.x, p2.y - p1.y) < 1.5) continue;
                      const lnObj = {
                        kind: 'line',
                        x1: p1.x, y1: p1.y, x2: p2.x, y2: p2.y,
                        colorRole: sp.role || 'tx2',
                        strokeTransparency: sp.transparency,
                        widthPx: wPx,
                        dash,
                        hasStartArrow: hasStartArrow && (si === 0),
                        hasEndArrow: hasArrow && (si === scrPts.length - 2),
                        groupId: svgGrp,
                      };
                      if (sp.hex) lnObj.colorHex = sp.hex;
                      elements.push(lnObj);
                    }
                    continue;
                  }
                }
                const parsedCmds = parseSvgPathCommands(dStr);
                const scrPath = parsedCmds ? transformPathCmdsToScreen(svgEl, prim, parsedCmds) : null;
                if (scrPath && (scrPath.w >= 2 || scrPath.h >= 2)) {
                  const swPx = parseFloat(prim.getAttribute('stroke-width') || pcs.strokeWidth || '1.8') || 1.8;
                  const custObj = {
                    kind: 'cust_path',
                    x: scrPath.x,
                    y: scrPath.y,
                    w: scrPath.w,
                    h: scrPath.h,
                    cmds: scrPath.cmds,
                    noFill: fp.none,
                    fillRole: fp.role || 'accent1',
                    fillTransparency: fp.transparency,
                    noStroke: sp.none,
                    borderRole: sp.role || 'tx2',
                    strokeTransparency: sp.transparency,
                    strokeWidthPx: swPx,
                    dash: resolveSvgDash(prim, pcs),
                    hasStartArrow: Boolean(prim.getAttribute('marker-start')),
                    hasEndArrow: Boolean(prim.getAttribute('marker-end')),
                    groupId: svgGrp,
                  };
                  if (fp.hex) custObj.fillHex = fp.hex;
                  if (sp.hex) custObj.borderHex = sp.hex;
                  elements.push(custObj);
                }
              } else if (ptag === 'line') {
                const sp = resolveSvgPaint(prim, pcs, 'stroke', 'stroke', 'tx2');
                if (sp.none) continue;
                const p1 = svgToScreenPt(prim, parseFloat(prim.getAttribute('x1') || '0'), parseFloat(prim.getAttribute('y1') || '0'));
                const p2 = svgToScreenPt(prim, parseFloat(prim.getAttribute('x2') || '0'), parseFloat(prim.getAttribute('y2') || '0'));
                const lnObj = {
                  kind: 'line',
                  x1: p1.x, y1: p1.y, x2: p2.x, y2: p2.y,
                  colorRole: sp.role || 'tx2',
                  strokeTransparency: sp.transparency,
                  widthPx: parseFloat(prim.getAttribute('stroke-width') || pcs.strokeWidth || '1.8') || 1.8,
                  dash: resolveSvgDash(prim, pcs),
                  hasStartArrow: Boolean(prim.getAttribute('marker-start')),
                  hasEndArrow: Boolean(prim.getAttribute('marker-end')),
                  groupId: svgGrp,
                };
                if (sp.hex) lnObj.colorHex = sp.hex;
                elements.push(lnObj);
              } else if (ptag === 'text') {
                const txtItem = extractSvgTextElement(prim, pr, pcs, svgGrp);
                if (txtItem) elements.push(txtItem);
              }
            }
            return;
          }
        } catch (_) {
          // Fall back cleanly to hybrid/2x PNG capture on malformed spec
        }
      }

      // Step 2 Hybrid Fallback: Transparent 3x PNG Underlay + Native Editable <text> & <foreignObject> TextBoxes
      if (!el.matches('.c-live-demo')) {
        const candSvgs = tagL === 'svg'
          ? [el]
          : Array.from(el.querySelectorAll('svg:not(.lucide)')).filter(s => isVisible(s));
        if (candSvgs.length === 1) {
          const fbSvg = candSvgs[0];
          const sr = fbSvg.getBoundingClientRect();
          if (sr.width >= 24 && sr.height >= 20) {
            const overlayTexts = [];
            for (const tn of fbSvg.querySelectorAll('text')) {
              if (tn.closest('defs, marker, clipPath, mask')) continue;
              const tr = tn.getBoundingClientRect();
              if (tr.width < 1 || tr.height < 1) continue;
              const tcs = getComputedStyle(tn);
              if (tcs.display === 'none' || tcs.visibility === 'hidden' || parseFloat(tcs.opacity) < 0.05) continue;
              const tItem = extractSvgTextElementFor(fbSvg, tn, tr, tcs, null);
              if (tItem) overlayTexts.push(tItem);
            }
            for (const fo of fbSvg.querySelectorAll('foreignObject')) {
              if (fo.closest('defs, marker, clipPath, mask') || !isVisible(fo)) continue;
              const leafBlocks = Array.from(fo.querySelectorAll('*')).filter(n => isVisible(n) && isLeafTextElement(n));
              const targets = leafBlocks.length > 0 ? leafBlocks : [fo];
              for (const blk of targets) {
                const br = blk.getBoundingClientRect();
                if (br.width < 2 || br.height < 2) continue;
                const bcs = getComputedStyle(blk);
                const bBg = parseRgb(bcs.backgroundColor);
                const foInverted = Boolean(
                  inInvertedSurface ||
                  (bBg && bBg.a >= 0.6 && ((slideIsDark && rgbLum(bBg) > 165) || (!slideIsDark && rgbLum(bBg) < 90)))
                );
                const runs = collectRuns(blk, 'tx1', foInverted);
                if (runs.length === 0) continue;
                const align = bcs.textAlign === 'center' ? 'center' : (bcs.textAlign === 'right' || bcs.textAlign === 'end') ? 'right' : 'left';
                const hasSinglePara = !runs.some(rn => rn.breakAfter);
                const maxFs = runs.reduce((m, rn) => Math.max(m, rn.fontSizePx || 14), 11);
                const isSingle = Boolean(hasSinglePara && (bcs.whiteSpace === 'nowrap' || br.height <= maxFs * 1.7));
                const padW = Math.max(12, br.width * 0.10);
                const tx = align === 'center' ? Math.max(0, br.left - padW / 2) : (align === 'right' ? Math.max(0, br.left - padW) : br.left);
                overlayTexts.push({
                  kind: 'text',
                  x: tx,
                  y: Math.max(0, br.top - 1),
                  w: br.width + padW,
                  h: br.height + 3,
                  rawW: br.width,
                  rawX: br.left,
                  align,
                  valign: isSingle ? 'middle' : 'top',
                  isHeading: false,
                  isSingleLine: isSingle,
                  isSvgLabel: true,
                  runs,
                  groupId: null,
                });
              }
            }
            if (overlayTexts.length > 1) {
              decollideSvgTexts(overlayTexts);
            }
            const ras = await rasterizeInlinedSvgUnderlay(fbSvg, overlayTexts.length > 0);
            if (!ras.failed) {
              const hybGrp = (ras.uri && overlayTexts.length > 0)
                ? (activeGroupId || `tg_hybsvg_${idx}_${++grpSeq}`)
                : (activeGroupId || null);
              if (ras.uri) {
                elements.push({
                  kind: 'image',
                  x: Math.max(0, sr.left),
                  y: Math.max(0, sr.top),
                  w: Math.min(1920 - Math.max(0, sr.left), sr.width),
                  h: Math.min(1080 - Math.max(0, sr.top), sr.height),
                  dataUri: ras.uri,
                  groupId: hybGrp,
                });
              }
              for (const ot of overlayTexts) {
                ot.groupId = hybGrp;
                elements.push(ot);
              }
              if (ras.uri || overlayTexts.length > 0) {
                return;
              }
            }
          }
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
            el.classList.contains('c-delta-pill') ||
            el.classList.contains('c-proof-tag') ||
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
      !prev.isSvgLabel &&
      !cur.isSvgLabel &&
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

