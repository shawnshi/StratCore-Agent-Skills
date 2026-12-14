function probeSlideDom(idx) {
      if (typeof window.goToSlide === 'function') { window.goToSlide(idx, { fromSearch: true }); }
      if (typeof window.__revealAnimatedContent === 'function') { window.__revealAnimatedContent(); }
      const slides = Array.from(document.querySelectorAll('.slide:not(.is-print-clone)'));
      const sl = slides[idx];
      if (!sl) return null;
      sl.querySelectorAll('[data-anim]').forEach(el => {
        el.style.opacity = '1';
        el.classList.add('is-visible');
      });

      const sid = sl.getAttribute('data-slide-id') || ('slide-' + (idx + 1));
      const role = sl.getAttribute('data-page-role') || 'content';
      const issues = [];
      const warns = [];

      const sCh0 = sl.clientHeight, sCw0 = sl.clientWidth;
      if (!sl.classList.contains('active') || sCh0 <= 0 || sCw0 <= 0) {
        issues.push(`Slide ${String(idx+1).padStart(2,'0')} (${sid}) failed live mount/activation (active=${sl.classList.contains('active')}, box=${Math.round(sCw0)}x${Math.round(sCh0)}) -> Fix: inspect JS runtime or slide CSS visibility.`);
        return { issues, warns };
      }

      function checkOverflow(labelSuffix) {
        const sCh = sl.clientHeight, sSh = sl.scrollHeight;
        const sCw = sl.clientWidth, sSw = sl.scrollWidth;
        const slr = sl.getBoundingClientRect();
        if (sSh > sCh + 4) {
          issues.push(`Slide ${String(idx+1).padStart(2,'0')} (${sid})${labelSuffix} overflows ${Math.round(sCh)}px stage vertically by +${Math.round(sSh - sCh)}px (scrollHeight=${Math.round(sSh)}px > ${Math.round(sCh)}px) -> Fix: move ~${Math.max(1, Math.ceil((sSh - sCh)/34))} lines of body copy to data-notes, reduce card padding, or split into 2 slides.`);
        }
        if (sSw > sCw + 6) {
          issues.push(`Slide ${String(idx+1).padStart(2,'0')} (${sid})${labelSuffix} overflows ${Math.round(sCw)}px stage horizontally by +${Math.round(sSw - sCw)}px -> Fix: check wide tables, nowrap spans, or fixed SVG widths.`);
        }
        const card = sl.querySelector('.canvas-card');
        const footer = sl.querySelector('footer');
        if (card) {
          if (card.scrollHeight > card.clientHeight + 6) {
            issues.push(`Slide ${String(idx+1).padStart(2,'0')} (${sid})${labelSuffix} .canvas-card clips inner content vertically by +${Math.round(card.scrollHeight - card.clientHeight)}px (scrollHeight=${Math.round(card.scrollHeight)}px > clientHeight=${Math.round(card.clientHeight)}px) -> Fix: condense cards/rows, switch to .stage-open, or split slide.`);
          }
          if (card.scrollWidth > card.clientWidth + 6) {
            issues.push(`Slide ${String(idx+1).padStart(2,'0')} (${sid})${labelSuffix} .canvas-card clips inner content horizontally by +${Math.round(card.scrollWidth - card.clientWidth)}px -> Fix: wrap wide grid/table content inside .canvas-card.`);
          }
          if (footer && !card.contains(footer) && !footer.contains(card)) {
            const cr = card.getBoundingClientRect();
            const fr = footer.getBoundingClientRect();
            if (fr.height > 0 && cr.bottom > fr.top + 3) {
              issues.push(`Slide ${String(idx+1).padStart(2,'0')} (${sid})${labelSuffix} content collides with <footer> by ${Math.round(cr.bottom - fr.top)}px -> Fix: free vertical space in .canvas-card.`);
            }
          }
        }
        const hud = document.getElementById('hud');
        if (hud && footer && !window.__HUD_AUTO_HIDE) {
          const hcs = getComputedStyle(hud);
          if (hcs.display !== 'none' && hcs.visibility !== 'hidden' && parseFloat(hcs.opacity || '1') > 0.05) {
            const hr = hud.getBoundingClientRect();
            const fr = footer.getBoundingClientRect();
            const overlapX = Math.min(hr.right, fr.right) - Math.max(hr.left, fr.left);
            const overlapY = Math.min(hr.bottom, fr.bottom) - Math.max(hr.top, fr.top);
            if (overlapX > 8 && overlapY > 3) {
              warns.push(`Slide ${String(idx+1).padStart(2,'0')} (${sid})${labelSuffix} persistent #hud overlaps <footer> by ${Math.round(overlapY)}px without idle auto-hide -> Fix: upgrade slide-engine.js with v4.2 HUD idle auto-hide.`);
            }
          }
        }
        sl.querySelectorAll('.surface-card, .bento-cell, .c-case-card, .c-pillar, .c-kpi-card').forEach(box => {
          if (box.closest('.c-tab-panel:not(.is-active), [inert], [hidden]')) return;
          const cs = getComputedStyle(box);
          if ((cs.overflowY === 'hidden' || cs.overflowY === 'clip') && box.clientHeight > 0 && box.scrollHeight > box.clientHeight + 8) {
            warns.push(`Slide ${String(idx+1).padStart(2,'0')} (${sid})${labelSuffix} clipped inner card (.${Array.from(box.classList).slice(0,2).join('.')}) vertically by +${Math.round(box.scrollHeight - box.clientHeight)}px -> Fix: reduce card text or increase row height.`);
          }
          if ((cs.overflowX === 'hidden' || cs.overflowX === 'clip') && box.clientWidth > 0 && box.scrollWidth > box.clientWidth + 8) {
            warns.push(`Slide ${String(idx+1).padStart(2,'0')} (${sid})${labelSuffix} clipped inner card (.${Array.from(box.classList).slice(0,2).join('.')}) horizontally by +${Math.round(box.scrollWidth - box.clientWidth)}px -> Fix: shorten wide text or remove nowrap.`);
          }
        });
        sl.querySelectorAll('svg').forEach(svg => {
          if (svg.closest('.keynote-bg-layer, .c-tab-panel:not(.is-active), [inert], [hidden]')) return;
          const sr = svg.getBoundingClientRect();
          if (sr.width <= 0 || sr.height <= 0) return;
          if (sr.right > slr.right + 12 || sr.bottom > slr.bottom + 12 || sr.left < slr.left - 12 || sr.top < slr.top - 12) {
            warns.push(`Slide ${String(idx+1).padStart(2,'0')} (${sid})${labelSuffix} SVG bounding box extends past slide stage -> Fix: constrain SVG container width/height.`);
          }
        });
      }

      checkOverflow('');

      const h1 = sl.querySelector('header h1, h1.stage-keynote-title');
      if (h1 && h1.firstChild) {
        const walker = document.createTreeWalker(h1, NodeFilter.SHOW_TEXT);
        const lineTops = [];
        let node;
        while ((node = walker.nextNode())) {
          if (!node.nodeValue || !node.nodeValue.trim()) continue;
          const range = document.createRange();
          range.selectNodeContents(node);
          const rects = Array.from(range.getClientRects()).filter(r => r.width > 2 && r.height > 4);
          for (const r of rects) {
            if (!lineTops.some(t => Math.abs(t - r.top) < 10)) lineTops.push(r.top);
          }
        }
        const isSingle = h1.classList.contains('is-single-line') || h1.classList.contains('nowrap');
        const maxSingleW = h1.clientWidth > 0 ? Math.min(sl.clientWidth - 48, h1.clientWidth) : (sl.clientWidth - 48);
        if (isSingle && h1.scrollWidth > maxSingleW + 4) {
          issues.push(`Slide ${String(idx+1).padStart(2,'0')} (${sid}) .is-single-line <h1> (${Math.round(h1.scrollWidth)}px) clips available width (${Math.round(maxSingleW)}px) -> Fix: shorten hero title or add .is-title-xl.`);
        } else if (!isSingle && role === 'content' && lineTops.length >= 3) {
          warns.push(`Slide ${String(idx+1).padStart(2,'0')} (${sid}) <h1> wraps to ${lineTops.length} lines in live layout -> Fix: trim <h1> to <=34 chars so header height stays compact.`);
        }
      }

      const tabGroups = [];
      const seenTabBtns = new Set();
      sl.querySelectorAll('[data-tabs]').forEach(grp => {
        const btns = Array.from(grp.querySelectorAll('[data-tab-target]'));
        if (btns.length > 1) {
          tabGroups.push({ root: grp, btns });
          btns.forEach(b => seenTabBtns.add(b));
        }
      });
      const orphanBtns = Array.from(sl.querySelectorAll('[data-tab-target]')).filter(b => !seenTabBtns.has(b));
      if (orphanBtns.length > 1) {
        tabGroups.push({ root: sl, btns: orphanBtns });
      }
      for (const g of tabGroups) {
        let origBtn = g.btns.find(b => b.classList.contains('is-active') || b.getAttribute('aria-selected') === 'true') || g.btns[0];
        for (const btn of g.btns) {
          if (btn === origBtn) continue;
          const targetId = btn.getAttribute('data-tab-target');
          btn.click();
          const switched = btn.classList.contains('is-active') || btn.getAttribute('aria-selected') === 'true';
          if (!switched) {
            warns.push(`Slide ${String(idx+1).padStart(2,'0')} (${sid}) tab button [data-tab-target=${targetId}] failed to activate on click -> Fix: verify data-tabs container wiring.`);
          }
          checkOverflow(` [tab=${targetId}]`);
        }
        if (origBtn) origBtn.click();
      }

      return { issues, warns };
    }
    
