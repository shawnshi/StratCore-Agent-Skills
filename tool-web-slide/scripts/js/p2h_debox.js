async function extractHybridSlide(slideIndex, isSingleDocSlide, enableDebox) {
  const slideSelector = document.querySelector('#deck > section.slide')
    ? '#deck > section.slide'
    : 'section.slide:not(.is-print-clone)';
  const slideEl = isSingleDocSlide
    ? document.querySelector('section.slide')
    : Array.from(document.querySelectorAll(slideSelector))[slideIndex];
  if (!slideEl) return null;

  for (const sel of ['#editToolbar', '#boxLayer', '#overview', '.badge', '#hud', '.nav-zone']) {
    document.querySelectorAll(sel).forEach(el => { el.style.display = 'none'; });
  }

  if (!isSingleDocSlide) {
    const all = Array.from(document.querySelectorAll(slideSelector));
    all.forEach((s, i) => {
      const active = (i === slideIndex);
      s.style.transition = 'none';
      s.style.animation = 'none';
      if (active) {
        s.classList.add('active');
        s.style.opacity = '1';
        s.style.visibility = 'visible';
        s.style.display = 'block';
        s.style.left = '0px';
        s.style.top = '0px';
        s.style.transform = 'none';
        s.style.zIndex = '10';
        s.style.boxShadow = 'none';
      } else {
        s.classList.remove('active');
        s.style.opacity = '0';
        s.style.visibility = 'hidden';
        s.style.zIndex = '0';
      }
    });
  } else {
    slideEl.classList.add('active');
    slideEl.style.transition = 'none';
    slideEl.style.animation = 'none';
    slideEl.style.opacity = '1';
    slideEl.style.visibility = 'visible';
    slideEl.style.display = 'block';
    slideEl.style.left = '0px';
    slideEl.style.top = '0px';
    slideEl.style.transform = 'none';
    slideEl.style.boxShadow = 'none';
    slideEl.querySelectorAll('*').forEach(el => {
      el.style.animation = 'none';
      el.style.transition = 'none';
    });
  }

  if (document.fonts && document.fonts.ready) {
    await document.fonts.ready;
  }
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));

  const slideRect = slideEl.getBoundingClientRect();
  const ox = slideRect.left;
  const oy = slideRect.top;
  const logicalW = slideEl.offsetWidth || parseFloat(getComputedStyle(slideEl).width) || 1920;
  const logicalH = slideEl.offsetHeight || parseFloat(getComputedStyle(slideEl).height) || 1080;
  const scaleX = (slideRect.width > 1 && logicalW > 0) ? (slideRect.width / logicalW) : 1;
  const scaleY = (slideRect.height > 1 && logicalH > 0) ? (slideRect.height / logicalH) : 1;
  let grpSeq = 0;

  let _hybridColorCtx = null;
  function parseRgba(str) {
    if (!str || str === 'transparent' || str === 'none') return { hex: null, alpha: 0, r: 0, g: 0, b: 0 };
    if (str.startsWith('#')) {
      let h = str.slice(1).trim();
      if (h.length === 3 || h.length === 4) {
        h = h.split('').map(c => c + c).join('');
      }
      if (h.length === 6 || h.length === 8) {
        const r = parseInt(h.slice(0, 2), 16);
        const g = parseInt(h.slice(2, 4), 16);
        const b = parseInt(h.slice(4, 6), 16);
        const a = h.length === 8 ? (parseInt(h.slice(6, 8), 16) / 255) : 1;
        if (!Number.isNaN(r) && !Number.isNaN(g) && !Number.isNaN(b) && !Number.isNaN(a)) {
          if (a <= 0.01) return { hex: null, alpha: 0, r, g, b };
          return {
            hex: h.slice(0, 6).toUpperCase(),
            alpha: Math.max(0, Math.min(1, a)),
            r, g, b,
          };
        }
      }
    }
    const m = str.match(/rgba?\(\s*([\d.]+)\s*[,\s]\s*([\d.]+)\s*[,\s]\s*([\d.]+)(?:\s*[,/]\s*([\d.]+%?))?\s*\)/i);
    if (m) {
      const r = Math.max(0, Math.min(255, Math.round(Number(m[1]))));
      const g = Math.max(0, Math.min(255, Math.round(Number(m[2]))));
      const b = Math.max(0, Math.min(255, Math.round(Number(m[3]))));
      let a = 1;
      if (m[4] !== undefined) {
        a = m[4].endsWith('%') ? (parseFloat(m[4]) / 100) : Number(m[4]);
      }
      a = Math.max(0, Math.min(1, Number.isNaN(a) ? 1 : a));
      if (a <= 0.01) return { hex: null, alpha: 0, r, g, b };
      const hex = [r, g, b].map(v => v.toString(16).padStart(2, '0')).join('').toUpperCase();
      return { hex, alpha: a, r, g, b };
    }
    const sm = str.match(/color\(\s*srgb\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)(?:\s*\/\s*([\d.]+%?))?\s*\)/i);
    if (sm) {
      const r = Math.max(0, Math.min(255, Math.round(Number(sm[1]) * 255)));
      const g = Math.max(0, Math.min(255, Math.round(Number(sm[2]) * 255)));
      const b = Math.max(0, Math.min(255, Math.round(Number(sm[3]) * 255)));
      let a = 1;
      if (sm[4] !== undefined) {
        a = sm[4].endsWith('%') ? (parseFloat(sm[4]) / 100) : Number(sm[4]);
      }
      a = Math.max(0, Math.min(1, Number.isNaN(a) ? 1 : a));
      if (a <= 0.01) return { hex: null, alpha: 0, r, g, b };
      const hex = [r, g, b].map(v => v.toString(16).padStart(2, '0')).join('').toUpperCase();
      return { hex, alpha: a, r, g, b };
    }
    try {
      if (!_hybridColorCtx) {
        const c = document.createElement('canvas');
        c.width = 1;
        c.height = 1;
        _hybridColorCtx = c.getContext('2d', { willReadFrequently: true });
      }
      _hybridColorCtx.clearRect(0, 0, 1, 1);
      _hybridColorCtx.fillStyle = 'rgba(0,0,0,0)';
      _hybridColorCtx.fillStyle = str;
      _hybridColorCtx.fillRect(0, 0, 1, 1);
      const px = _hybridColorCtx.getImageData(0, 0, 1, 1).data;
      const a = Math.max(0, Math.min(1, px[3] / 255));
      if (a <= 0.01) return { hex: null, alpha: 0, r: 0, g: 0, b: 0 };
      const hex = [px[0], px[1], px[2]].map(v => v.toString(16).padStart(2, '0')).join('').toUpperCase();
      return { hex, alpha: a, r: px[0], g: px[1], b: px[2] };
    } catch (_) {
      return { hex: null, alpha: 0, r: 0, g: 0, b: 0 };
    }
  }

  function rgbToHex(r, g, b) {
    return [r, g, b]
      .map(v => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0'))
      .join('')
      .toUpperCase();
  }

  function mapFontFace(ff, txt) {
    if (txt && /^[0-9.%+\-—–\/:]+$/.test(txt.trim())) return 'Arial';
    const s = (ff || '').toLowerCase();
    if (!s) return 'Microsoft YaHei';
    if (s.includes('yahei') || s.includes('shs') || s.includes('noto') || s.includes('pingfang') || s.includes('source han')) {
      return 'Microsoft YaHei';
    }
    if (s.startsWith('arial') || s.includes('"arial"') || s.includes("'arial'")) {
      return 'Arial';
    }
    return 'Microsoft YaHei';
  }

  function isBoldWeight(fw) {
    const n = parseInt(fw, 10);
    if (!Number.isNaN(n)) return n >= 600;
    return fw === 'bold' || fw === 'bolder';
  }

  function rectRel(el) {
    const r = el.getBoundingClientRect();
    return {
      x: (r.left - ox) / scaleX,
      y: (r.top - oy) / scaleY,
      w: r.width / scaleX,
      h: r.height / scaleY,
    };
  }

  function isVis(el) {
    if (!(el instanceof Element)) return false;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) <= 0.01) return false;
    return true;
  }

  function hasVisualBox(el, cs) {
    if (el === slideEl || el.classList.contains('canvas')) return false;
    const bg = parseRgba(cs.backgroundColor);
    const hasBgImg = cs.backgroundImage && cs.backgroundImage !== 'none';
    const bt = parseFloat(cs.borderTopWidth) || 0;
    const br = parseFloat(cs.borderRightWidth) || 0;
    const bb = parseFloat(cs.borderBottomWidth) || 0;
    const bl = parseFloat(cs.borderLeftWidth) || 0;
    const tc = parseRgba(cs.borderTopColor);
    const rc = parseRgba(cs.borderRightColor);
    const bc = parseRgba(cs.borderBottomColor);
    const lc = parseRgba(cs.borderLeftColor);
    const anyBorder = (bt > 0 && tc.hex) || (br > 0 && rc.hex) || (bb > 0 && bc.hex) || (bl > 0 && lc.hex);
    const boxShadowInset = (cs.boxShadow || '').includes('inset');
    return Boolean(bg.hex || hasBgImg || anyBorder || boxShadowInset);
  }

  async function renderBgImageToPng(el, box, cs) {
    const bgImg = cs.backgroundImage || '';
    const m = bgImg.match(/url\(["']?(data:[^"')]+)["']?\)/i);
    if (!m) return null;
    const rawUri = m[1];
    const filterStr = cs.filter && cs.filter !== 'none' ? cs.filter : '';
    const bgPos = (cs.backgroundPosition || '0px 0px').trim();
    const bgSize = (cs.backgroundSize || 'auto').trim();
    const br = parseFloat(cs.borderTopLeftRadius) || 0;

    const posParts = bgPos.split(/\s+/).map(v => parseFloat(v) || 0);
    const px = posParts[0] || 0;
    const py = posParts[1] || 0;
    let sw = box.w, sh = box.h;
    const sizeParts = bgSize.split(/\s+/);
    if (sizeParts.length >= 1 && sizeParts[0].endsWith('px')) sw = parseFloat(sizeParts[0]);
    if (sizeParts.length >= 2 && sizeParts[1].endsWith('px')) sh = parseFloat(sizeParts[1]);
    else if (sizeParts[0] === '100%' && (sizeParts[1] === '100%' || !sizeParts[1])) { sw = box.w; sh = box.h; }

    const isNativePptxImg = rawUri.startsWith('data:image/png;') || rawUri.startsWith('data:image/jpeg;');
    const isUncropped = Math.abs(px) < 1.5 && Math.abs(py) < 1.5
      && Math.abs(sw - box.w) < 2.0 && Math.abs(sh - box.h) < 2.0
      && !filterStr && br < 1.0 && isNativePptxImg;
    if (isUncropped) return rawUri;

    return await new Promise((resolve) => {
      const img = new Image();
      img.onload = () => {
        try {
          const scale = 2;
          const cw = Math.max(2, Math.round(box.w * scale));
          const ch = Math.max(2, Math.round(box.h * scale));
          const canvas = document.createElement('canvas');
          canvas.width = cw;
          canvas.height = ch;
          const ctx = canvas.getContext('2d');
          if (filterStr) ctx.filter = filterStr;
          if (br >= 1.0) {
            ctx.beginPath();
            ctx.roundRect(0, 0, cw, ch, br * scale);
            ctx.clip();
          }
          const dw = (bgSize === 'auto' || bgSize === 'contain' || bgSize === 'cover') ? cw : sw * scale;
          const dh = (bgSize === 'auto' || bgSize === 'contain' || bgSize === 'cover') ? ch : sh * scale;
          ctx.drawImage(img, px * scale, py * scale, dw, dh);
          resolve(canvas.toDataURL('image/png'));
        } catch (_) {
          resolve(null);
        }
      };
      img.onerror = () => resolve(null);
      img.src = rawUri;
    });
  }

  async function convertImgElToPngDataUri(imgEl) {
    const src = imgEl.currentSrc || imgEl.src || '';
    if (src.startsWith('data:image/png;') || src.startsWith('data:image/jpeg;')) return src;
    try {
      const nw = imgEl.naturalWidth || 1;
      const nh = imgEl.naturalHeight || 1;
      const sc = Math.min(1, 2400 / Math.max(nw, nh));
      const c = document.createElement('canvas');
      c.width = Math.max(1, Math.round(nw * sc));
      c.height = Math.max(1, Math.round(nh * sc));
      c.getContext('2d').drawImage(imgEl, 0, 0, c.width, c.height);
      return c.toDataURL('image/png');
    } catch (_) {
      return null;
    }
  }

  async function rasterizeSvg(svgEl, box, cs, stripText = false) {
    const clone = svgEl.cloneNode(true);
    const compColor = cs.color || '#000000';
    clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
    clone.setAttribute('width', String(Math.max(1, Math.round(box.w))));
    clone.setAttribute('height', String(Math.max(1, Math.round(box.h))));
    if (!clone.getAttribute('viewBox')) {
      clone.setAttribute('viewBox', `0 0 ${Math.max(1, box.w)} ${Math.max(1, box.h)}`);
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
    const normalizeUrlRef = (val) => {
      const m = String(val || '').match(/url\([^)]*(#[A-Za-z0-9_.:-]+)[^)]*\)/);
      return m ? `url(${m[1]})` : null;
    };
    const origNodes = [svgEl, ...svgEl.querySelectorAll('*')];
    const cloneNodes = [clone, ...clone.querySelectorAll('*')];
    for (let ni = 0; ni < origNodes.length && ni < cloneNodes.length; ni++) {
      const o = origNodes[ni];
      const c = cloneNodes[ni];
      if (!o || !c) continue;
      for (const attr of ['stroke', 'fill', 'color']) {
        if (c.getAttribute(attr) === 'currentColor') {
          c.setAttribute(attr, compColor);
        }
      }
      if (!c.style) continue;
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
      const done = (v) => { if (!settled) { settled = true; resolve(v); } };
      const timer = setTimeout(() => done(null), 2500);
      const img = new Image();
      img.onload = () => {
        clearTimeout(timer);
        try {
          const scale = Math.min(3.0, Math.max(2.0, 2200 / Math.max(box.w, box.h, 1)));
          const canvas = document.createElement('canvas');
          canvas.width = Math.max(4, Math.round(box.w * scale));
          canvas.height = Math.max(4, Math.round(box.h * scale));
          const ctx = canvas.getContext('2d', { willReadFrequently: true });
          ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
          if (stripText) {
            const px = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
            let anyAlpha = false;
            for (let pi = 3; pi < px.length; pi += 16) {
              if (px[pi] >= 6) { anyAlpha = true; break; }
            }
            if (!anyAlpha) {
              done('__EMPTY_UNDERLAY__');
              return;
            }
          }
          done(canvas.toDataURL('image/png'));
        } catch (_) {
          done(null);
        }
      };
      img.onerror = () => {
        clearTimeout(timer);
        done(null);
      };
      img.src = svgUri;
    });
  }

  function extractHybridSvgOverlayTexts(svgEl) {
    const out = [];
    const svgCtm = (typeof svgEl.getScreenCTM === 'function' && svgEl.getScreenCTM()) || null;
    for (const tn of svgEl.querySelectorAll('text')) {
      if (tn.closest('defs, marker, clipPath, mask') || !isVis(tn)) continue;
      const tBox = rectRel(tn);
      if (tBox.w < 1 || tBox.h < 1) continue;
      const tcs = getComputedStyle(tn);
      const ctm = (typeof tn.getScreenCTM === 'function' && tn.getScreenCTM()) || svgCtm;
      const ctmScale = ctm ? Math.max(0.1, Math.hypot(ctm.a, ctm.b) / Math.max(0.1, scaleX)) : 1;
      const anchor = tn.getAttribute('text-anchor') || tcs.textAnchor || 'start';
      const align = anchor === 'middle' ? 'center' : (anchor === 'end' ? 'right' : 'left');
      const tspans = Array.from(tn.querySelectorAll('tspan'));
      const paras = [];
      let curRuns = [];

      const flushPara = () => {
        const valid = curRuns.filter(r => r.text.trim().length > 0);
        if (valid.length > 0) {
          valid[0].text = valid[0].text.replace(/^\s+/, '');
          valid[valid.length - 1].text = valid[valid.length - 1].text.replace(/\s+$/, '');
          paras.push({ align, bullet: false, paraSpaceAfterPt: 0, runs: valid });
        }
        curRuns = [];
      };

      const makeRun = (rawTxt, styleNode, scs) => {
        const cleaned = (rawTxt || '').replace(/[ \t\r\n]+/g, ' ');
        if (!cleaned.trim()) return null;
        const rawFs = parseFloat(scs.fontSize || styleNode.getAttribute('font-size') || '0');
        const fsPx = rawFs > 0 ? Math.max(10, rawFs * ctmScale) : Math.max(10, tBox.h * 0.82);
        const col = parseRgba(scs.fill && !scs.fill.includes('url(') ? scs.fill : (styleNode.getAttribute('fill') || tcs.fill || tcs.color));
        return {
          text: cleaned,
          fontFace: mapFontFace(scs.fontFamily, cleaned),
          fontSizePx: fsPx,
          color: col.hex || '222222',
          bold: isBoldWeight(scs.fontWeight || styleNode.getAttribute('font-weight')),
          italic: scs.fontStyle === 'italic',
        };
      };

      if (tspans.length === 0) {
        const r = makeRun(tn.textContent || '', tn, tcs);
        if (r) curRuns.push(r);
        flushPara();
      } else {
        let prevTop = null, prevBot = null;
        let prevY = tn.getAttribute('y');
        for (const ch of tn.childNodes) {
          if (ch.nodeType === 3) {
            const r = makeRun(ch.nodeValue || '', tn, tcs);
            if (r) curRuns.push(r);
          } else if (ch.nodeType === 1 && ch.tagName.toLowerCase() === 'tspan') {
            if (!isVis(ch)) continue;
            const scs = getComputedStyle(ch);
            const sb = rectRel(ch);
            const dyAttr = ch.getAttribute('dy');
            const yAttr = ch.getAttribute('y');
            const dyVal = dyAttr ? parseFloat(dyAttr) : 0;
            const isNewLine = curRuns.length > 0 && (
              (Number.isFinite(dyVal) && Math.abs(dyVal) > 1.5) ||
              (yAttr !== null && prevY !== null && Math.abs(parseFloat(yAttr) - parseFloat(prevY)) > 2) ||
              (prevTop !== null && prevBot !== null && sb.h > 1 && sb.y >= prevTop + (prevBot - prevTop) * 0.55)
            );
            if (isNewLine) flushPara();
            if (yAttr !== null) prevY = yAttr;
            if (sb.h > 1) { prevTop = sb.y; prevBot = sb.y + sb.h; }
            const r = makeRun(ch.textContent || '', ch, scs);
            if (r) curRuns.push(r);
          }
        }
        flushPara();
      }

      if (paras.length === 0) continue;
      const padW = Math.max(14, tBox.w * 0.14);
      const tx = align === 'center' ? Math.max(0, tBox.x - padW / 2) : (align === 'right' ? Math.max(0, tBox.x - padW) : Math.max(0, tBox.x));
      const th = tBox.h + (paras.length > 1 ? 6 : 3);
      out.push({
        kind: 'text',
        x: tx,
        y: Math.max(0, tBox.y - 1),
        w: Math.min(logicalW - tx, tBox.w + padW),
        h: th,
        rawX: tBox.x,
        rawW: tBox.w,
        tightLeft: tBox.x,
        tightRight: tBox.x + tBox.w,
        tightTop: tBox.y,
        tightBot: tBox.y + tBox.h,
        align,
        valign: paras.length > 1 ? 'top' : 'middle',
        isSingleLine: paras.length === 1,
        isSvgOverlay: true,
        paddingPx: [0, 0, 0, 0],
        paragraphs: paras,
        groupId: null,
      });
    }

    for (const fo of svgEl.querySelectorAll('foreignObject')) {
      if (fo.closest('defs, marker, clipPath, mask') || !isVis(fo)) continue;
      const leafCands = Array.from(fo.querySelectorAll('*')).filter(el => isVis(el) && canUnifyTextContainer(el) && !el.parentElement.closest('foreignObject *') || (isVis(el) && canUnifyTextContainer(el) && el.children.length === 0));
      const targets = [];
      if (canUnifyTextContainer(fo)) {
        targets.push(fo);
      } else {
        for (const d of fo.querySelectorAll('*')) {
          if (!isVis(d)) continue;
          if (targets.some(anc => anc.contains(d))) continue;
          if (canUnifyTextContainer(d)) targets.push(d);
        }
      }
      for (const blk of (targets.length ? targets : leafCands)) {
        const bBox = rectRel(blk);
        if (bBox.w < 2 || bBox.h < 2) continue;
        const tItems = buildTextOrCardText(blk, bBox, getComputedStyle(blk), false, null);
        for (const ti of tItems) {
          ti.isSvgOverlay = true;
          out.push(ti);
        }
      }
    }

    for (let i = 0; i < out.length; i++) {
      const a = out[i];
      for (let j = i + 1; j < out.length; j++) {
        const b = out[j];
        let ix = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
        let iy = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
        if (ix <= 3.5 || iy <= 3.5) continue;
        let minA = Math.max(1, Math.min(a.w * a.h, b.w * b.h));
        if ((ix * iy) / minA <= 0.30) continue;
        for (const t of [a, b]) {
          if (t.rawW && t.w > t.rawW + 4) {
            t.w = t.rawW + 4;
            t.x = t.align === 'center' ? Math.max(0, t.rawX - 2) : (t.align === 'right' ? Math.max(0, t.rawX - 4) : t.rawX);
          }
        }
        ix = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
        iy = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
        minA = Math.max(1, Math.min(a.w * a.h, b.w * b.h));
        if (ix > 3.5 && iy > 3.5 && (ix * iy) / minA > 0.30) {
          if (a.y < b.y && b.y - a.y >= 8) a.h = Math.max(8, b.y - a.y - 1);
          else if (b.y < a.y && a.y - b.y >= 8) b.h = Math.max(8, a.y - b.y - 1);
        }
      }
    }
    return out;
  }

  function trySimpleLineSvg(svgEl, box) {
    const children = Array.from(svgEl.children);
    if (children.length !== 1 || children[0].tagName.toLowerCase() !== 'path') return null;
    const p = children[0];
    const d = (p.getAttribute('d') || '').trim();
    const m = d.match(/^M\s*([-\d.]+)[,\s]+([-\d.]+)\s+L\s*([-\d.]+)[,\s]+([-\d.]+)$/i);
    if (!m) return null;
    const rawX1 = parseFloat(m[1]), rawY1 = parseFloat(m[2]), rawX2 = parseFloat(m[3]), rawY2 = parseFloat(m[4]);
    const vb = (svgEl.viewBox && svgEl.viewBox.baseVal && svgEl.viewBox.baseVal.width > 0 && svgEl.viewBox.baseVal.height > 0)
      ? svgEl.viewBox.baseVal
      : null;
    const vx = vb ? vb.x : 0, vy = vb ? vb.y : 0;
    const sx = vb ? (box.w / vb.width) : 1;
    const sy = vb ? (box.h / vb.height) : 1;
    const x1 = box.x + (rawX1 - vx) * sx;
    const y1 = box.y + (rawY1 - vy) * sy;
    const x2 = box.x + (rawX2 - vx) * sx;
    const y2 = box.y + (rawY2 - vy) * sy;
    if (Math.hypot(x2 - x1, y2 - y1) < 0.5) return null;
    const col = parseRgba(p.getAttribute('stroke') || svgEl.getAttribute('stroke'));
    if (!col.hex) return null;
    const sw = parseFloat(p.getAttribute('stroke-width') || svgEl.getAttribute('stroke-width') || '1') || 1;
    const dash = p.getAttribute('stroke-dasharray') || 'none';
    return {
      kind: 'line',
      x1,
      y1,
      x2,
      y2,
      color: col.hex,
      widthPx: sw,
      dash,
    };
  }

  function resolveBoxFillAndBorders(el, box, cs) {
    const bg = parseRgba(cs.backgroundColor);
    const bgImg = cs.backgroundImage || 'none';
    const rad = parseFloat(cs.borderTopLeftRadius) || 0;
    const bt = parseFloat(cs.borderTopWidth) || 0;
    const br = parseFloat(cs.borderRightWidth) || 0;
    const bb = parseFloat(cs.borderBottomWidth) || 0;
    const bl = parseFloat(cs.borderLeftWidth) || 0;
    const tc = parseRgba(cs.borderTopColor);
    const rc = parseRgba(cs.borderRightColor);
    const bc = parseRgba(cs.borderBottomColor);
    const lc = parseRgba(cs.borderLeftColor);

    const uniformBorder = (bt > 0 && Math.abs(bt - br) < 0.5 && Math.abs(bt - bb) < 0.5 && Math.abs(bt - bl) < 0.5
      && tc.hex && tc.hex === rc.hex && tc.hex === bc.hex && tc.hex === lc.hex);

    let insetBorderHex = null, insetBorderW = 0;
    if (!uniformBorder && (cs.boxShadow || '').includes('inset')) {
      const colMatch = cs.boxShadow.match(/(rgba?\([^)]+\))[^,]*inset/i) || cs.boxShadow.match(/inset[^,]*?(rgba?\([^)]+\))/i);
      if (colMatch) {
        const parsed = parseRgba(colMatch[1]);
        if (parsed.hex) { insetBorderHex = parsed.hex; insetBorderW = 1.5; }
      }
    }

    let fillHex = bg.hex;
    let fillAlpha = bg.alpha;
    let gradSpec = null;
    if (bgImg !== 'none' && bgImg.includes('linear-gradient')) {
      const cols = bgImg.match(/rgba?\([^)]+\)|#[0-9a-fA-F]{3,8}/g);
      if (cols && cols.length) {
        const parsedStops = cols.map(parseRgba).filter(p => p.hex);
        if (!fillHex && parsedStops.length) {
          fillHex = parsedStops[0].hex;
          fillAlpha = parsedStops[0].alpha;
        }
        if (parsedStops.length >= 2) {
          const c0 = parsedStops[0], cN = parsedStops[parsedStops.length - 1];
          const dStop = Math.hypot(c0.r - cN.r, c0.g - cN.g, c0.b - cN.b);
          if (dStop >= 12) {
            let cssAng = 180;
            const am = bgImg.match(/linear-gradient\(\s*([-\d.]+)deg/i);
            if (am) cssAng = Number(am[1]);
            else if (/to\s+right/i.test(bgImg)) cssAng = 90;
            else if (/to\s+left/i.test(bgImg)) cssAng = 270;
            else if (/to\s+top/i.test(bgImg)) cssAng = 0;
            const ooxmlAng = ((Math.round(cssAng - 90) % 360) + 360) % 360;
            gradSpec = `${c0.hex}-${cN.hex}-${ooxmlAng}`;
          }
        }
      }
    }

    return {
      rad, bt, br, bb, bl, tc, rc, bc, lc,
      uniformBorder,
      insetBorderHex,
      insetBorderW,
      fillHex,
      fillAlpha: fillHex ? fillAlpha : 0,
      gradSpec,
      isCircle: (rad >= Math.min(box.w, box.h) / 2 - 1 && Math.abs(box.w - box.h) < 2),
    };
  }

  function emitBoxAndSideBorders(el, box, cs, groupId) {
    const out = [];
    const b = resolveBoxFillAndBorders(el, box, cs);
    if (b.fillHex || b.uniformBorder || b.insetBorderHex) {
      out.push({
        kind: 'shape',
        shape: b.isCircle ? 'ellipse' : 'rect',
        x: box.x, y: box.y, w: box.w, h: box.h,
        radiusPx: b.rad,
        fillColor: b.fillHex,
        fillAlpha: b.fillAlpha,
        gradSpec: b.gradSpec || null,
        borderColor: b.uniformBorder ? b.tc.hex : b.insetBorderHex,
        borderAlpha: b.uniformBorder ? b.tc.alpha : (b.insetBorderHex ? 1 : 0),
        borderWidthPx: b.uniformBorder ? b.bt : b.insetBorderW,
        borderStyle: b.uniformBorder ? cs.borderTopStyle : 'solid',
        groupId: groupId || null,
      });
    }
    if (!b.uniformBorder) {
      function addSide(x1, y1, x2, y2, widthPx, colorInfo, bStyle) {
        if (bStyle === 'dashed' || bStyle === 'dotted') {
          out.push({
            kind: 'line',
            x1, y1, x2, y2,
            color: colorInfo.hex,
            widthPx,
            dash: bStyle === 'dashed' ? '4,3' : '1,2',
            groupId: groupId || null,
          });
        } else {
          out.push({
            kind: 'shape',
            shape: 'rect',
            x: Math.min(x1, x2),
            y: Math.min(y1, y2),
            w: Math.max(widthPx, Math.abs(x2 - x1)),
            h: Math.max(widthPx, Math.abs(y2 - y1)),
            radiusPx: 0,
            fillColor: colorInfo.hex,
            fillAlpha: colorInfo.alpha,
            groupId: groupId || null,
          });
        }
      }
      if (b.bl > 0 && b.lc.hex) addSide(box.x, box.y, box.x, box.y + box.h, b.bl, b.lc, cs.borderLeftStyle);
      if (b.bt > 0 && b.tc.hex) addSide(box.x, box.y, box.x + box.w, box.y, b.bt, b.tc, cs.borderTopStyle);
      if (b.br > 0 && b.rc.hex) addSide(box.x + box.w - b.br, box.y, box.x + box.w - b.br, box.y + box.h, b.br, b.rc, cs.borderRightStyle);
      if (b.bb > 0 && b.bc.hex) addSide(box.x, box.y + box.h - b.bb, box.x + box.w, box.y + box.h - b.bb, b.bb, b.bc, cs.borderBottomStyle);
    }
    return out;
  }

  function extractParagraphsFromElement(innerBox, ics, isVerticalNarrow) {
    const paragraphs = [];
    let currentRuns = [];

    function pushParagraph(pEl, extraSpacePt, bulletColorHex) {
      if (!currentRuns.length) return;
      const pcs = pEl ? getComputedStyle(pEl) : ics;
      let align = pcs.textAlign || 'left';
      if (align === 'start') align = 'left';
      if (align === 'end') align = 'right';
      if (!['left', 'center', 'right', 'justify'].includes(align)) align = 'left';
      const lh = parseFloat(pcs.lineHeight);
      const fs = parseFloat(pcs.fontSize) || 20;
      const maxRunFs = Math.max(fs, ...currentRuns.map(r => r.fontSizePx || 0));
      let lineSpacingPt = 0;
      if (!Number.isNaN(lh) && lh > 0) {
        if (isVerticalNarrow) {
          lineSpacingPt = Math.max(maxRunFs * 0.48, lh * 0.5);
        } else {
          const effectiveLh = lh < maxRunFs ? maxRunFs * 1.15 : lh;
          if (effectiveLh > maxRunFs * 1.04) lineSpacingPt = effectiveLh * 0.5;
        }
      }
      const mb = parseFloat(pcs.marginBottom) || 0;
      paragraphs.push({
        align,
        lineSpacingPt,
        paraSpaceAfterPt: isVerticalNarrow ? 0 : Math.max(mb * 0.5, extraSpacePt || 0),
        bullet: Boolean(bulletColorHex),
        bulletColor: bulletColorHex || null,
        runs: currentRuns,
      });
      currentRuns = [];
    }

    function walkText(node, curParaEl) {
      if (node.nodeType === Node.TEXT_NODE) {
        let txt = node.nodeValue || '';
        const pCs = getComputedStyle(node.parentElement);
        if (!pCs.whiteSpace.startsWith('pre')) {
          txt = txt.replace(/\s+/g, ' ');
        }
        if (!txt) return;
        if (txt === ' ' && currentRuns.length === 0) return;
        const col = parseRgba(pCs.color);
        const fs = parseFloat(pCs.fontSize) || 20;
        const ls = parseFloat(pCs.letterSpacing);
        const charSpacingPt = (!Number.isNaN(ls) && Math.abs(ls) >= 0.4) ? Number((ls * 0.5).toFixed(2)) : 0;
        currentRuns.push({
          text: txt,
          fontSizePx: fs,
          color: col.hex || '000000',
          bold: isBoldWeight(pCs.fontWeight),
          italic: pCs.fontStyle === 'italic',
          fontFace: mapFontFace(pCs.fontFamily, txt),
          charSpacingPt,
          breakAfter: false,
        });
        return;
      }
      if (node.nodeType !== Node.ELEMENT_NODE) return;
      const tag = node.tagName.toLowerCase();
      if (tag === 'br') {
        if (currentRuns.length) currentRuns[currentRuns.length - 1].breakAfter = true;
        return;
      }
      if (tag === 'svg' || tag === 'img') return;

      const ncs = getComputedStyle(node);
      if (ncs.display === 'none' || ncs.visibility === 'hidden') return;

      const parentEl = node.parentElement;
      const parentCs = parentEl ? getComputedStyle(parentEl) : null;
      const inRowFlex = Boolean(parentCs && parentCs.display.includes('flex') && !parentCs.flexDirection.startsWith('column'));

      const isBlockChild = (node !== innerBox) && !inRowFlex && (
        tag === 'div' || tag === 'p' || tag === 'li' || /^h[1-6]$/.test(tag) || ncs.display === 'block' || ncs.display === 'flex'
      );

      if (isBlockChild && currentRuns.length) {
        pushParagraph(curParaEl, 0, null);
      }

      const prevRunCount = currentRuns.length;
      const nextParaEl = isBlockChild ? node : curParaEl;
      for (const ch of node.childNodes) {
        walkText(ch, nextParaEl);
      }

      if (inRowFlex && currentRuns.length > prevRunCount && node.nextSibling) {
        const lastRun = currentRuns[currentRuns.length - 1];
        if (!lastRun.text.endsWith(' ') && !lastRun.breakAfter) {
          lastRun.text += ' ';
        }
      }

      if (isBlockChild && currentRuns.length) {
        let gapPt = 0;
        if (node.nextElementSibling && isVis(node.nextElementSibling)) {
          const r1 = node.getBoundingClientRect();
          const r2 = node.nextElementSibling.getBoundingClientRect();
          if (r2.top > r1.bottom) gapPt = Math.min(18, Math.max(0, (r2.top - r1.bottom) * 0.5));
        }
        let bulletHex = null;
        if (tag === 'li') {
          const bcs = getComputedStyle(node, '::before');
          const bCol = parseRgba(bcs.backgroundColor);
          const tCol = parseRgba(ncs.color);
          bulletHex = bCol.hex || tCol.hex || '333333';
        }
        pushParagraph(node, gapPt, bulletHex);
      }
    }

    walkText(innerBox, innerBox);
    if (currentRuns.length) {
      pushParagraph(innerBox, 0, null);
    }

    for (const p of paragraphs) {
      if (p.runs.length) {
        p.runs[0].text = p.runs[0].text.replace(/^\s+/, '');
        p.runs[p.runs.length - 1].text = p.runs[p.runs.length - 1].text.replace(/\s+$/, '');
        p.runs = p.runs.filter(r => r.text.length > 0);
      }
    }
    return paragraphs.filter(p => p.runs.length > 0);
  }

  function measureTightGlyphBounds(innerBox, fallbackBox) {
    const walker = document.createTreeWalker(innerBox, NodeFilter.SHOW_TEXT);
    const textNodes = [];
    const textRects = [];
    let tn;
    while ((tn = walker.nextNode())) {
      if (!(tn.nodeValue || '').trim()) continue;
      const pe = tn.parentElement;
      if (!pe) continue;
      const pcs = getComputedStyle(pe);
      if (pcs.display === 'none' || pcs.visibility === 'hidden') continue;
      textNodes.push(tn);
      const r = document.createRange();
      r.selectNodeContents(tn);
      for (const rect of Array.from(r.getClientRects())) {
        if (rect.width > 0.5 && rect.height > 0.5) textRects.push(rect);
      }
    }
    let tLeft = fallbackBox.x + ox, tRight = fallbackBox.x + ox + fallbackBox.w;
    let tTop = fallbackBox.y + oy, tBot = fallbackBox.y + oy + fallbackBox.h, maxLineH = 20;
    let lastLeft = tLeft, lastRight = tRight, lastTop = tTop, lastBot = tBot;
    let firstTop = tTop, firstBot = tBot, firstLeft = tLeft;
    if (textRects.length > 0) {
      tLeft = Math.min(...textRects.map(r => r.left));
      tRight = Math.max(...textRects.map(r => r.right));
      tTop = Math.min(...textRects.map(r => r.top));
      tBot = Math.max(...textRects.map(r => r.bottom));
      maxLineH = Math.max(...textRects.map(r => r.height));
      const lastLineRects = textRects.filter(r => r.bottom >= tBot - maxLineH * 0.65);
      if (lastLineRects.length > 0) {
        lastLeft = Math.min(...lastLineRects.map(r => r.left));
        lastRight = Math.max(...lastLineRects.map(r => r.right));
        lastTop = Math.min(...lastLineRects.map(r => r.top));
        lastBot = Math.max(...lastLineRects.map(r => r.bottom));
      }
      const firstLineRects = textRects.filter(r => r.top <= tTop + maxLineH * 0.65);
      if (firstLineRects.length > 0) {
        firstLeft = Math.min(...firstLineRects.map(r => r.left));
        firstTop = Math.min(...firstLineRects.map(r => r.top));
        firstBot = Math.max(...firstLineRects.map(r => r.bottom));
      }
    }
    const isOneVisualLine = textRects.length > 0 && (tBot - tTop) <= maxLineH * 1.35;
    const isNoWrap = textNodes.length > 0 && textNodes.every(n => getComputedStyle(n.parentElement).whiteSpace === 'nowrap');
    return {
      tightLeft: tLeft - ox,
      tightRight: tRight - ox,
      tightTop: tTop - oy,
      tightBot: tBot - oy,
      lastLineLeft: lastLeft - ox,
      lastLineRight: lastRight - ox,
      lastLineTop: lastTop - oy,
      lastLineBot: lastBot - oy,
      firstLineLeft: firstLeft - ox,
      firstLineTop: firstTop - oy,
      firstLineBot: firstBot - oy,
      maxLineH,
      isOneVisualLine,
      isNoWrap,
      hasTextNodes: textNodes.length > 0,
    };
  }

  function canUnifyTextContainer(el) {
    const tag = el.tagName.toLowerCase();
    if (['script', 'style', 'svg', 'img', 'iframe', 'table'].includes(tag)) return false;
    if (el === slideEl || el.classList.contains('canvas')) return false;
    if (!(el.textContent || '').trim()) return false;
    const dn = el.getAttribute('data-n') || '';
    if (dn && !el.querySelector('[data-n], svg, img, table, ul, ol')) {
      const ecsFast = getComputedStyle(el);
      if (!ecsFast.display.includes('grid') && !(ecsFast.display.includes('flex') && !ecsFast.flexDirection.startsWith('column') && el.children.length >= 2)) {
        return true;
      }
    }
    if (tag === 'ul' || tag === 'ol') {
      const ulCs = getComputedStyle(el);
      if (ulCs.display.includes('grid') || (ulCs.display.includes('flex') && !ulCs.flexDirection.startsWith('column'))) {
        return false;
      }
      if (el.querySelector('svg, img, iframe, table')) return false;
      for (const d of el.querySelectorAll('*')) {
        if (!isVis(d)) continue;
        const dcs = getComputedStyle(d);
        if (hasVisualBox(d, dcs)) return false;
        if (dcs.display.includes('grid')) return false;
        if (dcs.display.includes('flex') && !dcs.flexDirection.startsWith('column') && d.children.length >= 2) {
          return false;
        }
      }
      return true;
    }
    if (el.querySelector('svg, img, iframe, table, ul, ol')) return false;
    for (const d of el.querySelectorAll('*')) {
      if (!isVis(d)) continue;
      const dcs = getComputedStyle(d);
      if (hasVisualBox(d, dcs)) return false;
      // Reject multi-column horizontal layout containers (grid or multi-item row flex)
      if (dcs.display.includes('grid')) return false;
      if (dcs.display.includes('flex') && !dcs.flexDirection.startsWith('column') && d.children.length >= 2) {
        return false;
      }
    }
    if (getComputedStyle(el).display.includes('grid')) return false;
    const ecs = getComputedStyle(el);
    if (ecs.display.includes('flex') && !ecs.flexDirection.startsWith('column') && el.children.length >= 2) {
      const hasMultiLineOrMultiCol = el.children.length >= 3 || Array.from(el.children).some(c => c.children.length > 0 || rectRel(c).h > 34);
      if (hasMultiLineOrMultiCol) return false;
    }
    return true;
  }

  function tryExtractFlatGridAsTable(el, box, cs, slideBgHex) {
    if (!cs.display.includes('grid')) return null;
    const kids = Array.from(el.children).filter(isVis);
    if (kids.length < 2) return null;
    for (const k of kids) {
      if (k.querySelector('svg, img, iframe, table, ul, ol')) return null;
      const kcs = getComputedStyle(k);
      const rad = parseFloat(kcs.borderTopLeftRadius) || 0;
      if (rad > 5.5) return null;
      for (const desc of k.querySelectorAll('*')) {
        if (!isVis(desc)) continue;
        if (hasVisualBox(desc, getComputedStyle(desc))) return null;
      }
      if (!(k.textContent || '').trim()) return null;
    }

    const rects = kids.map(k => ({ el: k, r: rectRel(k), cs: getComputedStyle(k) }));
    // Group into rows by top coordinate (within 8px)
    const rowBuckets = [];
    for (const item of rects) {
      let placed = false;
      for (const rb of rowBuckets) {
        if (Math.abs(rb.top - item.r.y) <= 8) {
          rb.items.push(item);
          placed = true;
          break;
        }
      }
      if (!placed) rowBuckets.push({ top: item.r.y, items: [item] });
    }
    rowBuckets.sort((a, b) => a.top - b.top);
    const colCount = rowBuckets[0].items.length;
    if (colCount < 2) return null;
    for (const rb of rowBuckets) {
      if (rb.items.length !== colCount) return null;
      rb.items.sort((a, b) => a.r.x - b.r.x);
    }

    const colWidths = [];
    for (let c = 0; c < colCount; c++) {
      const nextX = c < colCount - 1 ? rowBuckets[0].items[c + 1].r.x : (box.x + box.w);
      const curX = c === 0 ? box.x : rowBuckets[0].items[c].r.x;
      colWidths.push(Math.max(30, nextX - curX));
    }
    const colGapPx = colCount > 1
      ? Math.max(0, rowBuckets[0].items[1].r.x - (rowBuckets[0].items[0].r.x + rowBuckets[0].items[0].r.w))
      : 0;
    const rowGapPx = rowBuckets.length > 1
      ? Math.max(0, rowBuckets[1].top - (rowBuckets[0].top + rowBuckets[0].items[0].r.h))
      : 0;

    const rows = rowBuckets.map(rb => rb.items.map(cell => {
      const b = resolveBoxFillAndBorders(cell.el, cell.r, cell.cs);
      const paras = extractParagraphsFromElement(cell.el, cell.cs, false);
      const padTop = (parseFloat(cell.cs.paddingTop) || 6) + b.bt;
      const padRight = (parseFloat(cell.cs.paddingRight) || 8) + b.br;
      const padBottom = (parseFloat(cell.cs.paddingBottom) || 6) + b.bb;
      const padLeft = (parseFloat(cell.cs.paddingLeft) || 8) + b.bl;
      return {
        fillColor: b.fillHex || slideBgHex || 'FFFFFF',
        topBorderColor: b.bt > 0 && b.tc.hex ? b.tc.hex : null,
        topBorderPt: b.bt > 0 ? b.bt * 0.5 : 0,
        leftBorderColor: b.bl > 0 && b.lc.hex ? b.lc.hex : null,
        leftBorderPt: b.bl > 0 ? b.bl * 0.5 : 0,
        uniformBorderColor: b.uniformBorder && b.tc.hex ? b.tc.hex : null,
        uniformBorderPt: b.uniformBorder ? b.bt * 0.5 : 0,
        paddingPx: [padTop, padRight, padBottom, padLeft],
        paragraphs: paras,
      };
    }));

    return {
      kind: 'hybrid_table',
      x: box.x,
      y: box.y,
      w: box.w,
      h: box.h,
      colWidths,
      colGapPt: colGapPx * 0.5,
      rowGapPt: rowGapPx * 0.5,
      gapColor: slideBgHex || 'FFFFFF',
      rows,
    };
  }

  function extractNativeHtmlTable(tblEl, box, slideBgHex) {
    const trs = Array.from(tblEl.rows || tblEl.querySelectorAll('tr')).filter(tr => tr.closest('table') === tblEl && isVis(tr));
    let maxCols = 0;
    const colWidthsAcc = [];
    const scanOcc = trs.map(() => new Set());
    for (let rIdx = 0; rIdx < trs.length; rIdx++) {
      const cells = Array.from(trs[rIdx].children).filter(c => (c.tagName === 'TH' || c.tagName === 'TD') && isVis(c));
      let colCursor = 0;
      for (const c of cells) {
        while (scanOcc[rIdx].has(colCursor)) colCursor++;
        const csSpan = Math.max(1, parseInt(c.getAttribute('colspan') || '1', 10) || 1);
        const rsSpan = Math.max(1, parseInt(c.getAttribute('rowspan') || '1', 10) || 1);
        for (let dr = 0; dr < rsSpan && rIdx + dr < trs.length; dr++) {
          for (let dc = 0; dc < csSpan; dc++) scanOcc[rIdx + dr].add(colCursor + dc);
        }
        if (csSpan === 1) {
          const cw = Math.max(24, c.getBoundingClientRect().width / scaleX);
          while (colWidthsAcc.length <= colCursor) colWidthsAcc.push(0);
          if (colWidthsAcc[colCursor] <= 0) colWidthsAcc[colCursor] = cw;
        }
        colCursor += csSpan;
        maxCols = Math.max(maxCols, colCursor);
      }
    }
    const fallbackW = Math.max(24, box.w / Math.max(1, maxCols));
    const colWidths = Array.from({ length: maxCols }, (_, ci) => (colWidthsAcc[ci] > 0 ? colWidthsAcc[ci] : fallbackW));

    const rows = [];
    const buildOcc = trs.map(() => new Set());
    for (let rIdx = 0; rIdx < trs.length; rIdx++) {
      const tr = trs[rIdx];
      const cells = Array.from(tr.children).filter(c => (c.tagName === 'TH' || c.tagName === 'TD') && isVis(c));
      let colCursor = 0;
      const rowCells = [];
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
        const cr = rectRel(c);
        const b = resolveBoxFillAndBorders(c, cr, ccs);
        const trBg = parseRgba(getComputedStyle(tr).backgroundColor);
        const paras = extractParagraphsFromElement(c, ccs, false);
        rowCells.push({
          fillColor: b.fillHex || trBg.hex || slideBgHex || 'FFFFFF',
          topBorderColor: b.bt > 0 && b.tc.hex ? b.tc.hex : 'D0D7DE',
          topBorderPt: b.bt > 0 ? b.bt * 0.5 : 0.5,
          uniformBorderColor: (b.tc.hex || b.bc.hex || 'D0D7DE'),
          uniformBorderPt: Math.max(0.5, Math.max(b.bt, b.bb) * 0.5),
          paddingPx: [
            parseFloat(ccs.paddingTop) || 6,
            parseFloat(ccs.paddingRight) || 8,
            parseFloat(ccs.paddingBottom) || 6,
            parseFloat(ccs.paddingLeft) || 8,
          ],
          colspan: csSpan,
          rowspan: rsSpan,
          paragraphs: paras,
        });
      }
      if (rowCells.length > 0) rows.push(rowCells);
    }
    if (!rows.length) return null;
    return {
      kind: 'hybrid_table',
      x: box.x, y: box.y, w: box.w, h: box.h,
      colWidths,
      colGapPt: 0,
      rowGapPt: 0,
      gapColor: slideBgHex || 'FFFFFF',
      rows,
    };
  }

  function buildTextOrCardText(el, box, cs, asCardShape, groupId) {
    let innerBox = el;
    if (el.getAttribute('data-n') && el.children.length === 1 && el.children[0].tagName.toLowerCase() === 'div') {
      const innerCs = getComputedStyle(el.children[0]);
      if (innerCs.display === 'flex' || innerCs.position === 'absolute') {
        innerBox = el.children[0];
      }
    }
    const ics = getComputedStyle(innerBox);
    const isVerticalNarrow = box.w < 42 && box.h > box.w * 2;

    let valign = 'top';
    for (const checkCs of [cs, ics]) {
      if (checkCs.display.includes('flex')) {
        if (checkCs.flexDirection.startsWith('column')) {
          if (checkCs.justifyContent === 'center') valign = 'middle';
          else if (checkCs.justifyContent.includes('end')) valign = 'bottom';
        } else {
          if (checkCs.alignItems === 'center') valign = 'middle';
          else if (checkCs.alignItems.includes('end')) valign = 'bottom';
        }
      }
    }

    const cleanParas = extractParagraphsFromElement(innerBox, ics, isVerticalNarrow);
    if (!cleanParas.length) return [];

    const isList = el.tagName === 'UL' || el.tagName === 'OL';
    let pad = [
      (parseFloat(ics.paddingTop) || parseFloat(cs.paddingTop) || 0) + (innerBox === el ? (parseFloat(cs.borderTopWidth) || 0) : 0),
      (parseFloat(ics.paddingRight) || parseFloat(cs.paddingRight) || 0) + (innerBox === el ? (parseFloat(cs.borderRightWidth) || 0) : 0),
      (parseFloat(ics.paddingBottom) || parseFloat(cs.paddingBottom) || 0) + (innerBox === el ? (parseFloat(cs.borderBottomWidth) || 0) : 0),
      (parseFloat(ics.paddingLeft) || parseFloat(cs.paddingLeft) || 0) + (innerBox === el ? (parseFloat(cs.borderLeftWidth) || 0) : 0),
    ];
    if (isList) {
      // Native PowerPoint bullet already indents text; clear li paddingLeft duplication
      pad[3] = Math.max(0, (parseFloat(cs.paddingLeft) || 0));
    }

    const gm = measureTightGlyphBounds(innerBox, box);
    const hasBreak = cleanParas.length > 1 || cleanParas.some(p => p.runs.some(r => r.breakAfter));
    const isSingleLine = (gm.isOneVisualLine && !hasBreak) || (gm.isNoWrap && !hasBreak);
    const mainAlign = cleanParas[0].align || 'left';

    if (asCardShape) {
      const b = resolveBoxFillAndBorders(el, box, cs);
      const out = [];
      const hasSideBars = !b.uniformBorder && (
        (b.bl > 0 && b.lc.hex) || (b.bt > 0 && b.tc.hex) || (b.br > 0 && b.rc.hex) || (b.bb > 0 && b.bc.hex)
      );
      const pairGroup = hasSideBars ? (groupId || `cg_${++grpSeq}`) : (groupId || null);
      if (!isSingleLine && pad[1] >= 8) {
        pad[1] = Math.max(2, pad[1] - 5);
      }
      out.push({
        kind: 'card_text',
        shape: b.isCircle ? 'ellipse' : 'rect',
        x: box.x, y: box.y, w: box.w, h: box.h,
        radiusPx: b.rad,
        fillColor: b.fillHex,
        fillAlpha: b.fillAlpha,
        gradSpec: b.gradSpec || null,
        borderColor: b.uniformBorder ? b.tc.hex : b.insetBorderHex,
        borderAlpha: b.uniformBorder ? b.tc.alpha : (b.insetBorderHex ? 1 : 0),
        borderWidthPx: b.uniformBorder ? b.bt : b.insetBorderW,
        borderStyle: b.uniformBorder ? cs.borderTopStyle : 'solid',
        align: mainAlign,
        valign,
        fit: 'shrink',
        paddingPx: pad,
        paragraphs: cleanParas,
        groupId: pairGroup,
      });
      if (hasSideBars) {
        const sideOnly = emitBoxAndSideBorders(el, box, cs, pairGroup).slice(b.fillHex || b.insetBorderHex ? 1 : 0);
        out.push(...sideOnly);
      }
      return out;
    }

    // Find nearest right-hand horizontal neighbor in flex/grid row to prevent width expansion crowding
    let rightLimitX = 1920;
    let curAnc = el;
    for (let depth = 0; depth < 3 && curAnc && curAnc !== slideEl; depth++) {
      const sib = curAnc.nextElementSibling;
      if (sib && isVis(sib)) {
        const sr = rectRel(sib);
        if (sr.w >= 4 && sr.x >= box.x + box.w - 2 && Math.min(sr.y + sr.h, box.y + box.h) > Math.max(sr.y, box.y)) {
          rightLimitX = Math.min(rightLimitX, sr.x + 2);
          break;
        }
      }
      curAnc = curAnc.parentElement;
    }

    let x = box.x, y = box.y, w = box.w, h = box.h;
    const textSpanW = Math.max(0, gm.tightRight - gm.tightLeft);
    if (isSingleLine || gm.isNoWrap) {
      if (gm.hasTextNodes && gm.tightLeft < x) {
        x = Math.max(0, gm.tightLeft - 2);
      }
      const neededW = textSpanW * 1.07 + pad[1] + pad[3] + 14;
      const boxNeededW = w + Math.min(28, Math.max(12, w * 0.06));
      const targetW = Math.min(Math.max(w, rightLimitX - x), Math.max(boxNeededW, neededW));
      const extra = Math.max(0, targetW - w);
      if (mainAlign === 'center') {
        const shift = Math.min(x, extra / 2);
        x -= shift;
        w = Math.min(1920 - x, targetW);
      } else if (mainAlign === 'right') {
        const shift = Math.min(x, extra);
        x -= shift;
        w = Math.min(1920 - x, w + extra);
      } else {
        w = Math.min(1920 - x, targetW);
      }
    } else {
      w = Math.min(Math.max(w, rightLimitX - x), w + 4);
      if (!isVerticalNarrow) h = Math.min(1080 - y, h + 4);
    }

    if (cleanParas.length > 0) {
      cleanParas[0]._anchorLeft = gm.firstLineLeft;
      cleanParas[0]._anchorTop = gm.firstLineTop;
      cleanParas[0]._anchorBot = gm.firstLineBot;
    }

    return [{
      kind: 'text',
      x, y, w, h,
      origW: box.w,
      tightLeft: gm.tightLeft,
      tightRight: gm.tightRight,
      tightTop: gm.tightTop,
      tightBot: gm.tightBot,
      lastLineLeft: gm.lastLineLeft,
      lastLineRight: gm.lastLineRight,
      lastLineTop: gm.lastLineTop,
      lastLineBot: gm.lastLineBot,
      maxLineH: gm.maxLineH,
      isVerticalNarrow,
      align: mainAlign,
      valign,
      isSingleLine,
      paddingPx: pad,
      paragraphs: cleanParas,
      groupId: groupId || null,
    }];
  }

  const slideBgParsed = parseRgba(getComputedStyle(slideEl).backgroundColor);
  const slideBgHex = slideBgParsed.hex || 'FFFFFF';
  const items = [];

  async function traverse(el, activeGroupId) {
    if (!isVis(el)) return;
    const tag = el.tagName.toLowerCase();
    if (['script', 'style', 'iframe'].includes(tag)) return;

    const cs = getComputedStyle(el);
    const box = rectRel(el);

    if (tag === 'svg') {
      if (box.w < 0.5 && box.h < 0.5) return;
      const lineItem = trySimpleLineSvg(el, box);
      if (lineItem) {
        lineItem.groupId = activeGroupId || null;
        items.push(lineItem);
      } else {
        const overlayTexts = (box.w >= 24 && box.h >= 18) ? extractHybridSvgOverlayTexts(el) : [];
        const pngUri = await rasterizeSvg(el, box, cs, overlayTexts.length > 0);
        if (overlayTexts.length > 0 && pngUri) {
          const hasUnderlay = pngUri !== '__EMPTY_UNDERLAY__';
          const hybGrp = hasUnderlay ? (activeGroupId || `dbx_svg_${++grpSeq}`) : (activeGroupId || null);
          if (hasUnderlay) {
            items.push({
              kind: 'image',
              x: box.x, y: box.y, w: box.w, h: box.h,
              dataUri: pngUri,
              isSvgUnderlay: true,
              groupId: hybGrp,
            });
          }
          for (const ot of overlayTexts) {
            ot.groupId = hybGrp;
            items.push(ot);
          }
        } else {
          const fallbackUri = (pngUri && pngUri !== '__EMPTY_UNDERLAY__')
            ? pngUri
            : await rasterizeSvg(el, box, cs, false);
          if (fallbackUri && fallbackUri !== '__EMPTY_UNDERLAY__') {
            items.push({ kind: 'image', x: box.x, y: box.y, w: box.w, h: box.h, dataUri: fallbackUri, groupId: activeGroupId || null });
          }
        }
      }
      return;
    }

    if (tag === 'img' && el.src) {
      if (box.w >= 1 && box.h >= 1 && el.complete && el.naturalWidth > 0) {
        const pngUri = await convertImgElToPngDataUri(el);
        if (pngUri) {
          items.push({ kind: 'image', x: box.x, y: box.y, w: box.w, h: box.h, dataUri: pngUri, groupId: activeGroupId || null });
        }
      }
      return;
    }

    if (tag === 'table' && box.w >= 10 && box.h >= 10) {
      const tbl = extractNativeHtmlTable(el, box, slideBgHex);
      if (tbl) items.push(tbl);
      return;
    }

    // Flat multi-column CSS Grid -> native editable PowerPoint Table
    if (el !== slideEl && !activeGroupId && cs.display.includes('grid') && box.w >= 120 && box.h >= 28) {
      const gridTbl = tryExtractFlatGridAsTable(el, box, cs, slideBgHex);
      if (gridTbl) {
        items.push(gridTbl);
        return;
      }
    }

    // Background image element (e.g. Picture 1, header/footer frame)
    if (el !== slideEl && cs.backgroundImage && cs.backgroundImage.includes('url(') && box.w >= 1 && box.h >= 1) {
      const uri = await renderBgImageToPng(el, box, cs);
      if (uri) {
        items.push({ kind: 'image', x: box.x, y: box.y, w: box.w, h: box.h, dataUri: uri, isBgLayer: box.w >= 800 && box.h >= 400, groupId: activeGroupId || null });
      }
      if (!el.children.length && !(el.textContent || '').trim()) return;
    }

    const visBox = box.w >= 0.5 && box.h >= 0.5 && hasVisualBox(el, cs) && !(cs.backgroundImage && cs.backgroundImage.includes('url('));

    // Unified card_text: visible box whose entire content is pure text/paragraphs!
    if (visBox && canUnifyTextContainer(el)) {
      const unified = buildTextOrCardText(el, box, cs, true, activeGroupId);
      items.push(...unified);
      return;
    }

    let nextGroupId = activeGroupId || null;
    if (visBox) {
      // Composite card group if bounded card without nested tables
      if (!nextGroupId && box.w >= 60 && box.w < 1760 && box.h >= 36 && box.h < 900 && !el.querySelector('table')) {
        // Avoid grouping giant outer region wrappers that contain >4 distinct sub-cards
        const subBoxes = Array.from(el.querySelectorAll('*')).filter(d => isVis(d) && hasVisualBox(d, getComputedStyle(d)));
        if (subBoxes.length >= 1 && subBoxes.length <= 8) {
          nextGroupId = `cg_${++grpSeq}`;
        }
      }
      for (const sh of emitBoxAndSideBorders(el, box, cs, nextGroupId)) {
        items.push(sh);
      }
    }

    if (canUnifyTextContainer(el)) {
      const tItems = buildTextOrCardText(el, box, cs, false, nextGroupId);
      items.push(...tItems);
      return;
    }

    const orderedChildren = Array.from(el.children).map((ch, idx) => {
      const zRaw = getComputedStyle(ch).zIndex;
      const zVal = (zRaw && zRaw !== 'auto' && !Number.isNaN(parseInt(zRaw, 10))) ? parseInt(zRaw, 10) : 0;
      return { ch, idx, zVal };
    });
    orderedChildren.sort((a, b) => (a.zVal - b.zVal) || (a.idx - b.idx));
    for (const entry of orderedChildren) {
      await traverse(entry.ch, nextGroupId);
    }
  }

  await traverse(slideEl, null);

  // Prune completely occluded underlay text/shapes hidden behind later opaque overlay cards
  (function pruneOccludedItems() {
    const dead = new Set();
    for (let i = 0; i < items.length; i++) {
      const a = items[i];
      if (a.kind !== 'text' && a.kind !== 'shape') continue;
      if (a.kind === 'shape' && (a.w >= 1200 || a.h >= 800)) continue;
      const ax1 = a.kind === 'text' ? a.tightLeft : a.x;
      const ay1 = a.kind === 'text' ? a.tightTop : a.y;
      const ax2 = a.kind === 'text' ? a.tightRight : (a.x + a.w);
      const ay2 = a.kind === 'text' ? a.tightBot : (a.y + a.h);
      const aArea = Math.max(1, (ax2 - ax1) * (ay2 - ay1));

      for (let j = i + 1; j < items.length; j++) {
        const b = items[j];
        if (b.kind !== 'shape' && b.kind !== 'card_text') continue;
        if (!b.fillColor || (b.fillAlpha !== undefined && b.fillAlpha < 0.95)) continue;
        if (a.kind === 'text') {
          const ix = Math.max(0, Math.min(ax2, b.x + b.w) - Math.max(ax1, b.x));
          const iy = Math.max(0, Math.min(ay2, b.y + b.h) - Math.max(ay1, b.y));
          if (ix * iy >= aArea * 0.90) {
            dead.add(i);
            break;
          }
        } else if (ax1 >= b.x + 1 && ay1 >= b.y + 1 && ax2 <= b.x + b.w - 1 && ay2 <= b.y + b.h - 1) {
          dead.add(i);
          break;
        }
      }
    }
    if (dead.size > 0) {
      const kept = [];
      for (let i = 0; i < items.length; i++) {
        if (!dead.has(i)) kept.push(items[i]);
      }
      items.length = 0;
      items.push(...kept);
    }
  })();

  // Pre-decode full-slide background rasters once for both Stage C (stitching barrier) and Stage D (deboxing)
  const bgCanvases = new Map();
  for (let i = 0; i < items.length; i++) {
    const it = items[i];
    if (it.kind !== 'image' || !it.isBgLayer || !it.dataUri) continue;
    const cw = Math.round(it.w), ch = Math.round(it.h);
    if (cw < 800 || ch < 400) continue;
    const loadedImg = await new Promise((resolve) => {
      const im = new Image();
      im.onload = () => resolve(im);
      im.onerror = () => resolve(null);
      im.src = it.dataUri;
    });
    if (!loadedImg) continue;
    const canvas = document.createElement('canvas');
    canvas.width = cw;
    canvas.height = ch;
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    ctx.drawImage(loadedImg, 0, 0, cw, ch);
    const imgData = ctx.getImageData(0, 0, cw, ch);
    bgCanvases.set(i, { canvas, ctx, imgData, data: imgData.data, cw, ch, bgItem: it });
  }

  function distRgb3(a, b) {
    return Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
  }

  function hexLuminance(hex) {
    if (!hex || hex.length !== 6) return 0;
    const r = parseInt(hex.slice(0, 2), 16) / 255;
    const g = parseInt(hex.slice(2, 4), 16) / 255;
    const b = parseInt(hex.slice(4, 6), 16) / 255;
    return 0.299 * r + 0.587 * g + 0.114 * b;
  }

  function findActiveBgRaster() {
    for (const [idx, entry] of bgCanvases.entries()) {
      const liveIdx = items.indexOf(entry.bgItem);
      entry.bgIdx = liveIdx >= 0 ? liveIdx : idx;
      if (liveIdx >= 0) return entry;
    }
    return null;
  }

  function isCoveredByOpaqueShapeAfter(sx, sy, afterIdx) {
    for (let k = Math.max(0, afterIdx + 1); k < items.length; k++) {
      const it = items[k];
      if ((it.kind === 'shape' || it.kind === 'card_text') && it.fillColor && (it.fillAlpha === undefined || it.fillAlpha >= 0.92)) {
        if (sx >= it.x && sx <= it.x + it.w && sy >= it.y && sy <= it.y + it.h) return true;
      }
    }
    return false;
  }

  function getBgPx(bgEntry, sx, sy) {
    const x = Math.max(0, Math.min(bgEntry.cw - 1, Math.round(sx - bgEntry.bgItem.x)));
    const y = Math.max(0, Math.min(bgEntry.ch - 1, Math.round(sy - bgEntry.bgItem.y)));
    const off = (y * bgEntry.cw + x) * 4;
    const d = bgEntry.data;
    return [d[off], d[off + 1], d[off + 2], d[off + 3]];
  }

  function sampleBoxMedianBg(bgEntry, l, t, r, b) {
    const pts = [];
    const w = Math.max(2, r - l), h = Math.max(2, b - t);
    for (let gy = 0; gy < 3; gy++) {
      for (let gx = 0; gx < 5; gx++) {
        pts.push(getBgPx(bgEntry, l + (w * (gx + 0.5)) / 5, t + (h * (gy + 0.5)) / 3));
      }
    }
    const rs = pts.map(p => p[0]).sort((x, y) => x - y);
    const gs = pts.map(p => p[1]).sort((x, y) => x - y);
    const bs = pts.map(p => p[2]).sort((x, y) => x - y);
    return [rs[7], gs[7], bs[7]];
  }

  function hasRasterObstacleBetween(boxA, boxB, isHoriz) {
    const bgEntry = findActiveBgRaster();
    if (!bgEntry) return false;
    const bgA = sampleBoxMedianBg(bgEntry, boxA.tightLeft, boxA.tightTop, boxA.tightRight, boxA.tightBot);
    const bgB = sampleBoxMedianBg(bgEntry, boxB.tightLeft, boxB.tightTop, boxB.tightRight, boxB.tightBot);
    if (distRgb3(bgA, bgB) > 20) return true;

    if (isHoriz) {
      const xStart = Math.round(boxA.tightRight + 1);
      const xEnd = Math.round(boxB.tightLeft - 1);
      if (xEnd <= xStart) return false;
      const yTop = Math.max(boxA.tightTop, boxB.tightTop);
      const yBot = Math.min(boxA.tightBot, boxB.tightBot);
      const ySpan = Math.max(4, yBot - yTop);
      let hitRays = 0;
      for (const f of [0.25, 0.50, 0.75]) {
        const y = yTop + ySpan * f;
        for (let x = xStart; x <= xEnd; x++) {
          if (distRgb3(getBgPx(bgEntry, x, y), bgA) > 20) { hitRays++; break; }
        }
      }
      return hitRays >= 2 || (hitRays >= 1 && (xEnd - xStart) >= 8);
    } else {
      const yStart = Math.round(boxA.tightBot + 1);
      const yEnd = Math.round(boxB.tightTop - 1);
      if (yEnd <= yStart) return false;
      const xLeft = Math.max(boxA.tightLeft, boxB.tightLeft);
      const xRight = Math.min(boxA.tightRight, boxB.tightRight);
      const xSpan = Math.max(8, xRight - xLeft);
      let hitRays = 0;
      for (const f of [0.25, 0.50, 0.75]) {
        const x = xLeft + xSpan * f;
        for (let y = yStart; y <= yEnd; y++) {
          if (distRgb3(getBgPx(bgEntry, x, y), bgA) > 20) { hitRays++; break; }
        }
      }
      return hitRays >= 2;
    }
  }

  function hasRasterBulletBefore(tItem) {
    const bgEntry = findActiveBgRaster();
    if (!bgEntry) return false;
    const bg = sampleBoxMedianBg(bgEntry, tItem.tightLeft, tItem.tightTop, tItem.tightRight, tItem.tightBot);
    const x1 = Math.max(4, Math.round(tItem.tightLeft - 24));
    const x2 = Math.max(x1, Math.round(tItem.tightLeft - 4));
    const y1 = Math.round(tItem.tightTop + 2);
    const y2 = Math.round(Math.min(tItem.tightBot - 2, tItem.tightTop + 24));
    if (isCoveredByOpaqueShapeAfter((x1 + x2) / 2, (y1 + y2) / 2, bgEntry.bgIdx ?? 0)) return false;
    let dotPx = 0;
    for (let y = y1; y <= y2; y += 2) {
      for (let x = x1; x <= x2; x += 2) {
        if (distRgb3(getBgPx(bgEntry, x, y), bg) > 28) dotPx++;
      }
    }
    return dotPx >= 3 && dotPx <= 45;
  }

  // =========================================================================
  // Stage C: Two-Phase Geometric Run Stitcher for Floating Text Items
  // =========================================================================
  function primaryFontSize(tItem) {
    let fs = 18;
    for (const p of tItem.paragraphs || []) {
      for (const r of p.runs || []) {
        if (r.fontSizePx) fs = Math.max(fs, r.fontSizePx);
      }
    }
    return fs;
  }

  function fullTextOf(tItem) {
    return (tItem.paragraphs || []).map(p => (p.runs || []).map(r => r.text).join('')).join('\n');
  }

  function enclosingShapeIdx(x, y) {
    let best = -1;
    let bestArea = Infinity;
    for (let i = 0; i < items.length; i++) {
      const it = items[i];
      if (it.kind !== 'shape' || it.w < 20 || it.h < 16) continue;
      if (x >= it.x - 4 && x <= it.x + it.w + 4 && y >= it.y - 4 && y <= it.y + it.h + 4) {
        const area = it.w * it.h;
        if (area < bestArea) {
          bestArea = area;
          best = i;
        }
      }
    }
    return best;
  }

  function hasVerticalDividerBetween(x1Right, x2Left, yTop, yBot) {
    const lo = Math.min(x1Right, x2Left) - 2;
    const hi = Math.max(x1Right, x2Left) + 2;
    for (const it of items) {
      if (it.kind === 'shape' && it.w <= 10 && it.h >= 12) {
        if (it.x >= lo && it.x <= hi && it.y < yBot && (it.y + it.h) > yTop) return true;
      }
      if (it.kind === 'line' && Math.abs(it.x1 - it.x2) <= 4 && Math.abs(it.y2 - it.y1) >= 12) {
        if (it.x1 >= lo && it.x1 <= hi && Math.min(it.y1, it.y2) < yBot && Math.max(it.y1, it.y2) > yTop) return true;
      }
    }
    return false;
  }

  function hasHorizontalDividerBetween(y1Bot, y2Top, xLeft, xRight) {
    const lo = Math.min(y1Bot, y2Top) - 3;
    const hi = Math.max(y1Bot, y2Top) + 3;
    for (const it of items) {
      if (it.kind === 'shape' && it.h <= 8 && it.w >= 24) {
        if (it.y >= lo && it.y <= hi && it.x < xRight && (it.x + it.w) > xLeft) return true;
      }
      if (it.kind === 'line' && Math.abs(it.y1 - it.y2) <= 4 && Math.abs(it.x2 - it.x1) >= 24) {
        if (it.y1 >= lo && it.y1 <= hi && Math.min(it.x1, it.x2) < xRight && Math.max(it.x1, it.x2) > xLeft) return true;
      }
    }
    return false;
  }

  function isVerticalCharStack(tItem) {
    if (tItem.isVerticalNarrow) return true;
    const ps = tItem.paragraphs || [];
    if (ps.length >= 3 && (tItem.tightRight - tItem.tightLeft) <= 44) {
      return ps.every(p => p.runs.map(r => r.text).join('').trim().length <= 2);
    }
    return false;
  }

  function stitchFloatingText() {
    const textIndices = [];
    for (let i = 0; i < items.length; i++) {
      if (items[i].kind === 'text' && !isVerticalCharStack(items[i])) {
        items[i]._encShape = enclosingShapeIdx(
          (items[i].tightLeft + items[i].tightRight) / 2,
          (items[i].tightTop + items[i].tightBot) / 2
        );
        items[i]._lastLineW = items[i].tightRight - items[i].tightLeft;
        textIndices.push(i);
      }
    }

    const removed = new Set();

    // Pass 1: Horizontal Inline Stitching (strict transitive X order)
    const sortedH = [...textIndices].sort((ia, ib) => {
      const a = items[ia], b = items[ib];
      return (a.tightLeft - b.tightLeft) || (a.tightTop - b.tightTop);
    });

    for (let p = 0; p < sortedH.length; p++) {
      const ia = sortedH[p];
      if (removed.has(ia)) continue;
      const a = items[ia];
      if (!a.paragraphs || !a.paragraphs.length) continue;

      for (let q = p + 1; q < sortedH.length; q++) {
        const ib = sortedH[q];
        if (removed.has(ib)) continue;
        const b = items[ib];
        if (b.paragraphs.length !== 1) continue;
        if (a._encShape !== b._encShape || a.groupId !== b.groupId) continue;

        const aLastPara = a.paragraphs[a.paragraphs.length - 1];
        const aRuns = aLastPara.runs;
        const bRuns = b.paragraphs[0].runs;
        if (!aRuns.length || !bRuns.length) continue;

        const aLineLeft = a.paragraphs.length === 1 ? a.tightLeft : (a.lastLineLeft ?? a.tightLeft);
        const aLineRight = a.paragraphs.length === 1 ? a.tightRight : (a.lastLineRight ?? a.tightRight);
        const aLineTop = a.paragraphs.length === 1 ? a.tightTop : (a.lastLineTop ?? Math.max(a.tightTop, a.tightBot - a.maxLineH));
        const aLineBot = a.paragraphs.length === 1 ? a.tightBot : (a.lastLineBot ?? a.tightBot);

        // Never stitch light-on-dark badge text (e.g. white text in red pill) with dark-on-light text
        const lumA = hexLuminance(aRuns[aRuns.length - 1].color);
        const lumB = hexLuminance(bRuns[0].color);
        if ((lumA > 0.72 && lumB < 0.55) || (lumB > 0.72 && lumA < 0.55)) continue;

        // Ensure no opaque shape sits between ia and ib in z-order covering their union
        let blockedByZ = false;
        const loIdx = Math.min(ia, ib), hiIdx = Math.max(ia, ib);
        for (let k = loIdx + 1; k < hiIdx; k++) {
          const mid = items[k];
          if ((mid.kind === 'shape' && mid.fillColor) || mid.kind === 'image') {
            const ox1 = Math.max(mid.x, Math.min(aLineLeft, b.tightLeft));
            const oy1 = Math.max(mid.y, Math.min(aLineTop, b.tightTop));
            const ox2 = Math.min(mid.x + mid.w, Math.max(aLineRight, b.tightRight));
            const oy2 = Math.min(mid.y + mid.h, Math.max(aLineBot, b.tightBot));
            if (ox2 > ox1 + 2 && oy2 > oy1 + 2) { blockedByZ = true; break; }
          }
        }
        if (blockedByZ) continue;

        const fsA = aRuns[aRuns.length - 1].fontSizePx || primaryFontSize(a);
        const fsB = primaryFontSize(b);
        const fsMax = Math.max(fsA, fsB);
        const midYa = (aLineTop + aLineBot) / 2;
        const midYb = (b.tightTop + b.tightBot) / 2;
        const botDiff = Math.abs(aLineBot - b.tightBot);
        if (Math.abs(midYa - midYb) > fsMax * 0.42 && botDiff > fsMax * 0.30) continue;

        const gap = b.tightLeft - aLineRight;
        if (Math.abs(fsA - fsB) > 8 && gap > 5) continue;

        const aTxt = aRuns.map(r => r.text).join('').trim();
        const bTxt = fullTextOf(b).trim();
        const isPunct = /^[，。、；：！？）》”】,.!?;:)\]]/.test(bTxt);
        const aEndsOpenPunct = /[（《“【(\[]$/.test(aTxt);
        const lastRa = aRuns[aRuns.length - 1];
        const firstRb = bRuns[0];
        const styleDiffers = lastRa.color !== firstRb.color
          || Boolean(lastRa.bold) !== Boolean(firstRb.bold)
          || Boolean(lastRa.italic) !== Boolean(firstRb.italic)
          || Math.abs((lastRa.fontSizePx || 20) - (firstRb.fontSizePx || 20)) >= 1;

        const maxGap = (isPunct || aEndsOpenPunct)
          ? fsMax * 1.25
          : (styleDiffers ? Math.max(26, fsMax * 1.30) : Math.max(10, fsMax * 0.45));
        if (gap < -10 || gap > maxGap) continue;

        if (hasVerticalDividerBetween(aLineRight, b.tightLeft, Math.min(aLineTop, b.tightTop), Math.max(aLineBot, b.tightBot))) {
          continue;
        }
        const aLineBox = { tightLeft: aLineLeft, tightRight: aLineRight, tightTop: aLineTop, tightBot: aLineBot };
        if (hasRasterObstacleBetween(aLineBox, b, true)) continue;

        if (gap > fsMax * 0.38 && !isPunct && aRuns.length > 0 && !aRuns[aRuns.length - 1].text.endsWith(' ')) {
          const lastChar = aRuns[aRuns.length - 1].text.slice(-1);
          if (!/[，。、；：！？（《“【]/.test(lastChar)) {
            aRuns[aRuns.length - 1].text += ' ';
          }
        }
        aRuns.push(...bRuns);
        a.tightLeft = Math.min(a.tightLeft, b.tightLeft);
        a.tightRight = Math.max(a.tightRight, b.tightRight);
        a.tightTop = Math.min(a.tightTop, b.tightTop);
        a.tightBot = Math.max(a.tightBot, b.tightBot);
        a.lastLineLeft = Math.min(aLineLeft, b.tightLeft);
        a.lastLineRight = Math.max(aLineRight, b.tightRight);
        a.lastLineTop = Math.min(aLineTop, b.tightTop);
        a.lastLineBot = Math.max(aLineBot, b.tightBot);
        a._lastLineW = a.lastLineRight - a.lastLineLeft;
        a.x = Math.min(a.x, b.x);
        a.y = Math.min(a.y, b.y);
        const spanW = a.tightRight - a.tightLeft;
        a.w = Math.min(1920 - a.x, Math.max(a.x + a.w, b.x + b.w) - a.x, Math.max(spanW * 1.07 + 16, (b.x + b.origW) - a.x + 12));
        if (a.w < spanW * 1.05 + 14 && a.isSingleLine) {
          a.w = Math.min(1920 - a.x, spanW * 1.06 + 16);
        }
        a.h = Math.max(a.y + a.h, b.y + b.h) - a.y;
        removed.add(ib);
      }
    }

    // Pass 2: Vertical Flowing Paragraph & List Stitching (strict transitive Y order)
    const remaining = textIndices.filter(i => !removed.has(i));
    remaining.sort((ia, ib) => {
      const a = items[ia], b = items[ib];
      return (a.tightTop - b.tightTop) || (a.tightLeft - b.tightLeft);
    });

    for (let p = 0; p < remaining.length; p++) {
      const iu = remaining[p];
      if (removed.has(iu)) continue;
      const u = items[iu];
      if (u.align === 'center' || u.align === 'right') continue;

      for (let q = p + 1; q < remaining.length; q++) {
        const il = remaining[q];
        if (removed.has(il)) continue;
        const l = items[il];
        if (l.align === 'center' || l.align === 'right') continue;
        if (u._encShape !== l._encShape || u.groupId !== l.groupId) continue;

        const uLastPara = u.paragraphs[u.paragraphs.length - 1];
        const lFirstPara = l.paragraphs[0];
        if (!uLastPara || !uLastPara.runs.length || !lFirstPara || !lFirstPara.runs.length) continue;

        const lumU = hexLuminance(uLastPara.runs[uLastPara.runs.length - 1].color);
        const lumL = hexLuminance(lFirstPara.runs[0].color);
        if ((lumU > 0.72 && lumL < 0.55) || (lumL > 0.72 && lumU < 0.55)) continue;

        const fsU = primaryFontSize(u);
        const fsL = primaryFontSize(l);
        if (Math.abs(fsU - fsL) > 4.2) continue;
        if (fsU >= 32) continue; // Do not vertically merge big hero/page titles with subtitles

        const vGap = l.tightTop - u.tightBot;
        if (vGap < -8 || vGap > Math.max(fsU, fsL) * 1.38) continue;

        const leftDiff = l.tightLeft - u.tightLeft;
        const uTxt = fullTextOf(u).trim();
        const lTxt = fullTextOf(l).trim();
        const uStartsBulletOrLabel = /^[•·▪▸\-]|^[^，。；：]{2,8}[：:]/.test(uTxt);
        const lStartsBulletOrLabel = /^[•·▪▸\-]|^[^，。；：]{2,8}[：:]/.test(lTxt);

        const alignedLeft = Math.abs(leftDiff) <= 10
          || (uStartsBulletOrLabel && leftDiff >= -26 && leftDiff <= 28)
          || (lStartsBulletOrLabel && Math.abs(leftDiff) <= 24);
        if (!alignedLeft) continue;

        // Must share horizontal column overlap
        const overlapX = Math.min(u.tightRight, l.tightRight) - Math.max(u.tightLeft, l.tightLeft);
        if (overlapX < Math.min(u.tightRight - u.tightLeft, l.tightRight - l.tightLeft) * 0.30 && Math.abs(leftDiff) > 10) {
          continue;
        }

        if (hasHorizontalDividerBetween(u.tightBot, l.tightTop, Math.min(u.tightLeft, l.tightLeft), Math.max(u.tightRight, l.tightRight))) {
          continue;
        }
        if (hasRasterObstacleBetween(u, l, false)) continue;

        // Check z-order blocking shape between iu and il
        let blockedByZ = false;
        const loIdx = Math.min(iu, il), hiIdx = Math.max(iu, il);
        for (let k = loIdx + 1; k < hiIdx; k++) {
          const mid = items[k];
          if ((mid.kind === 'shape' && mid.fillColor && mid.w > 16 && mid.h > 12) || mid.kind === 'image') {
            const ox1 = Math.max(mid.x, Math.min(u.tightLeft, l.tightLeft));
            const oy1 = Math.max(mid.y, u.tightTop);
            const ox2 = Math.min(mid.x + mid.w, Math.max(u.tightRight, l.tightRight));
            const oy2 = Math.min(mid.y + mid.h, l.tightBot);
            if (ox2 > ox1 + 2 && oy2 > oy1 + 2) { blockedByZ = true; break; }
          }
        }
        if (blockedByZ) continue;

        const uEndsStop = /[。！？；.!?;]$/.test(uTxt);
        const uAllBold = uLastPara.runs.every(r => r.bold);
        const uEndsBold = Boolean(uLastPara.runs[uLastPara.runs.length - 1].bold);
        const lStartsBold = Boolean(lFirstPara.runs[0].bold);
        const lStartsBoldLead = lStartsBold && !uEndsBold;
        const hasBulletDot = hasRasterBulletBefore(l);
        const isHeadingThenBody = (Math.abs(fsU - fsL) >= 1.5) || (uAllBold && !lStartsBold && uTxt.length <= 22);
        const lSpanW = l.tightRight - l.tightLeft;
        const uPrevLineW = u._lastLineW || (u.tightRight - u.tightLeft);
        const isTightIntraLineGap = vGap <= Math.max(fsU, fsL) * 0.54;
        const isWrappedWidthPlausible = uPrevLineW >= lSpanW - fsU * 1.5 && uPrevLineW >= 200;

        const isSentenceContinuation = !isHeadingThenBody
          && !lStartsBulletOrLabel
          && !lStartsBoldLead
          && !hasBulletDot
          && isTightIntraLineGap
          && isWrappedWidthPlausible
          && !uEndsStop;

        if (isSentenceContinuation) {
          uLastPara.runs.push(...l.paragraphs[0].runs);
          if (l.paragraphs.length > 1) {
            u.paragraphs.push(...l.paragraphs.slice(1));
          }
          if (!uLastPara.lineSpacingPt && vGap > -4) {
            const estLhPx = (l.tightTop - (u.tightBot - u.maxLineH));
            if (estLhPx >= fsU * 1.10 && estLhPx <= fsU * 1.85) {
              uLastPara.lineSpacingPt = estLhPx * 0.5;
            }
          }
        } else {
          uLastPara.paraSpaceAfterPt = Math.max(1.5, Math.max(0, vGap - fsU * 0.18) * 0.5);
          u.paragraphs.push(...l.paragraphs);
        }

        u._lastLineW = l._lastLineW || lSpanW;
        u.lastLineLeft = l.lastLineLeft ?? l.tightLeft;
        u.lastLineRight = l.lastLineRight ?? l.tightRight;
        u.lastLineTop = l.lastLineTop ?? l.tightTop;
        u.lastLineBot = l.lastLineBot ?? l.tightBot;
        u.isSingleLine = false;
        u.valign = 'top';
        u.tightLeft = Math.min(u.tightLeft, l.tightLeft);
        u.tightRight = Math.max(u.tightRight, l.tightRight);
        u.tightTop = Math.min(u.tightTop, l.tightTop);
        u.tightBot = Math.max(u.tightBot, l.tightBot);
        u.x = Math.min(u.x, l.x);
        u.y = Math.min(u.tightTop - 2, u.y, l.y);
        u.w = Math.min(1920 - u.x, (u.tightRight - u.x) + 12);
        u.h = Math.min(1080 - u.y, (u.tightBot - u.y) + 8);
        removed.add(il);
      }
    }

    if (removed.size > 0) {
      const nextItems = [];
      for (let i = 0; i < items.length; i++) {
        if (!removed.has(i)) nextItems.push(items[i]);
      }
      items.length = 0;
      items.push(...nextItems);
    }
  }

  stitchFloatingText();

  // =========================================================================
  // Stage C2: Raster Bullet-Dot Extractor & Canvas Eraser -> Native <a:buChar>
  // =========================================================================
  function extractRasterBullets() {
    if (!enableDebox) return;
    const bgEntry = findActiveBgRaster();
    if (!bgEntry) return;
    const { cw, ch, data, bgItem } = bgEntry;

    function getPxLocal(px, py) {
      const x = Math.max(0, Math.min(cw - 1, Math.round(px)));
      const y = Math.max(0, Math.min(ch - 1, Math.round(py)));
      const off = (y * cw + x) * 4;
      return [data[off], data[off + 1], data[off + 2]];
    }

    // Skip dark photographic slides
    let darkCnt = 0, sampTot = 0;
    for (let sy = 40; sy < ch - 40; sy += 80) {
      for (let sx = 40; sx < cw - 40; sx += 100) {
        const p = getPxLocal(sx, sy);
        if (0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2] < 120) darkCnt++;
        sampTot++;
      }
    }
    if (sampTot > 0 && darkCnt / sampTot > 0.50) return;

    let anyErased = false;
    for (const it of items) {
      if (it.kind !== 'text' || isVerticalCharStack(it)) continue;
      if (!it.paragraphs || !it.paragraphs.length) continue;
      if (it.paragraphs.some(p => p.bullet)) continue;
      if (primaryFontSize(it) >= 23) continue; // Skip hero/page lead subtitles next to vertical accent bars

      const bg = sampleBoxMedianBg(bgEntry, it.tightLeft, it.tightTop, it.tightRight, it.tightBot);
      const foundDots = [];
      let allMatched = true;

      for (const p of it.paragraphs) {
        const aL = (p._anchorLeft ?? it.tightLeft) - bgItem.x;
        const aT = (p._anchorTop ?? it.tightTop) - bgItem.y;
        const aB = (p._anchorBot ?? Math.min(it.tightBot, it.tightTop + 26)) - bgItem.y;
        const sx1 = Math.max(4, Math.round(aL - 24));
        const sx2 = Math.max(sx1, Math.round(aL - 3));
        const sy1 = Math.max(4, Math.round(aT + 1));
        const sy2 = Math.min(ch - 5, Math.round(Math.min(aB, aT + 26)));
        if (sx2 <= sx1 + 2 || sy2 <= sy1 + 2) { allMatched = false; break; }

        let dx1 = Infinity, dy1 = Infinity, dx2 = -Infinity, dy2 = -Infinity;
        const dotColors = [];
        for (let y = sy1; y <= sy2; y++) {
          for (let x = sx1; x <= sx2; x++) {
            const px = getPxLocal(x, y);
            if (distRgb3(px, bg) > 28) {
              if (x < dx1) dx1 = x;
              if (y < dy1) dy1 = y;
              if (x > dx2) dx2 = x;
              if (y > dy2) dy2 = y;
              dotColors.push(px);
            }
          }
        }
        const dw = dx2 - dx1 + 1, dh = dy2 - dy1 + 1;
        if (dotColors.length < 4 || dotColors.length > 130 || dw < 2 || dw > 13 || dh < 2 || dh > 13) {
          allMatched = false;
          break;
        }
        if (dw / dh < 0.48 || dw / dh > 2.1) { allMatched = false; break; }
        if (isCoveredByOpaqueShapeAfter(bgItem.x + (dx1 + dx2) / 2, bgItem.y + (dy1 + dy2) / 2, bgEntry.bgIdx ?? 0)) {
          allMatched = false;
          break;
        }

        // Reject inline mid-row separator dots (e.g. "左列词条 · 右列词条")
        const dotSceneX = bgItem.x + dx1;
        const dotSceneY = bgItem.y + (dy1 + dy2) / 2;
        const hasInlineLeftText = items.some(other =>
          other !== it && other.kind === 'text' &&
          dotSceneY >= other.tightTop - 4 && dotSceneY <= other.tightBot + 4 &&
          other.tightRight >= dotSceneX - 28 && other.tightRight <= bgItem.x + aL + 2
        );
        if (hasInlineLeftText) { allMatched = false; break; }

        // Require all 4 moat sides independently clean so vertical/horizontal accent bars never pass
        const mx1 = Math.max(1, dx1 - 3), mx2 = Math.min(cw - 2, dx2 + 3);
        const my1 = Math.max(1, dy1 - 3), my2 = Math.min(ch - 2, dy2 + 3);
        let topBad = 0, botBad = 0, leftBad = 0, rightBad = 0;
        for (let x = mx1; x <= mx2; x++) {
          if (distRgb3(getPxLocal(x, my1), bg) > 24) topBad++;
          if (distRgb3(getPxLocal(x, my2), bg) > 24) botBad++;
        }
        for (let y = my1; y <= my2; y++) {
          if (distRgb3(getPxLocal(mx1, y), bg) > 24) leftBad++;
          if (distRgb3(getPxLocal(mx2, y), bg) > 24) rightBad++;
        }
        if (topBad > 0 || botBad > 0 || leftBad > 0 || rightBad > 0) { allMatched = false; break; }

        const rs = dotColors.map(c => c[0]).sort((a, b) => a - b);
        const gs = dotColors.map(c => c[1]).sort((a, b) => a - b);
        const bs = dotColors.map(c => c[2]).sort((a, b) => a - b);
        const mid = Math.floor(dotColors.length / 2);
        foundDots.push({
          p,
          aL,
          dx1, dy1, dx2, dy2,
          hex: rgbToHex(rs[mid], gs[mid], bs[mid]),
        });
      }

      if (!allMatched || !foundDots.length) continue;
      const minDx = Math.min(...foundDots.map(d => d.dx1));
      const maxDx = Math.max(...foundDots.map(d => d.dx1));
      if (maxDx - minDx > 5) continue;

      const newSceneLeft = Math.max(0, bgItem.x + minDx - 2);
      // Erase pixel dots on bgEntry and promote to native PowerPoint bullets with exact hanging indent
      for (const fd of foundDots) {
        const ex1 = Math.max(0, fd.dx1 - 2), ex2 = Math.min(cw - 1, fd.dx2 + 2);
        const ey1 = Math.max(0, fd.dy1 - 2), ey2 = Math.min(ch - 1, fd.dy2 + 2);
        for (let y = ey1; y <= ey2; y++) {
          for (let x = ex1; x <= ex2; x++) {
            const off = (y * cw + x) * 4;
            data[off] = bg[0];
            data[off + 1] = bg[1];
            data[off + 2] = bg[2];
            data[off + 3] = 255;
          }
        }
        fd.p.bullet = true;
        fd.p.bulletColor = fd.hex;
        fd.p.bulletIndentPt = Math.max(7, Math.min(18, Math.round(((bgItem.x + fd.aL) - newSceneLeft) * 0.5)));
        anyErased = true;
      }

      const shiftLeft = Math.max(0, it.x - newSceneLeft);
      it.x = newSceneLeft;
      it.w = Math.min(1920 - it.x, it.w + shiftLeft + 6);
      it.tightLeft = Math.min(it.tightLeft, newSceneLeft + 2);
    }

    if (anyErased) {
      bgEntry.ctx.putImageData(bgEntry.imgData, 0, 0);
      bgEntry.mutated = true;
    }
  }

  extractRasterBullets();

  // =========================================================================
  // Stage D: Scheme 1B Auto-Deboxer, Compact-Icon Cropper & Bilinear Inpainter
  // =========================================================================
  async function deboxBackgroundRasters() {
    if (!enableDebox) return;
    for (let bgIdx = 0; bgIdx < items.length; bgIdx++) {
      const bgItem = items[bgIdx];
      if (bgItem.kind !== 'image' || !bgItem.isBgLayer || !bgItem.dataUri) continue;

      const cw = Math.round(bgItem.w);
      const ch = Math.round(bgItem.h);
      if (cw < 800 || ch < 400) continue;

      let canvas, ctx, imgData, data;
      let cached = null;
      for (const entry of bgCanvases.values()) {
        if (entry.bgItem === bgItem) { cached = entry; break; }
      }
      if (cached) {
        ({ canvas, ctx, imgData, data } = cached);
      } else {
        const loadedImg = await new Promise((resolve) => {
          const im = new Image();
          im.onload = () => resolve(im);
          im.onerror = () => resolve(null);
          im.src = bgItem.dataUri;
        });
        if (!loadedImg) continue;
        canvas = document.createElement('canvas');
        canvas.width = cw;
        canvas.height = ch;
        ctx = canvas.getContext('2d', { willReadFrequently: true });
        ctx.drawImage(loadedImg, 0, 0, cw, ch);
        imgData = ctx.getImageData(0, 0, cw, ch);
        data = imgData.data;
      }

      function getPx(px, py) {
        const x = Math.max(0, Math.min(cw - 1, Math.round(px)));
        const y = Math.max(0, Math.min(ch - 1, Math.round(py)));
        const off = (y * cw + x) * 4;
        return [data[off], data[off + 1], data[off + 2], data[off + 3]];
      }

      function dist3(a, b) {
        return Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
      }

      // Guard 1: Skip deboxing on dark/photographic full-bleed cover/closing art, but compress opaque PNG/WebP to JPEG
      let darkCount = 0, sampleTotal = 0, minAlphaSample = 255;
      for (let sy = 20; sy < ch - 20; sy += 50) {
        for (let sx = 20; sx < cw - 20; sx += 60) {
          const p = getPx(sx, sy);
          if (p[3] < minAlphaSample) minAlphaSample = p[3];
          if (sy >= 40 && sy < ch - 40 && sx >= 40 && sx < cw - 40) {
            const lum = 0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2];
            if (lum < 120) darkCount++;
            sampleTotal++;
          }
        }
      }
      if (sampleTotal > 0 && darkCount / sampleTotal > 0.50) {
        if (minAlphaSample >= 252 && !bgItem.dataUri.startsWith('data:image/jpeg')) {
          bgItem.dataUri = canvas.toDataURL('image/jpeg', 0.90);
        }
        continue;
      }

      // Candidate floating text seeds rendered above bgItem and not already inside a DOM shape
      const candidateSeeds = [];
      for (let i = bgIdx + 1; i < items.length; i++) {
        const it = items[i];
        if (it.kind !== 'text' || isVerticalCharStack(it)) continue;
        const cx = (it.tightLeft + it.tightRight) / 2;
        const cy = (it.tightTop + it.tightBot) / 2;
        let inDomShape = false;
        for (let j = 0; j < items.length; j++) {
          const sh = items[j];
          if ((sh.kind === 'shape' || sh.kind === 'card_text') && sh.w >= 20 && sh.h >= 16) {
            if (cx >= sh.x && cx <= sh.x + sh.w && cy >= sh.y && cy <= sh.y + sh.h) {
              inDomShape = true;
              break;
            }
          }
        }
        if (inDomShape) continue;
        if (cy < 95 || cy > 1030) continue;
        candidateSeeds.push({ itemIdx: i, item: it });
      }

      function inpaintApprovedBox(ab) {
        const { ex1, ey1, ex2, ey2, inpaintHoriz } = ab;
        if (inpaintHoriz) {
          const span = Math.max(1, ex2 - ex1 + 1);
          for (let y = ey1; y <= ey2; y++) {
            const pL = getPx(Math.max(0, ex1 - 2), y);
            const pR = getPx(Math.min(cw - 1, ex2 + 2), y);
            for (let x = ex1; x <= ex2; x++) {
              const t = (x - ex1) / span;
              const off = (y * cw + x) * 4;
              data[off] = Math.round(pL[0] + (pR[0] - pL[0]) * t);
              data[off + 1] = Math.round(pL[1] + (pR[1] - pL[1]) * t);
              data[off + 2] = Math.round(pL[2] + (pR[2] - pL[2]) * t);
              data[off + 3] = 255;
            }
          }
        } else {
          const span = Math.max(1, ey2 - ey1 + 1);
          for (let x = ex1; x <= ex2; x++) {
            const pT = getPx(x, Math.max(0, ey1 - 2));
            const pB = getPx(x, Math.min(ch - 1, ey2 + 2));
            for (let y = ey1; y <= ey2; y++) {
              const t = (y - ey1) / span;
              const off = (y * cw + x) * 4;
              data[off] = Math.round(pT[0] + (pB[0] - pT[0]) * t);
              data[off + 1] = Math.round(pT[1] + (pB[1] - pT[1]) * t);
              data[off + 2] = Math.round(pT[2] + (pB[2] - pT[2]) * t);
              data[off + 3] = 255;
            }
          }
        }
      }

      const rawBoxes = [];
      for (const { itemIdx, item } of candidateSeeds) {
        const tx1 = Math.max(4, Math.round(item.tightLeft - bgItem.x));
        const ty1 = Math.max(4, Math.round(item.tightTop - bgItem.y));
        const tx2 = Math.min(cw - 5, Math.round(item.tightRight - bgItem.x));
        const ty2 = Math.min(ch - 5, Math.round(item.tightBot - bgItem.y));
        const tw = tx2 - tx1, th = ty2 - ty1;
        if (tw < 8 || th < 8) continue;

        // Sample 7x5 interior grid; verify local smoothness (supports both solid and linear gradient fills)
        const grid = [];
        for (let gy = 0; gy < 5; gy++) {
          const row = [];
          for (let gx = 0; gx < 7; gx++) {
            const sx = tx1 + (tw * (gx + 0.5)) / 7;
            const sy = ty1 + (th * (gy + 0.5)) / 5;
            row.push(getPx(sx, sy));
          }
          grid.push(row);
        }
        const flat = grid.flat();
        const rs = flat.map(s => s[0]).sort((a, b) => a - b);
        const gs = flat.map(s => s[1]).sort((a, b) => a - b);
        const bs = flat.map(s => s[2]).sort((a, b) => a - b);
        const med = [rs[17], gs[17], bs[17]];
        let smoothPairs = 0, pairTot = 0;
        for (let gy = 0; gy < 5; gy++) {
          for (let gx = 0; gx < 6; gx++) {
            if (dist3(grid[gy][gx], grid[gy][gx + 1]) <= 18) smoothPairs++;
            pairTot++;
          }
        }
        if (pairTot > 0 && smoothPairs / pairTot < 0.75) continue;

        const fracs = [0.22, 0.36, 0.50, 0.64, 0.78];
        const leftHits = [], rightHits = [], upHits = [], downHits = [];
        const stepThr = 14;

        // Adaptive sliding-reference raycast: glides across smooth linear gradients, stops at crisp borders, tunnels compact icons
        function castRay1D(startCoord, stepDir, maxSteps, getPixelAt, refStart) {
          let d = 0;
          let curRef = [refStart[0], refStart[1], refStart[2]];
          while (d <= maxSteps) {
            const c = startCoord + d * stepDir;
            const p = getPixelAt(c);
            if (!p) break;
            if (dist3(p, curRef) > stepThr) {
              let resumedAt = -1;
              let postRef = null;
              for (let skip = 6; skip <= 72 && (d + skip + 5) <= maxSteps; skip++) {
                let matchCount = 0;
                for (let k = 0; k < 5; k++) {
                  const pAfter = getPixelAt(startCoord + (d + skip + k) * stepDir);
                  if (pAfter && dist3(pAfter, curRef) <= stepThr + 6) {
                    matchCount++;
                    if (!postRef) postRef = pAfter;
                  }
                }
                if (matchCount >= 4) {
                  let strongObs = 0;
                  for (let s = 0; s < skip; s++) {
                    const pObs = getPixelAt(startCoord + (d + s) * stepDir);
                    if (pObs && dist3(pObs, curRef) > 26) strongObs++;
                  }
                  if (strongObs / skip >= 0.60) {
                    resumedAt = d + skip;
                  }
                  break;
                }
              }
              if (resumedAt > 0 && postRef) {
                curRef = [postRef[0], postRef[1], postRef[2]];
                d = resumedAt + 4;
                continue;
              }
              return c - stepDir;
            }
            curRef = [
              curRef[0] * 0.72 + p[0] * 0.28,
              curRef[1] * 0.72 + p[1] * 0.28,
              curRef[2] * 0.72 + p[2] * 0.28,
            ];
            d++;
          }
          return null;
        }

        for (const f of fracs) {
          const ry = Math.round(ty1 + th * f);
          const hitL = castRay1D(tx1, -1, 420, (x) => (x > 2 ? getPx(x, ry) : null), getPx(tx1 + 2, ry));
          if (hitL !== null) leftHits.push(hitL);
          const hitR = castRay1D(tx2, 1, 680, (x) => (x < cw - 3 ? getPx(x, ry) : null), getPx(tx2 - 2, ry));
          if (hitR !== null) rightHits.push(hitR);
        }

        for (const f of fracs) {
          const rx = Math.round(tx1 + tw * f);
          const hitU = castRay1D(ty1, -1, 260, (y) => (y > 2 ? getPx(rx, y) : null), getPx(rx, ty1 + 2));
          if (hitU !== null) upHits.push(hitU);
          const hitD = castRay1D(ty2, 1, 340, (y) => (y < ch - 3 ? getPx(rx, y) : null), getPx(rx, ty2 - 2));
          if (hitD !== null) downHits.push(hitD);
        }

        function checkWall(hits) {
          if (hits.length < 4) return null;
          const sorted = [...hits].sort((a, b) => a - b);
          for (let s = 0; s + 3 < sorted.length; s++) {
            if (sorted[s + 3] - sorted[s] <= 3) {
              return Math.round((sorted[s + 1] + sorted[s + 2]) / 2);
            }
          }
          return null;
        }

        const bx1 = checkWall(leftHits);
        const bx2 = checkWall(rightHits);
        const by1 = checkWall(upHits);
        const by2 = checkWall(downHits);
        if (bx1 === null || bx2 === null || by1 === null || by2 === null) continue;

        const bw = bx2 - bx1 + 1;
        const bh = by2 - by1 + 1;
        if (bw < tw * 0.85 || bh < th * 0.80 || bw > 1780 || bh > 680) continue;
        if (bw > 1500 && bh > 320) continue;

        const midX = Math.round((bx1 + bx2) / 2);
        const topInSample = getPx(midX, Math.min(ch - 1, by1 + 5));
        const extSample = getPx(midX, Math.max(2, by1 - 10));
        let borderHex = null, borderWidthPx = 0;
        for (let bStep = 1; bStep <= 3; bStep++) {
          const bp = getPx(midX, Math.max(0, by1 - bStep));
          if (dist3(bp, topInSample) > 14 && dist3(bp, extSample) > 14) {
            borderHex = rgbToHex(bp[0], bp[1], bp[2]);
            borderWidthPx = Math.max(borderWidthPx, bStep);
          }
        }

        const tlInRef = getPx(Math.min(cw - 1, bx1 + Math.min(20, Math.floor(bw / 3))), Math.min(ch - 1, by1 + Math.min(20, Math.floor(bh / 3))));
        let diagSteps = 0;
        const maxDiag = Math.min(32, Math.floor(Math.min(bw, bh) / 2));
        for (let k = 0; k < maxDiag; k++) {
          const cp = getPx(bx1 + k, by1 + k);
          if (dist3(cp, tlInRef) <= 24) break;
          diagSteps++;
        }
        const radiusPx = diagSteps <= 1 ? 0 : Math.min(Math.min(bw, bh) / 2, Math.round(diagSteps / 0.30));

        rawBoxes.push({
          bx1, by1, bx2, by2, bw, bh,
          fillRgb: med,
          fillHex: rgbToHex(med[0], med[1], med[2]),
          borderHex,
          borderWidthPx: borderHex ? Math.max(1, borderWidthPx) : 0,
          radiusPx,
          seedIdx: itemIdx,
        });
      }

      const uniqueBoxes = [];
      for (const rb of rawBoxes) {
        const existing = uniqueBoxes.find(u =>
          Math.abs(u.bx1 - rb.bx1) <= 6 &&
          Math.abs(u.by1 - rb.by1) <= 6 &&
          Math.abs(u.bx2 - rb.bx2) <= 6 &&
          Math.abs(u.by2 - rb.by2) <= 6
        );
        if (!existing) uniqueBoxes.push(rb);
      }

      uniqueBoxes.sort((a, b) => (a.bw * a.bh) - (b.bw * b.bh));

      function evaluateCandidateBox(b, allowEmptySeedsForOuterFrame) {
        const enclosedSeeds = [];
        if (!allowEmptySeedsForOuterFrame) {
          for (const s of candidateSeeds) {
            if (claimedTextIndices.has(s.itemIdx)) continue;
            const cx = (s.item.tightLeft + s.item.tightRight) / 2 - bgItem.x;
            const cy = (s.item.tightTop + s.item.tightBot) / 2 - bgItem.y;
            if (cx >= b.bx1 - 4 && cx <= b.bx2 + 4 && cy >= b.by1 - 4 && cy <= b.by2 + 4) {
              enclosedSeeds.push(s);
            }
          }
          if (!enclosedSeeds.length) return null;
        }

        const inset = Math.max(4, Math.min(14, Math.round(b.radiusPx * 0.65) + 3));
        if (b.bw <= 2 * inset + 2 || b.bh <= 2 * inset + 2) return null;

        const midY = Math.round((b.by1 + b.by2) / 2);
        const midX = Math.round((b.bx1 + b.bx2) / 2);
        const cTL = getPx(b.bx1 + inset, b.by1 + inset);
        const cTR = getPx(b.bx2 - inset, b.by1 + inset);
        const cBL = getPx(b.bx1 + inset, b.by2 - inset);
        const cBR = getPx(b.bx2 - inset, b.by2 - inset);
        const fillLeft = getPx(b.bx1 + inset, midY);
        const fillRight = getPx(b.bx2 - inset, midY);
        const fillTop = getPx(midX, b.by1 + inset);
        const fillBot = getPx(midX, b.by2 - inset);
        const fillCenter = getPx(midX, midY);

        let totalPts = 0, outlierPts = 0;
        let ox1 = Infinity, oy1 = Infinity, ox2 = -Infinity, oy2 = -Infinity;
        const spanX = Math.max(1, b.bw - 2 * inset);
        const spanY = Math.max(1, b.bh - 2 * inset);

        for (let py = b.by1 + inset; py <= b.by2 - inset; py += 2) {
          const ty = (py - (b.by1 + inset)) / spanY;
          for (let px = b.bx1 + inset; px <= b.bx2 - inset; px += 2) {
            totalPts++;
            const tx = (px - (b.bx1 + inset)) / spanX;
            const p = getPx(px, py);
            const bilin = [
              (1 - tx) * (1 - ty) * cTL[0] + tx * (1 - ty) * cTR[0] + (1 - tx) * ty * cBL[0] + tx * ty * cBR[0],
              (1 - tx) * (1 - ty) * cTL[1] + tx * (1 - ty) * cTR[1] + (1 - tx) * ty * cBL[1] + tx * ty * cBR[1],
              (1 - tx) * (1 - ty) * cTL[2] + tx * (1 - ty) * cTR[2] + (1 - tx) * ty * cBL[2] + tx * ty * cBR[2],
            ];
            if (Math.min(dist3(p, bilin), dist3(p, fillCenter)) > 25) {
              outlierPts++;
              if (px < ox1) ox1 = px;
              if (py < oy1) oy1 = py;
              if (px > ox2) ox2 = px;
              if (py > oy2) oy2 = py;
            }
          }
        }
        if (totalPts < 12) return null;
        const outlierRatio = outlierPts / totalPts;

        let croppedIcon = null;
        const maxPureRatio = allowEmptySeedsForOuterFrame ? 0.018 : 0.024;
        if (outlierRatio > maxPureRatio) {
          if (allowEmptySeedsForOuterFrame) return null;
          const ow = ox2 - ox1 + 2;
          const oh = oy2 - oy1 + 2;
          const compactIcon = outlierRatio <= 0.18 && ow >= 14 && ow <= 96 && oh >= 14 && oh <= 96;
          if (!compactIcon) return null;
          const overlapsText = enclosedSeeds.some(s => {
            const tl = s.item.tightLeft - bgItem.x, tr = s.item.tightRight - bgItem.x;
            const tt = s.item.tightTop - bgItem.y, tb = s.item.tightBot - bgItem.y;
            return Math.min(ox2 + 2, tr) > Math.max(ox1 - 2, tl) && Math.min(oy2 + 2, tb) > Math.max(oy1 - 2, tt);
          });
          if (overlapsText) return null;

          const icx = Math.max(0, ox1 - 3);
          const icy = Math.max(0, oy1 - 3);
          const icw = Math.min(cw - icx, ow + 6);
          const ich = Math.min(ch - icy, oh + 6);
          const icCanvas = document.createElement('canvas');
          icCanvas.width = icw;
          icCanvas.height = ich;
          icCanvas.getContext('2d').drawImage(canvas, icx, icy, icw, ich, 0, 0, icw, ich);
          croppedIcon = {
            kind: 'image',
            x: bgItem.x + icx,
            y: bgItem.y + icy,
            w: icw,
            h: ich,
            dataUri: icCanvas.toDataURL('image/png'),
          };
        }

        let gradSpec = null;
        const horizDelta = dist3(fillLeft, fillRight);
        const vertDelta = dist3(fillTop, fillBot);
        if (Math.max(horizDelta, vertDelta) >= 15 && !croppedIcon) {
          if (horizDelta >= vertDelta) {
            gradSpec = `${rgbToHex(fillLeft[0], fillLeft[1], fillLeft[2])}-${rgbToHex(fillRight[0], fillRight[1], fillRight[2])}-0`;
          } else {
            gradSpec = `${rgbToHex(fillTop[0], fillTop[1], fillTop[2])}-${rgbToHex(fillBot[0], fillBot[1], fillBot[2])}-90`;
          }
        }
        const effectiveFillRgb = fillCenter;
        const effectiveFillHex = rgbToHex(fillCenter[0], fillCenter[1], fillCenter[2]);

        const padOut = b.borderWidthPx + 6;
        const ex1 = Math.max(1, b.bx1 - padOut);
        const ey1 = Math.max(1, b.by1 - padOut);
        const ex2 = Math.min(cw - 2, b.bx2 + padOut);
        const ey2 = Math.min(ch - 2, b.by2 + padOut);

        let hGood = 0, hTot = 0, hSumDiff = 0;
        for (let y = ey1; y <= ey2; y += 2) {
          const pL = getPx(Math.max(0, ex1 - 2), y);
          const pR = getPx(Math.min(cw - 1, ex2 + 2), y);
          const d = dist3(pL, pR);
          hSumDiff += d;
          if (d <= 38) hGood++;
          hTot++;
        }
        let vGood = 0, vTot = 0, vSumDiff = 0;
        for (let x = ex1; x <= ex2; x += 2) {
          const pT = getPx(x, Math.max(0, ey1 - 2));
          const pB = getPx(x, Math.min(ch - 1, ey2 + 2));
          const d = dist3(pT, pB);
          vSumDiff += d;
          if (d <= 38) vGood++;
          vTot++;
        }
        const hRatio = hTot > 0 ? hGood / hTot : 0;
        const vRatio = vTot > 0 ? vGood / vTot : 0;
        if (allowEmptySeedsForOuterFrame ? Math.min(hRatio, vRatio) < 0.85 : Math.max(hRatio, vRatio) < 0.78) return null;

        const avgExt = getPx(Math.max(0, ex1 - 3), Math.round((ey1 + ey2) / 2));
        if (dist3(effectiveFillRgb, avgExt) < 9 && !b.borderHex && !gradSpec) return null;

        // 4-Wall Completeness Guard: reject leaked rays where any side lacks a continuous edge/border step
        const wSpanPad = Math.max(3, Math.round(b.bw * 0.17));
        const hSpanPad = Math.max(3, Math.round(b.bh * 0.17));
        const dIn = Math.max(3, b.borderWidthPx + 3);
        const dOut = Math.max(4, b.borderWidthPx + 4);
        let covT = 0, covB = 0, totTB = 0;
        for (let x = b.bx1 + wSpanPad; x <= b.bx2 - wSpanPad; x += 2) {
          const tIn = getPx(x, Math.min(ch - 1, b.by1 + dIn));
          const tOn = getPx(x, b.by1);
          const tOut = getPx(x, Math.max(0, b.by1 - dOut));
          if (Math.max(dist3(tIn, tOut), dist3(tOn, tIn), dist3(tOn, tOut)) >= 8) covT++;
          const bIn = getPx(x, Math.max(0, b.by2 - dIn));
          const bOn = getPx(x, b.by2);
          const bOut = getPx(x, Math.min(ch - 1, b.by2 + dOut));
          if (Math.max(dist3(bIn, bOut), dist3(bOn, bIn), dist3(bOn, bOut)) >= 8) covB++;
          totTB++;
        }
        let covL = 0, covR = 0, totLR = 0;
        for (let y = b.by1 + hSpanPad; y <= b.by2 - hSpanPad; y += 2) {
          const lIn = getPx(Math.min(cw - 1, b.bx1 + dIn), y);
          const lOn = getPx(b.bx1, y);
          const lOut = getPx(Math.max(0, b.bx1 - dOut), y);
          if (Math.max(dist3(lIn, lOut), dist3(lOn, lIn), dist3(lOn, lOut)) >= 8) covL++;
          const rIn = getPx(Math.max(0, b.bx2 - dIn), y);
          const rOn = getPx(b.bx2, y);
          const rOut = getPx(Math.min(cw - 1, b.bx2 + dOut), y);
          if (Math.max(dist3(rIn, rOut), dist3(rOn, rIn), dist3(rOn, rOut)) >= 8) covR++;
          totLR++;
        }
        if (totTB >= 3 && (covT / totTB < 0.62 || covB / totTB < 0.62)) return null;
        if (totLR >= 3 && (covL / totLR < 0.62 || covR / totLR < 0.62)) return null;

        // Guard against straddling perimeter badges/icons (e.g. circular chevron sitting across a divider wall)
        const extTop = getPx(midX, Math.max(0, b.by1 - 6));
        const extBot = getPx(midX, Math.min(ch - 1, b.by2 + 6));
        const wallTopRef = getPx(Math.min(b.bx2 - 6, b.bx1 + 16), b.by1);
        const wallBotRef = getPx(Math.min(b.bx2 - 6, b.bx1 + 16), b.by2);
        let topRun = 0, botRun = 0, topAccent = 0, botAccent = 0;
        for (let x = b.bx1 + 8; x <= b.bx2 - 8; x++) {
          const inT = getPx(x, Math.min(ch - 1, b.by1 + 4));
          const outT = getPx(x, Math.max(0, b.by1 - 5));
          const onT = getPx(x, b.by1);
          const refInT = gradSpec && horizDelta >= vertDelta
            ? [
                fillLeft[0] + (fillRight[0] - fillLeft[0]) * ((x - b.bx1) / Math.max(1, b.bw)),
                fillLeft[1] + (fillRight[1] - fillLeft[1]) * ((x - b.bx1) / Math.max(1, b.bw)),
                fillLeft[2] + (fillRight[2] - fillLeft[2]) * ((x - b.bx1) / Math.max(1, b.bw)),
              ]
            : effectiveFillRgb;
          if (dist3(inT, refInT) > 24 && dist3(outT, extTop) > 24) {
            topRun++;
            if (topRun >= 6) return null;
          } else {
            topRun = 0;
          }
          if (!gradSpec && dist3(onT, wallTopRef) > 32 && dist3(onT, refInT) > 32 && dist3(onT, extTop) > 32) {
            topAccent++;
          }
          const inB = getPx(x, Math.max(0, b.by2 - 4));
          const outB = getPx(x, Math.min(ch - 1, b.by2 + 5));
          const onB = getPx(x, b.by2);
          if (dist3(inB, refInT) > 24 && dist3(outB, extBot) > 24) {
            botRun++;
            if (botRun >= 6) return null;
          } else {
            botRun = 0;
          }
          if (!gradSpec && dist3(onB, wallBotRef) > 32 && dist3(onB, refInT) > 32 && dist3(onB, extBot) > 32) {
            botAccent++;
          }
        }
        if (topAccent >= 3 || botAccent >= 3) return null;

        return {
          ...b,
          fillRgb: effectiveFillRgb,
          fillHex: effectiveFillHex,
          gradSpec,
          ex1, ey1, ex2, ey2,
          inpaintHoriz: (hSumDiff / Math.max(1, hTot)) <= (vSumDiff / Math.max(1, vTot)),
          enclosedSeeds,
          croppedIcon,
          isOuterContainerPass: Boolean(allowEmptySeedsForOuterFrame),
        };
      }

      const approvedBoxes = [];
      const outerDeferredBoxes = [];
      const claimedTextIndices = new Set();

      // Pass 1 (Inner Leaf Cards & Gradient Banners): evaluate smallest-first, inpaint immediately as each passes
      for (const b of uniqueBoxes) {
        const hasApprovedChild = approvedBoxes.some(ab => {
          const ix = Math.max(0, Math.min(b.bx2, ab.bx2) - Math.max(b.bx1, ab.bx1));
          const iy = Math.max(0, Math.min(b.by2, ab.by2) - Math.max(b.by1, ab.by1));
          return ix > 6 && iy > 6 && (ix * iy) >= Math.min(ab.bw * ab.bh, b.bw * b.bh) * 0.30;
        });
        if (hasApprovedChild) {
          outerDeferredBoxes.push(b);
          continue;
        }
        const res = evaluateCandidateBox(b, false);
        if (res) {
          inpaintApprovedBox(res);
          approvedBoxes.push(res);
          for (const s of res.enclosedSeeds) claimedTextIndices.add(s.itemIdx);
        }
      }

      // Pass 2 (Inside-Out Outer Container Frames): now that inner cards are erased to outer fill, debox clean outer containers
      const outerApproved = [];
      for (const ob of outerDeferredBoxes) {
        const res = evaluateCandidateBox(ob, true);
        if (res) {
          inpaintApprovedBox(res);
          outerApproved.push(res);
          for (const s of res.enclosedSeeds) claimedTextIndices.add(s.itemIdx);
        }
      }

      const allApproved = [...outerApproved, ...approvedBoxes];

      // Active Non-Background ROI Sub-Cropping & Smart JPEG/PNG Compression on bgItem
      const origBgX = bgItem.x;
      const origBgY = bgItem.y;
      const parseChan = (s) => { const v = parseInt(s, 16); return Number.isNaN(v) ? 255 : v; };
      const slideBgR = parseChan(slideBgHex.slice(0, 2));
      const slideBgG = parseChan(slideBgHex.slice(2, 4));
      const slideBgB = parseChan(slideBgHex.slice(4, 6));
      const slideBgVec = [slideBgR, slideBgG, slideBgB];

      let rx1 = cw, ry1 = ch, rx2 = -1, ry2 = -1, minA = 255;
      for (let y = 0; y < ch; y += 2) {
        for (let x = 0; x < cw; x += 2) {
          const p = getPx(x, y);
          if (p[3] < minA) minA = p[3];
          if (p[3] > 8 && dist3(p, slideBgVec) > 5) {
            if (x < rx1) rx1 = x;
            if (y < ry1) ry1 = y;
            if (x > rx2) rx2 = x;
            if (y > ry2) ry2 = y;
          }
        }
      }

      let dropBgItem = false;
      if (rx2 < rx1 || ry2 < ry1) {
        dropBgItem = true;
      } else {
        ctx.putImageData(imgData, 0, 0);
        const cx1 = Math.max(0, rx1 - 4);
        const cy1 = Math.max(0, ry1 - 4);
        const cx2 = Math.min(cw - 1, rx2 + 4);
        const cy2 = Math.min(ch - 1, ry2 + 4);
        const rw = cx2 - cx1 + 1;
        const rh = cy2 - cy1 + 1;

        function pickCompactDataUri(c, alphaMin) {
          const pngUri = c.toDataURL('image/png');
          if (alphaMin < 252 || pngUri.length <= 160000) return pngUri;
          const jpgUri = c.toDataURL('image/jpeg', 0.90);
          return jpgUri.length < pngUri.length * 0.78 ? jpgUri : pngUri;
        }

        if (rw * rh < cw * ch * 0.78 && rw >= 12 && rh >= 12) {
          const roiCanvas = document.createElement('canvas');
          roiCanvas.width = rw;
          roiCanvas.height = rh;
          roiCanvas.getContext('2d').drawImage(canvas, cx1, cy1, rw, rh, 0, 0, rw, rh);
          bgItem.x += cx1;
          bgItem.y += cy1;
          bgItem.w = rw;
          bgItem.h = rh;
          bgItem.dataUri = pickCompactDataUri(roiCanvas, minA);
        } else {
          bgItem.dataUri = pickCompactDataUri(canvas, minA);
        }
      }

      if (!allApproved.length && !dropBgItem) continue;

      // Rebuild native editable shapes / card_text / grouped icon+card items
      const consumedItemSet = new Set();
      if (dropBgItem) consumedItemSet.add(bgIdx);
      const rebuiltInsertions = [];

      for (const ab of allApproved) {
        const sx = (cached ? (cached.origX ?? origBgX) : origBgX) + ab.bx1;
        const sy = (cached ? (cached.origY ?? origBgY) : origBgY) + ab.by1;
        const sw = ab.bw;
        const sh = ab.bh;
        const seeds = [...ab.enclosedSeeds].sort((a, b) => a.item.tightTop - b.item.tightTop);

        if (ab.isOuterContainerPass && seeds.length === 0) {
          rebuiltInsertions.push({
            kind: 'shape',
            shape: 'rect',
            x: sx, y: sy, w: sw, h: sh,
            radiusPx: ab.radiusPx,
            fillColor: ab.fillHex,
            fillAlpha: 1,
            gradSpec: ab.gradSpec || null,
            borderColor: ab.borderHex,
            borderAlpha: ab.borderHex ? 1 : 0,
            borderWidthPx: ab.borderWidthPx,
            borderStyle: 'solid',
            groupId: null,
            isOuterContainer: true,
          });
          continue;
        }

        let isVerticalStack = !ab.croppedIcon && !ab.isOuterContainerPass;
        for (let k = 0; k + 1 < seeds.length; k++) {
          if (seeds[k + 1].item.tightTop < seeds[k].item.tightBot - 6) {
            isVerticalStack = false;
            break;
          }
        }

        if (isVerticalStack && seeds.length >= 1 && seeds.length <= 4) {
          const mergedParas = [];
          for (let k = 0; k < seeds.length; k++) {
            const curIt = seeds[k].item;
            for (const p of curIt.paragraphs) mergedParas.push(p);
            if (k + 1 < seeds.length && mergedParas.length > 0) {
              const gap = Math.max(0, seeds[k + 1].item.tightTop - curIt.tightBot);
              mergedParas[mergedParas.length - 1].paraSpaceAfterPt = Math.max(2, gap * 0.5);
            }
            consumedItemSet.add(seeds[k].itemIdx);
          }
          const minL = Math.min(...seeds.map(s => s.item.tightLeft));
          const maxR = Math.max(...seeds.map(s => s.item.tightRight));
          const minT = Math.min(...seeds.map(s => s.item.tightTop));
          const maxB = Math.max(...seeds.map(s => s.item.tightBot));
          const isPill = seeds.length === 1 && seeds[0].item.isSingleLine && sh <= 68;
          const leftMargin = minL - sx;
          const rightMargin = (sx + sw) - maxR;
          const visuallyCenteredPill = isPill && Math.abs(leftMargin - rightMargin) <= Math.max(10, sw * 0.14);
          let pillAlign = visuallyCenteredPill ? 'center' : (seeds[0].item.align || 'left');
          if (visuallyCenteredPill && mergedParas.length === 1) {
            mergedParas[0].align = 'center';
          }
          const padTop = isPill ? (sh <= 36 ? 0 : 1) : Math.max(2, minT - sy - 1);
          const padBot = isPill ? (sh <= 36 ? 0 : 1) : Math.max(2, (sy + sh) - maxB - 1);
          const padLeft = isPill
            ? (pillAlign === 'center' ? (sw <= 56 ? 1 : 2) : Math.max(2, leftMargin - 2))
            : (pillAlign === 'center' ? 4 : Math.max(4, leftMargin - 1));
          const padRight = isPill
            ? (sw <= 56 ? 1 : 2)
            : (pillAlign === 'center' ? 4 : Math.max(3, Math.min(12, rightMargin - 2)));

          rebuiltInsertions.push({
            kind: 'card_text',
            shape: 'rect',
            x: sx, y: sy, w: sw, h: sh,
            radiusPx: ab.radiusPx,
            fillColor: ab.fillHex,
            fillAlpha: 1,
            gradSpec: ab.gradSpec || null,
            borderColor: ab.borderHex,
            borderAlpha: ab.borderHex ? 1 : 0,
            borderWidthPx: ab.borderWidthPx,
            borderStyle: 'solid',
            align: pillAlign,
            valign: isPill ? 'middle' : (seeds.length === 1 ? seeds[0].item.valign : 'top'),
            fit: 'shrink',
            paddingPx: [padTop, padRight, padBot, padLeft],
            paragraphs: mergedParas,
            groupId: null,
          });
        } else {
          const gid = ab.isOuterContainerPass ? null : `dbx_${++grpSeq}`;
          rebuiltInsertions.push({
            kind: 'shape',
            shape: 'rect',
            x: sx, y: sy, w: sw, h: sh,
            radiusPx: ab.radiusPx,
            fillColor: ab.fillHex,
            fillAlpha: 1,
            gradSpec: ab.gradSpec || null,
            borderColor: ab.borderHex,
            borderAlpha: ab.borderHex ? 1 : 0,
            borderWidthPx: ab.borderWidthPx,
            borderStyle: 'solid',
            groupId: gid,
          });
          if (ab.croppedIcon) {
            ab.croppedIcon.groupId = gid;
            rebuiltInsertions.push(ab.croppedIcon);
          }
          for (const s of seeds) {
            const cloned = { ...s.item, groupId: gid };
            rebuiltInsertions.push(cloned);
            consumedItemSet.add(s.itemIdx);
          }
        }
      }

      if (rebuiltInsertions.length > 0 || dropBgItem) {
        const nextItems = [];
        for (let i = 0; i < items.length; i++) {
          if (i === bgIdx) {
            if (!dropBgItem) nextItems.push(items[i]);
            nextItems.push(...rebuiltInsertions);
            continue;
          }
          if (consumedItemSet.has(i)) continue;
          nextItems.push(items[i]);
        }
        items.length = 0;
        items.push(...nextItems);
        if (dropBgItem && rebuiltInsertions.length === 0) {
          bgIdx--;
        }
      }
    }
  }

  // Record original bgItem x/y in bgCanvases before ROI cropping shifts bgItem.x/y
  for (const entry of bgCanvases.values()) {
    entry.origX = entry.bgItem.x;
    entry.origY = entry.bgItem.y;
  }

  await deboxBackgroundRasters();

  // =========================================================================
  // Stage D2: Spatial Micro-Shape Clustering -> Native <p:grpSp> Icon Groups
  // =========================================================================
  function clusterMicroShapes() {
    const microIndices = [];
    for (let i = 0; i < items.length; i++) {
      const it = items[i];
      if (it.groupId) continue;
      if (it.kind === 'shape' && it.w <= 54 && it.h <= 54 && !(it.w <= 8 && it.h >= 28) && !(it.h <= 8 && it.w >= 28)) {
        microIndices.push(i);
      } else if (it.kind === 'line') {
        const lw = Math.abs(it.x2 - it.x1), lh = Math.abs(it.y2 - it.y1);
        if (lw <= 54 && lh <= 54 && !(lw === 0 && lh >= 28) && !(lh === 0 && lw >= 28)) {
          microIndices.push(i);
        }
      }
    }
    if (microIndices.length < 2) return;

    const n = microIndices.length;
    const parent = Array.from({ length: n }, (_, i) => i);
    const bounds = microIndices.map(idx => {
      const it = items[idx];
      if (it.kind === 'line') {
        return {
          x1: Math.min(it.x1, it.x2),
          y1: Math.min(it.y1, it.y2),
          x2: Math.max(it.x1, it.x2),
          y2: Math.max(it.y1, it.y2),
        };
      }
      return { x1: it.x, y1: it.y, x2: it.x + it.w, y2: it.y + it.h };
    });

    function find(a) {
      while (parent[a] !== a) {
        parent[a] = parent[parent[a]];
        a = parent[a];
      }
      return a;
    }

    for (let a = 0; a < n; a++) {
      for (let b = a + 1; b < n; b++) {
        const ra = find(a), rb = find(b);
        if (ra === rb) continue;
        const ba = bounds[a], bb = bounds[b];
        const gapX = Math.max(0, Math.max(ba.x1, bb.x1) - Math.min(ba.x2, bb.x2));
        const gapY = Math.max(0, Math.max(ba.y1, bb.y1) - Math.min(ba.y2, bb.y2));
        if (gapX <= 8 && gapY <= 8) {
          const ux1 = Math.min(bounds[ra].x1, bounds[rb].x1);
          const uy1 = Math.min(bounds[ra].y1, bounds[rb].y1);
          const ux2 = Math.max(bounds[ra].x2, bounds[rb].x2);
          const uy2 = Math.max(bounds[ra].y2, bounds[rb].y2);
          if ((ux2 - ux1) <= 108 && (uy2 - uy1) <= 108) {
            parent[rb] = ra;
            bounds[ra] = { x1: ux1, y1: uy1, x2: ux2, y2: uy2 };
          }
        }
      }
    }

    const clusters = new Map();
    for (let k = 0; k < n; k++) {
      const r = find(k);
      if (!clusters.has(r)) clusters.set(r, []);
      clusters.get(r).push(microIndices[k]);
    }

    const movedLater = new Set();
    const headMembers = new Map();
    for (const members of clusters.values()) {
      if (members.length < 2) continue;
      members.sort((x, y) => x - y);
      const gid = `ico_${++grpSeq}`;
      for (const idx of members) items[idx].groupId = gid;
      headMembers.set(members[0], members.slice(1));
      for (let m = 1; m < members.length; m++) movedLater.add(members[m]);
    }

    if (headMembers.size > 0) {
      const ordered = [];
      for (let i = 0; i < items.length; i++) {
        if (movedLater.has(i)) continue;
        ordered.push(items[i]);
        if (headMembers.has(i)) {
          for (const tailIdx of headMembers.get(i)) ordered.push(items[tailIdx]);
        }
      }
      items.length = 0;
      items.push(...ordered);
    }
  }

  clusterMicroShapes();

  // =========================================================================
  // Stage E: Sibling DOM Shape + Floating Text Unifier (e.g. p2h Slide 8)
  // =========================================================================
  function unifySiblingShapesAndText() {
    const consumed = new Set();
    for (let i = 0; i < items.length; i++) {
      const sh = items[i];
      if (sh.kind !== 'shape' || sh.shape === 'ellipse' || sh.w < 28 || sh.h < 18) continue;
      if (sh.isOuterContainer) continue;
      if (sh.groupId && sh.groupId.startsWith('dbx_')) continue;
      if (sh.w > 1400 && sh.h > 300) continue;

      // Reject outer container shapes that enclose or substantially overlap a smaller shape/card
      let hasChildShape = false;
      for (let j = 0; j < items.length; j++) {
        if (i === j || consumed.has(j)) continue;
        const other = items[j];
        if (other.kind === 'shape' || other.kind === 'card_text' || other.kind === 'hybrid_table' || other.isSvgUnderlay) {
          if (other.w >= 3 && other.h >= 3) {
            const strictlyInside = (
              other.x >= sh.x - 2 && other.y >= sh.y - 2 &&
              other.x + other.w <= sh.x + sh.w + 2 && other.y + other.h <= sh.y + sh.h + 2
            );
            const ix = Math.max(0, Math.min(sh.x + sh.w, other.x + other.w) - Math.max(sh.x, other.x));
            const iy = Math.max(0, Math.min(sh.y + sh.h, other.y + other.h) - Math.max(sh.y, other.y));
            const overlapsSmallerCard = ix > 6 && iy > 6 && (other.w * other.h) < (sh.w * sh.h * 0.90);
            if (strictlyInside || overlapsSmallerCard) {
              hasChildShape = true;
              break;
            }
          }
        }
      }
      if (hasChildShape) continue;

      const enclosedTexts = [];
      const enclosedIcons = [];
      for (let j = i + 1; j < items.length; j++) {
        if (consumed.has(j)) continue;
        const it = items[j];
        if (it.kind === 'text' && !it.isVerticalNarrow && !it.isSvgOverlay) {
          const cx = (it.tightLeft + it.tightRight) / 2;
          const cy = (it.tightTop + it.tightBot) / 2;
          if (cx >= sh.x - 2 && cx <= sh.x + sh.w + 2 && cy >= sh.y - 2 && cy <= sh.y + sh.h + 2) {
            enclosedTexts.push({ idx: j, item: it });
          }
        } else if (it.kind === 'image' && !it.isBgLayer && it.w <= 80 && it.h <= 80) {
          const cx = it.x + it.w / 2;
          const cy = it.y + it.h / 2;
          if (cx >= sh.x - 2 && cx <= sh.x + sh.w + 2 && cy >= sh.y - 2 && cy <= sh.y + sh.h + 2) {
            enclosedIcons.push({ idx: j, item: it });
          }
        }
      }

      if (!enclosedTexts.length) continue;
      enclosedTexts.sort((a, b) => a.item.tightTop - b.item.tightTop);

      let isVerticalStack = enclosedIcons.length === 0;
      for (let k = 0; k + 1 < enclosedTexts.length; k++) {
        if (enclosedTexts[k + 1].item.tightTop < enclosedTexts[k].item.tightBot - 6) {
          isVerticalStack = false;
          break;
        }
      }

      if (isVerticalStack && enclosedTexts.length <= 4) {
        const mergedParas = [];
        for (let k = 0; k < enclosedTexts.length; k++) {
          const curIt = enclosedTexts[k].item;
          for (const p of curIt.paragraphs) mergedParas.push(p);
          if (k + 1 < enclosedTexts.length && mergedParas.length > 0) {
            const gap = Math.max(0, enclosedTexts[k + 1].item.tightTop - curIt.tightBot);
            mergedParas[mergedParas.length - 1].paraSpaceAfterPt = Math.max(2, gap * 0.5);
          }
          consumed.add(enclosedTexts[k].idx);
        }
        const minL = Math.min(...enclosedTexts.map(s => s.item.tightLeft));
        const maxR = Math.max(...enclosedTexts.map(s => s.item.tightRight));
        const minT = Math.min(...enclosedTexts.map(s => s.item.tightTop));
        const maxB = Math.max(...enclosedTexts.map(s => s.item.tightBot));
        const isPill = enclosedTexts.length === 1 && enclosedTexts[0].item.isSingleLine && sh.h <= 64;
        const align = enclosedTexts[0].item.align || 'left';
        const padTop = isPill ? 2 : Math.max(2, minT - sh.y - 1);
        const padBot = isPill ? 2 : Math.max(2, (sh.y + sh.h) - maxB - 1);
        const padLeft = align === 'center' ? 4 : Math.max(3, minL - sh.x - 1);
        const padRight = align === 'center' ? 4 : Math.max(3, Math.min(14, (sh.x + sh.w) - maxR - 2));

        items[i] = {
          kind: 'card_text',
          shape: sh.shape,
          x: sh.x, y: sh.y, w: sh.w, h: sh.h,
          radiusPx: sh.radiusPx,
          fillColor: sh.fillColor,
          fillAlpha: sh.fillAlpha,
          gradSpec: sh.gradSpec || null,
          borderColor: sh.borderColor,
          borderAlpha: sh.borderAlpha,
          borderWidthPx: sh.borderWidthPx,
          borderStyle: sh.borderStyle || 'solid',
          align,
          valign: isPill ? 'middle' : (enclosedTexts.length === 1 ? enclosedTexts[0].item.valign : 'top'),
          fit: 'shrink',
          paddingPx: [padTop, padRight, padBot, padLeft],
          paragraphs: mergedParas,
          groupId: sh.groupId || null,
        };
      } else if (enclosedIcons.length > 0 || enclosedTexts.length >= 1) {
        // Group sibling card + icon(s) + text(s) contiguously at shape's slot
        const gid = sh.groupId || `sib_${++grpSeq}`;
        sh.groupId = gid;
        const groupedExtras = [];
        for (const ic of enclosedIcons) {
          groupedExtras.push({ ...ic.item, groupId: gid });
          consumed.add(ic.idx);
        }
        for (const tx of enclosedTexts) {
          groupedExtras.push({ ...tx.item, groupId: gid });
          consumed.add(tx.idx);
        }
        sh._TrailingGroupExtras = groupedExtras;
      }
    }

    const finalItems = [];
    for (let i = 0; i < items.length; i++) {
      if (consumed.has(i)) continue;
      const it = items[i];
      const extras = it._TrailingGroupExtras;
      delete it._TrailingGroupExtras;
      delete it.isOuterContainer;
      delete it._encShape;
      delete it._lastLineW;
      if (it.paragraphs) {
        for (const p of it.paragraphs) {
          delete p._anchorLeft;
          delete p._anchorTop;
          delete p._anchorBot;
        }
      }
      finalItems.push(it);
      if (extras) {
        for (const ex of extras) {
          if (ex.paragraphs) {
            for (const p of ex.paragraphs) {
              delete p._anchorLeft;
              delete p._anchorTop;
              delete p._anchorBot;
            }
          }
        }
        finalItems.push(...extras);
      }
    }
    items.length = 0;
    items.push(...finalItems);
  }

  unifySiblingShapesAndText();

  return {
    bgColor: slideBgHex,
    notes: slideEl.getAttribute('data-notes') || '',
    items,
  };
}

