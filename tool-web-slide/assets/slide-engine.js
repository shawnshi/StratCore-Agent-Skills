/* ==========================================================================
   tool-web-slide: Keynote Stage Runtime, Top-Layer Popover, View Transitions & MWG A11y Engine (v3.1)
   Enhancements in v3.1 (GoogleChrome/modern-web-guidance v1.0 Compliance):
   1. Step 1 Hotfixes:
      - Modifier & IME composition guards (`ctrlKey`/`metaKey`/`altKey`/`isComposing`) prevent hijacking Ctrl+F/Ctrl+T/Ctrl+D.
      - Replaces `aria-hidden` focus-trap hazard with native `inert` + `hidden="until-found"` & `beforematch` auto-jump.
      - Hierarchical `Escape` dismissal (closes `#notes-drawer` first, then exits `overview-mode`, then clears spotlights).
      - Complete WAI-ARIA `tablist`/`tab`/`tabpanel` + `focusgroup="tablist nomemory"` + Arrow/Home/End keyboard roving.
   2. Step 2 Platform Primitives:
      - Native Top-Layer `<dialog id="notes-drawer" popover="manual">` with `toggle` event `aria-expanded` sync.
      - Synced `<meta name="color-scheme">`, `:root[data-theme-mode]`, and OS `prefers-color-scheme` change listener.
      - Progressive `document.startViewTransition()` for slide & overview morphing with post-transition focus routing
        and centralized polite screen-reader live announcements (`#deck-sr-announcer`).
   ========================================================================== */

window.__DECK_READY = false;
window.__DECK_ERROR = null;
window.__HUD_AUTO_HIDE = true;
let __resolveDeckReady;
window.__DECK_READY_PROMISE = new Promise((resolve) => {
  __resolveDeckReady = resolve;
});

function __markDeckReady(error = null) {
  window.__DECK_ERROR = error ? String(error?.message || error) : null;
  window.__DECK_READY = !error;
  if (typeof __resolveDeckReady === 'function') {
    __resolveDeckReady({ ready: !error, error: window.__DECK_ERROR });
  }
  document.dispatchEvent(
    new CustomEvent('web-slide-ready', {
      detail: { ready: !error, error: window.__DECK_ERROR }
    })
  );
}

function __revealAnimatedContent() {
  document.body?.classList.remove('motion-ready');
  document.querySelectorAll('[data-anim]').forEach((el) => {
    el.style.opacity = '1';
    el.style.transform = 'none';
  });
  document.querySelectorAll('[data-spotlight-group].has-spotlight').forEach((el) => {
    el.classList.remove('has-spotlight');
  });
  document.querySelectorAll('[data-stepper].is-stepping').forEach((el) => {
    el.classList.remove('is-stepping');
  });
  document.querySelectorAll('.slide [data-step]').forEach((el) => {
    el.classList.remove('is-step-pending', 'is-step-current');
    el.classList.add('is-step-revealed');
  });
  document.querySelectorAll('[data-live-demo]').forEach((demo) => {
    demo.classList.remove('is-demo-running');
    demo.querySelectorAll('[data-demo-step], .c-demo-step').forEach((st) => {
      st.classList.add('is-demo-visible');
    });
  });
}

(function initWebSlideRuntime() {
  let cleanSourceSnapshot = '';
  let slides = [];
  let cumulativeTargets = [];
  let current = 0;
  let targetIndex = 0;
  let transitionSeq = 0;
  let activeTransition = null;
  let timerSeconds = 0;
  let timerInterval = null;
  let touchStartX = 0;
  let touchStartY = 0;
  let touchValid = false;
  let printRestoreRecords = [];
  let isPrinting = false;
  let overviewRestoreAfterPrint = false;
  let tabIdSeed = 0;
  let hudIdleTimer = null;
  let lastPointerY = 0;
  let syncChannel = null;
  let isSyncApplying = false;
  let presenterFontRem = 1.35;
  const isPresenterView = (() => {
    try {
      return new URLSearchParams(window.location.search || '').get('presenter') === '1';
    } catch (_) {
      return false;
    }
  })();
  const syncStorageKey = 'web-slide-sync::' + (document.title || window.location.pathname || 'deck');
  const demoControllers = new WeakMap();
  const slideStepState = new WeakMap();
  const prefersReducedMotion = () =>
    Boolean(window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches);

  function captureCleanSnapshot() {
    cleanSourceSnapshot = '<!DOCTYPE html>\n' + document.documentElement.outerHTML;
  }

  function announcePolite(msg) {
    const region = document.getElementById('deck-sr-announcer');
    if (region && msg) {
      region.textContent = msg;
    }
  }

  function withViewTransition(mutateDom, options = {}) {
    const seq = ++transitionSeq;
    if (activeTransition && typeof activeTransition.skipTransition === 'function') {
      try { activeTransition.skipTransition(); } catch (_) {}
      activeTransition = null;
    }
    if (
      isPrinting ||
      prefersReducedMotion() ||
      typeof document.startViewTransition !== 'function'
    ) {
      mutateDom();
      options.afterUpdate?.();
      return;
    }
    const heroEl = options.sharedSlide || null;
    const morphPairs = Array.isArray(options.morphPairs) ? options.morphPairs : [];
    const activeMorphs = [];
    if (heroEl) {
      heroEl.style.viewTransitionName = 'deck-active-slide';
    }
    morphPairs.forEach((pair) => {
      if (pair.from && pair.to && pair.from !== pair.to) {
        pair.from.style.viewTransitionName = pair.name;
        activeMorphs.push(pair);
      }
    });
    const cleanupNames = () => {
      if (heroEl) heroEl.style.viewTransitionName = '';
      activeMorphs.forEach((pair) => {
        if (pair.from) pair.from.style.viewTransitionName = '';
        if (pair.to) pair.to.style.viewTransitionName = '';
      });
    };
    try {
      const vt = document.startViewTransition(() => {
        activeMorphs.forEach((pair) => {
          if (pair.from) pair.from.style.viewTransitionName = '';
        });
        mutateDom();
        activeMorphs.forEach((pair) => {
          if (pair.to) pair.to.style.viewTransitionName = pair.name;
        });
      });
      activeTransition = vt;
      vt.finished
        .catch(() => {})
        .finally(() => {
          if (activeTransition === vt) activeTransition = null;
          cleanupNames();
          if (seq === transitionSeq) {
            options.afterUpdate?.();
          }
        });
    } catch (_) {
      activeTransition = null;
      cleanupNames();
      mutateDom();
      options.afterUpdate?.();
    }
  }

  function calibrateOpticalTypography() {
    const cjkRe = /[\u2E80-\u9FFF\uF900-\uFAFF]/;
    const tierRank = { '': 0, 'is-title-md': 1, 'is-title-lg': 2, 'is-title-xl': 3 };
    const rankToClass = ['', 'is-title-md', 'is-title-lg', 'is-title-xl'];

    document.querySelectorAll('.stage-keynote-title.is-single-line, .stage-keynote-title.nowrap').forEach((el) => {
      let existingRank = 0;
      if (el.classList.contains('is-title-xl')) existingRank = 3;
      else if (el.classList.contains('is-title-lg')) existingRank = 2;
      else if (el.classList.contains('is-title-md')) existingRank = 1;

      const txt = (el.textContent || '').trim();
      let units = 0;
      for (const ch of txt) {
        const cp = ch.codePointAt(0) || 0;
        if (cp > 0x2E80 || cjkRe.test(ch)) units += 1.0;
        else if ('MW@%&'.includes(ch)) units += 0.86;
        else if (ch >= 'A' && ch <= 'Z') units += 0.76;
        else if ("IJLijlfrt1.,:;'/|()[] ".includes(ch)) units += 0.34;
        else units += 0.56;
      }
      units *= 1.08;

      let computedRank = 0;
      if (units > 26.0) computedRank = 3;
      else if (units > 21.0) computedRank = 2;
      else if (units > 16.0) computedRank = 1;

      const finalRank = Math.max(existingRank, computedRank);
      el.classList.remove('is-title-md', 'is-title-lg', 'is-title-xl');
      if (finalRank > 0 && rankToClass[finalRank]) {
        el.classList.add(rankToClass[finalRank]);
      }
    });

    document.querySelectorAll('.c-hammer-mega, .c-metric-hammer, .c-metric-hammer-sm, .kn-hammer, .kn-hammer-sm').forEach((el) => {
      const directTxt = Array.from(el.childNodes)
        .filter((n) => n.nodeType === 3)
        .map((n) => n.nodeValue || '')
        .join('');
      if (cjkRe.test(directTxt)) {
        el.classList.add('is-cjk-hammer');
      }
    });
  }

  function parseDurationSeconds(mmss) {
    if (!mmss) return 60;
    const parts = String(mmss).trim().split(':').map((n) => parseInt(n, 10));
    if (parts.length === 2 && !isNaN(parts[0]) && !isNaN(parts[1])) {
      return parts[0] * 60 + parts[1];
    }
    return 60;
  }

  function formatMMSS(totalSec) {
    const m = String(Math.floor(totalSec / 60)).padStart(2, '0');
    const s = String(totalSec % 60).padStart(2, '0');
    return `${m}:${s}`;
  }

  function computeCumulativeSchedule() {
    let running = 0;
    cumulativeTargets = slides.map((slide) => {
      running += parseDurationSeconds(slide.dataset.time || '01:00');
      return slide.dataset.cumTime || formatMMSS(running);
    });
  }

  function getLogicalDimensions() {
    const rawW = parseInt(document.body?.dataset?.deckWidth || document.documentElement?.dataset?.deckWidth || '1920', 10);
    const rawH = parseInt(document.body?.dataset?.deckHeight || document.documentElement?.dataset?.deckHeight || '1080', 10);
    const w = (Number.isFinite(rawW) && rawW > 0) ? rawW : 1920;
    const h = (Number.isFinite(rawH) && rawH > 0) ? rawH : 1080;
    return { width: w, height: h };
  }

  function updateStageScale() {
    const { width: deckW, height: deckH } = getLogicalDimensions();
    document.documentElement.style.setProperty('--slide-width', `${deckW}px`);
    document.documentElement.style.setProperty('--slide-height', `${deckH}px`);

    const vw = window.innerWidth || deckW;
    const vh = window.innerHeight || deckH;
    const scale = Math.min(vw / deckW, vh / deckH);
    document.documentElement.style.setProperty('--deck-scale', scale.toFixed(5));

    const cols = vw >= 1440 ? 4 : vw >= 960 ? 3 : vw >= 600 ? 2 : 1;
    const availW = Math.max(280, vw - 96 - (cols - 1) * 28);
    const cardW = availW / cols;
    const thumbScale = Math.max(0.12, Math.min(0.45, cardW / deckW));
    document.documentElement.style.setProperty('--thumb-scale', thumbScale.toFixed(4));

    if (isPresenterView) {
      const curSlot = document.getElementById('presenter-cur-slot');
      if (curSlot) {
        const cs = Math.min((curSlot.clientWidth - 16) / deckW, (curSlot.clientHeight - 16) / deckH);
        if (cs > 0.05) document.documentElement.style.setProperty('--presenter-cur-scale', cs.toFixed(4));
      }
      const nextSlot = document.getElementById('presenter-next-slot');
      if (nextSlot) {
        const ns = Math.min((nextSlot.clientWidth - 16) / deckW, (nextSlot.clientHeight - 16) / deckH);
        if (ns > 0.05) document.documentElement.style.setProperty('--presenter-next-scale', ns.toFixed(4));
      }
    }
  }

  function scheduleHudIdle(delayMs = 2500) {
    if (hudIdleTimer) {
      clearTimeout(hudIdleTimer);
      hudIdleTimer = null;
    }
    if (isPresenterView || isPrinting) return;
    hudIdleTimer = setTimeout(() => {
      const hud = document.getElementById('hud');
      const inBottomZone = lastPointerY > 0 && window.innerHeight > 0 && lastPointerY >= (window.innerHeight - 72);
      const hudFocusedOrHovered = Boolean(hud && (hud.matches(':hover') || hud.matches(':focus-within')));
      if (
        !document.body.classList.contains('overview-mode') &&
        !isNotesOpen() &&
        !inBottomZone &&
        !hudFocusedOrHovered
      ) {
        document.body.classList.add('is-hud-idle');
      }
    }, delayMs);
  }

  function wakeHud(delayMs = 2500) {
    document.body.classList.remove('is-hud-idle');
    scheduleHudIdle(delayMs);
  }

  function broadcastDeckState() {
    if (isSyncApplying || isPrinting || !slides.length) return;
    const activeSlide = slides[current];
    const st = activeSlide ? slideStepState.get(activeSlide) : null;
    const payload = {
      type: 'deck-sync',
      slide: current,
      stepPos: st ? st.pos : 0,
      themeMode: document.documentElement.dataset.themeMode || 'dark',
      timerSeconds,
      timerRunning: Boolean(timerInterval),
      ts: Date.now(),
    };
    try {
      if (syncChannel) syncChannel.postMessage(payload);
    } catch (_) {}
    try {
      window.localStorage?.setItem(syncStorageKey, JSON.stringify(payload));
    } catch (_) {}
  }

  function applyIncomingDeckState(payload) {
    if (!payload || payload.type !== 'deck-sync' || !slides.length) return;
    isSyncApplying = true;
    try {
      if (typeof payload.themeMode === 'string' && payload.themeMode !== (document.documentElement.dataset.themeMode || 'dark')) {
        applyThemeMode(payload.themeMode);
      }
      if (Number.isFinite(payload.timerSeconds)) {
        timerSeconds = Math.max(0, Math.trunc(payload.timerSeconds));
        const tBtn = document.getElementById('timer-btn');
        if (tBtn) tBtn.textContent = `⏱ ${formatMMSS(timerSeconds)}`;
        const pTimer = document.getElementById('presenter-clock');
        if (pTimer) pTimer.textContent = `⏱ ${formatMMSS(timerSeconds)}`;
      }
      if (typeof payload.timerRunning === 'boolean') {
        if (payload.timerRunning && !timerInterval) toggleTimer();
        else if (!payload.timerRunning && timerInterval) toggleTimer();
      }
      if (Number.isFinite(payload.slide)) {
        const target = Math.max(0, Math.min(slides.length - 1, Math.trunc(payload.slide)));
        if (target !== current) {
          current = target;
          targetIndex = target;
        }
        if (Number.isFinite(payload.stepPos)) {
          applySlideStepState(slides[current], Math.trunc(payload.stepPos));
        }
        renderSlide({ announce: false });
      }
    } finally {
      isSyncApplying = false;
    }
  }

  function initSyncChannel() {
    if (typeof BroadcastChannel === 'function') {
      try {
        syncChannel = new BroadcastChannel(syncStorageKey);
        syncChannel.addEventListener('message', (ev) => applyIncomingDeckState(ev.data));
      } catch (_) {
        syncChannel = null;
      }
    }
    window.addEventListener('storage', (ev) => {
      if (ev.key === syncStorageKey && ev.newValue) {
        try {
          applyIncomingDeckState(JSON.parse(ev.newValue));
        } catch (_) {}
      }
    });
  }

  function openPresenterWindow() {
    if (isPresenterView) return;
    try {
      const url = new URL(window.location.href);
      url.searchParams.set('presenter', '1');
      url.hash = `#slide-${current + 1}`;
      const win = window.open(url.toString(), 'webSlidePresenter', 'popup=yes,width=1320,height=840');
      if (win) {
        setTimeout(broadcastDeckState, 350);
      }
    } catch (_) {}
  }

  function syncPresenterConsoleDom() {
    if (!isPresenterView || !slides.length) return;
    const activeSlide = slides[current];
    const pProgress = document.getElementById('presenter-progress');
    if (pProgress) {
      const ch = activeSlide.dataset.chapter ? ` · ${activeSlide.dataset.chapter}` : '';
      pProgress.textContent = `${String(current + 1).padStart(2, '0')} / ${String(slides.length).padStart(2, '0')}${ch}`;
    }
    const pPace = document.getElementById('presenter-pace');
    if (pPace) {
      const targetTime = activeSlide.dataset.time || '01:00';
      const cumTime = cumulativeTargets[current] || targetTime;
      pPace.textContent = `建议 ${targetTime} · 累计 ${cumTime}`;
    }
    const pNotesTitle = document.getElementById('presenter-slide-title');
    if (pNotesTitle) {
      pNotesTitle.textContent = activeSlide.querySelector('h1')?.textContent?.trim() || activeSlide.dataset.slideId || '';
    }
    const pNotesBody = document.getElementById('presenter-notes-body');
    if (pNotesBody) {
      pNotesBody.textContent = activeSlide.dataset.notes || '本页暂无附加讲稿备注。';
    }
    const nextHost = document.getElementById('presenter-next-deck');
    const nextBadge = document.getElementById('presenter-next-badge');
    if (nextHost) {
      nextHost.replaceChildren();
      const nextIdx = current + 1;
      if (nextIdx < slides.length) {
        const clone = slides[nextIdx].cloneNode(true);
        clone.removeAttribute('id');
        clone.querySelectorAll('[id]').forEach((n) => n.removeAttribute('id'));
        clone.removeAttribute('hidden');
        clone.inert = true;
        clone.classList.add('active');
        nextHost.appendChild(clone);
        if (nextBadge) nextBadge.textContent = `下一页 (${String(nextIdx + 1).padStart(2, '0')})`;
      } else {
        if (nextBadge) nextBadge.textContent = '已至末页';
      }
    }
  }

  function mountPresenterConsole() {
    if (!isPresenterView) return;
    document.body.classList.add('is-presenter-view');
    const deckEl = document.getElementById('deck');
    if (!deckEl) return;

    const bar = document.createElement('header');
    bar.id = 'presenter-bar';
    const leftGrp = document.createElement('div');
    leftGrp.className = 'flex items-center gap-3';
    const badge = document.createElement('span');
    badge.className = 'text-xs font-bold tabular-nums';
    badge.style.color = '#38BDF8';
    badge.textContent = 'PRESENTER CONSOLE · 双屏同步中';
    const progress = document.createElement('span');
    progress.id = 'presenter-progress';
    progress.className = 'text-sm font-bold tabular-nums';
    const pace = document.createElement('span');
    pace.id = 'presenter-pace';
    pace.className = 'text-xs tabular-nums';
    pace.style.color = '#94A3B8';
    leftGrp.append(badge, progress, pace);

    const rightGrp = document.createElement('div');
    rightGrp.className = 'flex items-center gap-2';
    const clockBtn = document.createElement('button');
    clockBtn.type = 'button';
    clockBtn.id = 'presenter-clock';
    clockBtn.textContent = '⏱ 00:00';
    clockBtn.addEventListener('click', toggleTimer);

    const prevB = document.createElement('button');
    prevB.type = 'button';
    prevB.textContent = '◀ 上一步';
    prevB.addEventListener('click', prevSlide);

    const nextB = document.createElement('button');
    nextB.type = 'button';
    nextB.textContent = '下一步 ▶';
    nextB.addEventListener('click', nextSlide);

    const fontDown = document.createElement('button');
    fontDown.type = 'button';
    fontDown.textContent = 'A-';
    fontDown.setAttribute('aria-label', '缩小提词字号');
    fontDown.addEventListener('click', () => {
      presenterFontRem = Math.max(1.0, presenterFontRem - 0.15);
      document.documentElement.style.setProperty('--presenter-font-size', `${presenterFontRem.toFixed(2)}rem`);
    });

    const fontUp = document.createElement('button');
    fontUp.type = 'button';
    fontUp.textContent = 'A+';
    fontUp.setAttribute('aria-label', '放大提词字号');
    fontUp.addEventListener('click', () => {
      presenterFontRem = Math.min(2.2, presenterFontRem + 0.15);
      document.documentElement.style.setProperty('--presenter-font-size', `${presenterFontRem.toFixed(2)}rem`);
    });

    rightGrp.append(clockBtn, prevB, nextB, fontDown, fontUp);
    bar.append(leftGrp, rightGrp);

    const grid = document.createElement('div');
    grid.id = 'presenter-grid';

    const previews = document.createElement('div');
    previews.className = 'presenter-previews';

    const curSlot = document.createElement('div');
    curSlot.id = 'presenter-cur-slot';
    curSlot.className = 'presenter-stage-slot';
    const curBadge = document.createElement('span');
    curBadge.className = 'presenter-slot-badge';
    curBadge.textContent = '当前主舞台画面';
    curSlot.append(curBadge, deckEl);

    const nextSlot = document.createElement('div');
    nextSlot.id = 'presenter-next-slot';
    nextSlot.className = 'presenter-stage-slot is-next-slot';
    const nextBadge = document.createElement('span');
    nextBadge.id = 'presenter-next-badge';
    nextBadge.className = 'presenter-slot-badge';
    nextBadge.textContent = '下一页预览';
    const nextDeck = document.createElement('div');
    nextDeck.id = 'presenter-next-deck';
    nextDeck.setAttribute('aria-hidden', 'true');
    nextSlot.append(nextBadge, nextDeck);

    previews.append(curSlot, nextSlot);

    const notesPane = document.createElement('aside');
    notesPane.id = 'presenter-notes-pane';
    notesPane.setAttribute('aria-label', '演讲者私密逐字稿与答辩口径');
    const notesTitle = document.createElement('div');
    notesTitle.id = 'presenter-slide-title';
    notesTitle.className = 'text-base font-bold pb-3 mb-3 border-b';
    notesTitle.style.borderColor = 'rgba(255,255,255,0.14)';
    notesTitle.style.color = '#93C5FD';
    const notesBody = document.createElement('div');
    notesBody.id = 'presenter-notes-body';
    notesPane.append(notesTitle, notesBody);

    grid.append(previews, notesPane);
    document.body.prepend(bar, grid);
    updateStageScale();
  }

  function detectPlatform() {
    const platform = navigator.userAgentData?.platform || navigator.platform || '';
    if (/Win/i.test(platform)) {
      document.body?.classList.add('is-win');
    }
  }

  function setTabKeyOnRoot(tabRoot, targetKey, moveFocus = false) {
    const buttons = Array.from(tabRoot.querySelectorAll('[data-tab-target]'));
    const panels = Array.from(tabRoot.querySelectorAll('[data-tab-panel]'));
    buttons.forEach((btn) => {
      const active = btn.dataset.tabTarget === targetKey;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
      btn.setAttribute('tabindex', active ? '0' : '-1');
      btn.toggleAttribute('focusgroupstart', active);
      if (active && moveFocus) {
        btn.focus({ preventScroll: true });
      }
    });
    panels.forEach((panel) => {
      const active = panel.dataset.tabPanel === targetKey;
      panel.classList.toggle('is-active', active);
      if (active) {
        panel.removeAttribute('hidden');
        panel.inert = false;
        const hasInteractive = Boolean(panel.querySelector('a[href], button, input, select, textarea, [tabindex]:not([tabindex="-1"])'));
        if (!hasInteractive) {
          panel.setAttribute('tabindex', '0');
        } else {
          panel.removeAttribute('tabindex');
        }
      } else {
        panel.removeAttribute('tabindex');
        panel.inert = true;
        panel.setAttribute('hidden', 'until-found');
      }
    });
  }

  function stopAllLiveDemos() {
    document.querySelectorAll('[data-live-demo]').forEach((demoRoot) => {
      const ctrl = demoControllers.get(demoRoot);
      if (ctrl && typeof ctrl.stopTimers === 'function') {
        ctrl.stopTimers();
      }
    });
  }

  function preparePrintPagination() {
    if (isPrinting && printRestoreRecords.length > 0) return;
    isPrinting = true;
    overviewRestoreAfterPrint = document.body.classList.contains('overview-mode');
    if (overviewRestoreAfterPrint) {
      document.body.classList.remove('overview-mode');
      syncOverviewAria(false);
      updateStageScale();
    }
    stopAllLiveDemos();
    __revealAnimatedContent();
    slides.forEach((sl) => {
      sl.inert = false;
      sl.removeAttribute('hidden');
      sl.removeAttribute('aria-hidden');
    });
    if (printRestoreRecords.length > 0) return;

    slides.forEach((slide) => {
      const tabRoot = slide.querySelector('[data-tabs][data-print-expand="all"]');
      if (!tabRoot) return;
      const buttons = Array.from(tabRoot.querySelectorAll('[data-tab-target]'));
      if (buttons.length <= 1) return;

      const activeBtn = buttons.find((b) => b.classList.contains('is-active')) || buttons[0];
      const origKey = activeBtn.dataset.tabTarget;
      const baseNumText = slide.querySelector('.slide-num')?.textContent || '';

      tabRoot.setAttribute('data-print-cloned', 'true');
      setTabKeyOnRoot(tabRoot, buttons[0].dataset.tabTarget);
      const firstNumEl = slide.querySelector('.slide-num');
      if (firstNumEl && baseNumText) {
        firstNumEl.textContent = `${baseNumText} · [1/${buttons.length}]`;
      }

      const clones = [];
      let anchor = slide;
      for (let i = 1; i < buttons.length; i++) {
        const key = buttons[i].dataset.tabTarget;
        const clone = slide.cloneNode(true);
        clone.classList.remove('active');
        clone.classList.add('is-print-clone');
        clone.setAttribute('data-print-clone', 'true');
        clone.removeAttribute('id');
        clone.removeAttribute('hidden');
        clone.inert = false;
        const idMap = new Map();
        clone.querySelectorAll('[id]').forEach((node) => {
          const oldId = node.getAttribute('id');
          if (oldId) {
            const newId = `${oldId}-print-clone-${i}`;
            idMap.set(oldId, newId);
            node.setAttribute('id', newId);
          }
        });
        if (idMap.size > 0) {
          clone.querySelectorAll('[aria-labelledby], [aria-controls], [aria-describedby]').forEach((node) => {
            for (const attrName of ['aria-labelledby', 'aria-controls', 'aria-describedby']) {
              const rawVal = node.getAttribute(attrName);
              if (rawVal) {
                const mapped = rawVal
                  .split(/\s+/)
                  .map((tok) => idMap.get(tok) || tok)
                  .join(' ');
                node.setAttribute(attrName, mapped);
              }
            }
          });
        }
        const cloneTabRoot = clone.querySelector('[data-tabs][data-print-expand="all"]');
        if (cloneTabRoot) {
          cloneTabRoot.setAttribute('data-print-cloned', 'true');
          setTabKeyOnRoot(cloneTabRoot, key);
        }
        const cloneNumEl = clone.querySelector('.slide-num');
        if (cloneNumEl && baseNumText) {
          cloneNumEl.textContent = `${baseNumText} · [${i + 1}/${buttons.length}]`;
        }
        anchor.insertAdjacentElement('afterend', clone);
        anchor = clone;
        clones.push(clone);
      }

      printRestoreRecords.push({ slide, tabRoot, origKey, baseNumText, clones });
    });
  }

  function cleanupPrintPagination() {
    isPrinting = false;
    if (printRestoreRecords.length) {
      printRestoreRecords.forEach(({ slide, tabRoot, origKey, baseNumText, clones }) => {
        clones.forEach((c) => c.remove());
        tabRoot.removeAttribute('data-print-cloned');
        setTabKeyOnRoot(tabRoot, origKey);
        const numEl = slide.querySelector('.slide-num');
        if (numEl && baseNumText) {
          numEl.textContent = baseNumText;
        }
      });
      printRestoreRecords = [];
    }
    if (overviewRestoreAfterPrint) {
      overviewRestoreAfterPrint = false;
      document.body.classList.add('overview-mode');
      syncOverviewAria(true);
      updateStageScale();
    }
    renderSlide({ announce: false });
  }

  function renderSlide(opts = {}) {
    if (!slides.length) return;
    const isOverview = document.body.classList.contains('overview-mode');
    const total = String(slides.length).padStart(2, '0');
    const curStr = String(current + 1).padStart(2, '0');

    slides.forEach((slide, idx) => {
      const isActive = idx === current;
      slide.classList.toggle('active', isActive);
      slide.removeAttribute('aria-hidden');

      if (isOverview || isPrinting) {
        slide.inert = false;
        slide.removeAttribute('hidden');
        if (isOverview) {
          slide.setAttribute('tabindex', '0');
          if (!slide.hasAttribute('role')) {
            slide.setAttribute('role', 'button');
            slide.dataset.overviewRoleAdded = '1';
          }
          if (!slide.hasAttribute('aria-label')) {
            const h1Txt = slide.querySelector('h1')?.textContent?.trim() || slide.dataset.slideId || '';
            slide.setAttribute('aria-label', `跳转至第 ${idx + 1} 页${h1Txt ? '：' + h1Txt : ''}`);
            slide.dataset.overviewLabelAdded = '1';
          }
          Array.from(slide.children).forEach((ch) => {
            if (!ch.inert) {
              ch.inert = true;
              ch.dataset.overviewInert = '1';
            }
          });
        } else {
          Array.from(slide.children).forEach((ch) => {
            if (ch.dataset.overviewInert === '1') {
              ch.inert = false;
              delete ch.dataset.overviewInert;
            }
          });
        }
      } else {
        slide.removeAttribute('tabindex');
        if (slide.dataset.overviewRoleAdded === '1') {
          slide.removeAttribute('role');
          delete slide.dataset.overviewRoleAdded;
        }
        if (slide.dataset.overviewLabelAdded === '1') {
          slide.removeAttribute('aria-label');
          delete slide.dataset.overviewLabelAdded;
        }
        Array.from(slide.children).forEach((ch) => {
          if (ch.dataset.overviewInert === '1') {
            ch.inert = false;
            delete ch.dataset.overviewInert;
          }
        });
        if (isActive) {
          slide.inert = false;
          slide.removeAttribute('hidden');
        } else {
          slide.inert = true;
          slide.setAttribute('hidden', 'until-found');
        }
      }

      const numEl = slide.querySelector('.slide-num');
      if (numEl) {
        numEl.textContent = `${String(idx + 1).padStart(2, '0')} / ${total}`;
      }
    });

    const counterEl = document.getElementById('hud-counter');
    if (counterEl) {
      counterEl.textContent = `${curStr} / ${total}`;
    }

    const activeSlide = slides[current];
    const chapterEl = document.getElementById('hud-chapter');
    if (chapterEl) {
      chapterEl.textContent = activeSlide.dataset.chapter || '';
    }

    const targetTime = activeSlide.dataset.time || '01:00';
    const cumTime = cumulativeTargets[current] || targetTime;

    const notesContent = document.getElementById('notes-content');
    if (notesContent) {
      notesContent.textContent = activeSlide.dataset.notes || '本页暂无附加讲稿备注。';
    }
    const notesTime = document.getElementById('notes-time-target');
    if (notesTime) {
      notesTime.textContent = `本页 ${targetTime} · 计划累计 ${cumTime}`;
    }
    const hudTime = document.getElementById('slide-target-time');
    if (hudTime) {
      hudTime.textContent = `本页 ${targetTime} · 累计 ${cumTime}`;
    }

    syncPresenterConsoleDom();
    broadcastDeckState();

    if (opts.announce !== false) {
      const h1Text = activeSlide.querySelector('h1')?.textContent?.trim() || activeSlide.dataset.slideId || '';
      announcePolite(`第 ${current + 1} 页，共 ${slides.length} 页${h1Text ? '：' + h1Text : ''}`);
    }

    try {
      if (window.history && window.history.replaceState) {
        window.history.replaceState(null, '', `#slide-${current + 1}`);
      }
    } catch (_) {}
  }

  function focusActiveSlideHeadingIfAbandoned(prevFocusInsideSlide) {
    if (!prevFocusInsideSlide) return;
    const activeSlide = slides[current];
    if (!activeSlide) return;
    const heading = activeSlide.querySelector('h1') || activeSlide;
    if (!heading.hasAttribute('tabindex')) {
      heading.setAttribute('tabindex', '-1');
    }
    heading.focus({ preventScroll: true });
  }

  function getSlideStepElements(slide) {
    if (!slide) return [];
    return Array.from(slide.querySelectorAll('[data-step]')).filter((el) => {
      const inactiveTab = el.closest('.c-tab-panel:not(.is-active)');
      return !inactiveTab;
    });
  }

  function getSlideStepOrder(slide) {
    const nums = new Set();
    getSlideStepElements(slide).forEach((el) => {
      const n = parseInt(el.getAttribute('data-step') || '', 10);
      if (Number.isFinite(n) && n > 0) nums.add(n);
    });
    return Array.from(nums).sort((a, b) => a - b);
  }

  function applySlideStepState(slide, stepPos) {
    if (!slide) return;
    const els = getSlideStepElements(slide);
    const order = getSlideStepOrder(slide);
    if (!order.length) {
      slide.classList.remove('has-steps');
      return;
    }
    const maxPos = order.length;
    const clampedPos = Math.max(0, Math.min(maxPos, stepPos));
    slideStepState.set(slide, { order, pos: clampedPos });

    const revealAll = isPrinting || document.body.classList.contains('overview-mode') || prefersReducedMotion();
    slide.classList.add('has-steps');
    const activeVal = clampedPos > 0 ? order[clampedPos - 1] : 0;
    els.forEach((el) => {
      const n = parseInt(el.getAttribute('data-step') || '0', 10);
      if (!Number.isFinite(n) || n <= 0) return;
      if (revealAll || n <= activeVal) {
        el.classList.remove('is-step-pending');
        el.classList.add('is-step-revealed');
        el.classList.toggle('is-step-current', !revealAll && n === activeVal);
      } else {
        el.classList.add('is-step-pending');
        el.classList.remove('is-step-revealed', 'is-step-current');
      }
    });
  }

  function revealAllSteps(slide) {
    const order = getSlideStepOrder(slide);
    if (!order.length) return;
    applySlideStepState(slide, order.length);
  }

  function advanceStep() {
    const activeSlide = slides[current];
    const order = getSlideStepOrder(activeSlide);
    if (!order.length || isPrinting || prefersReducedMotion()) return false;
    const st = slideStepState.get(activeSlide) || { order, pos: 0 };
    if (st.pos >= order.length) return false;
    const nextPos = st.pos + 1;
    applySlideStepState(activeSlide, nextPos);
    announcePolite(`第 ${current + 1} 页分步揭示 ${nextPos} / ${order.length}`);
    broadcastDeckState();
    return true;
  }

  function retreatStep() {
    const activeSlide = slides[current];
    const order = getSlideStepOrder(activeSlide);
    if (!order.length || isPrinting || prefersReducedMotion()) return false;
    const st = slideStepState.get(activeSlide) || { order, pos: 0 };
    if (st.pos <= 0) return false;
    const prevPos = st.pos - 1;
    applySlideStepState(activeSlide, prevPos);
    announcePolite(`第 ${current + 1} 页分步回退 ${prevPos} / ${order.length}`);
    broadcastDeckState();
    return true;
  }

  function collectUniqueMorphMap(slide) {
    const map = new Map();
    if (!slide) return map;
    slide.querySelectorAll('[data-morph-id]').forEach((el) => {
      const raw = (el.getAttribute('data-morph-id') || '').trim();
      if (!raw || map.has(raw)) return;
      if (el.closest('.c-tab-panel:not(.is-active)')) return;
      map.set(raw, el);
    });
    return map;
  }

  function goToSlide(idx, opts = {}) {
    if (!slides.length || !Number.isFinite(idx)) return;
    const len = slides.length;
    const nextIdx = ((Math.trunc(idx) % len) + len) % len;
    const wasOverview = document.body.classList.contains('overview-mode');
    if (nextIdx === current && nextIdx === targetIndex && !wasOverview) return;

    const prevSlideEl = slides[current];
    const nextSlideEl = slides[nextIdx];
    targetIndex = nextIdx;
    stopAllLiveDemos();

    const activeEl = document.activeElement;
    const focusInPersistentChrome = Boolean(activeEl && activeEl.closest('#hud, #notes-drawer, .nav-zone'));
    const shouldRouteSlideFocus = Boolean(!focusInPersistentChrome && !opts.fromSearch);

    const morphPairs = [];
    if (!wasOverview && !opts.fromSearch && prevSlideEl && nextSlideEl && prevSlideEl !== nextSlideEl) {
      const fromMap = collectUniqueMorphMap(prevSlideEl);
      const toMap = collectUniqueMorphMap(nextSlideEl);
      fromMap.forEach((fromEl, key) => {
        const toEl = toMap.get(key);
        if (toEl) {
          const safeName = `ws-morph-${key.replace(/[^a-zA-Z0-9_-]/g, '-')}`;
          morphPairs.push({ key, name: safeName, from: fromEl, to: toEl });
        }
      });
    }

    const mutate = () => {
      current = nextIdx;
      targetIndex = nextIdx;
      if (wasOverview) {
        document.body.classList.remove('overview-mode');
        syncOverviewAria(false);
        updateStageScale();
      }
      if (opts.fromSearch || opts.revealSteps || opts.direction === 'backward') {
        revealAllSteps(nextSlideEl);
      } else {
        applySlideStepState(nextSlideEl, 0);
      }
      renderSlide({ announce: true });
    };

    if (opts.fromSearch) {
      mutate();
      return;
    }

    withViewTransition(mutate, {
      sharedSlide: wasOverview ? nextSlideEl : null,
      morphPairs,
      afterUpdate: () => focusActiveSlideHeadingIfAbandoned(shouldRouteSlideFocus || wasOverview)
    });
  }

  function nextSlide() {
    if (advanceStep()) return;
    goToSlide(targetIndex + 1, { direction: 'forward' });
  }
  function prevSlide() {
    if (retreatStep()) return;
    goToSlide(targetIndex - 1, { direction: 'backward', revealSteps: true });
  }

  function getEffectiveLightState() {
    const mode = document.documentElement.dataset.themeMode || document.body?.dataset?.themeMode || 'dark';
    if (mode === 'light' || document.body.classList.contains('light-theme')) return true;
    if (mode === 'system') {
      return Boolean(window.matchMedia?.('(prefers-color-scheme: light)')?.matches);
    }
    return false;
  }

  function applyThemeMode(mode) {
    const resolvedLight = mode === 'system'
      ? Boolean(window.matchMedia?.('(prefers-color-scheme: light)')?.matches)
      : mode === 'light';

    document.documentElement.setAttribute('data-theme-mode', mode);
    document.body.setAttribute('data-theme-mode', mode);
    document.body.classList.toggle('light-theme', resolvedLight);

    const metaScheme = document.querySelector('meta[name="color-scheme"]');
    if (metaScheme) {
      metaScheme.setAttribute('content', mode === 'system' ? 'light dark' : (resolvedLight ? 'light' : 'dark'));
    }

    const themeBtn = document.getElementById('btn-theme');
    if (themeBtn) {
      themeBtn.textContent = mode === 'system' ? '自动 (T)' : (resolvedLight ? '亮场 (T)' : '暗场 (T)');
    }
  }

  function toggleTheme() {
    const curMode = document.documentElement.dataset.themeMode || 'dark';
    const nextMode = curMode === 'dark' ? 'light' : (curMode === 'light' ? 'system' : 'dark');
    applyThemeMode(nextMode);
    broadcastDeckState();
  }

  function isNotesOpen() {
    const drawer = document.getElementById('notes-drawer');
    if (!drawer) return false;
    try {
      if (typeof drawer.matches === 'function' && drawer.matches(':popover-open')) return true;
    } catch (_) {}
    return drawer.hasAttribute('open') && !drawer.classList.contains('hidden');
  }

  function syncNotesButtonState(open) {
    const btn = document.getElementById('btn-notes');
    if (btn) {
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    }
  }

  function closeNotes() {
    const drawer = document.getElementById('notes-drawer');
    if (!drawer || !isNotesOpen()) return false;
    if (typeof drawer.hidePopover === 'function' && drawer.hasAttribute('popover')) {
      drawer.hidePopover();
    } else {
      drawer.removeAttribute('open');
      drawer.classList.add('hidden');
    }
    syncNotesButtonState(false);
    return true;
  }

  function toggleNotes() {
    const drawer = document.getElementById('notes-drawer');
    if (!drawer) return;
    if (typeof drawer.togglePopover === 'function' && drawer.hasAttribute('popover')) {
      drawer.togglePopover();
      syncNotesButtonState(isNotesOpen());
    } else {
      const nextOpen = !isNotesOpen();
      if (nextOpen) {
        drawer.setAttribute('open', '');
        drawer.classList.remove('hidden');
      } else {
        drawer.removeAttribute('open');
        drawer.classList.add('hidden');
      }
      syncNotesButtonState(nextOpen);
    }
  }

  function syncOverviewAria(isOverview) {
    const ovBtn = document.getElementById('btn-overview');
    if (ovBtn) {
      ovBtn.setAttribute('aria-pressed', isOverview ? 'true' : 'false');
    }
  }

  function toggleOverview() {
    const entering = !document.body.classList.contains('overview-mode');
    withViewTransition(
      () => {
        document.body.classList.toggle('overview-mode', entering);
        syncOverviewAria(entering);
        updateStageScale();
        renderSlide({ announce: false });
      },
      {
        sharedSlide: slides[current] || null,
        afterUpdate: () => {
          if (entering && slides[current]) {
            slides[current].focus({ preventScroll: false });
          } else if (!entering) {
            focusActiveSlideHeadingIfAbandoned(true);
          }
        }
      }
    );
  }

  function resetActiveSlideOverlays() {
    const activeSlide = slides[current];
    if (!activeSlide) return false;
    let cleared = false;
    activeSlide.querySelectorAll('[data-spotlight-group].has-spotlight').forEach((g) => {
      g.classList.remove('has-spotlight');
      g.querySelectorAll('.is-spotlighted').forEach((el) => el.classList.remove('is-spotlighted'));
      g.dispatchEvent(new CustomEvent('web-slide-reset-spotlight'));
      cleared = true;
    });
    activeSlide.querySelectorAll('[data-stepper].is-stepping').forEach((s) => {
      s.classList.remove('is-stepping');
      s.querySelectorAll('.is-step-active').forEach((el) => el.classList.remove('is-step-active'));
      cleared = true;
    });
    const stepOrder = getSlideStepOrder(activeSlide);
    const stepSt = slideStepState.get(activeSlide);
    if (stepOrder.length && stepSt && stepSt.pos < stepOrder.length) {
      revealAllSteps(activeSlide);
      cleared = true;
    }
    return cleared;
  }

  function toggleTimer() {
    const btn = document.getElementById('timer-btn');
    const pBtn = document.getElementById('presenter-clock');
    if (timerInterval) {
      clearInterval(timerInterval);
      timerInterval = null;
    } else {
      timerInterval = setInterval(() => {
        timerSeconds++;
        if (btn) {
          btn.textContent = `⏱ ${formatMMSS(timerSeconds)}`;
        }
        if (pBtn) {
          pBtn.textContent = `⏱ ${formatMMSS(timerSeconds)}`;
        }
      }, 1000);
    }
    broadcastDeckState();
  }

  function toggleFullscreen() {
    if (!document.fullscreenElement && document.documentElement.requestFullscreen) {
      document.documentElement.requestFullscreen().catch(() => {});
    } else if (document.exitFullscreen) {
      document.exitFullscreen().catch(() => {});
    }
  }

  function downloadHTML() {
    const htmlContent = cleanSourceSnapshot || ('<!DOCTYPE html>\n' + document.documentElement.outerHTML);
    const blob = new Blob([htmlContent], { type: 'text/html;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    const safeTitle = (document.title || 'presentation-deck')
      .replace(/[\\/:*?"<>|]+/g, '-')
      .trim() || 'presentation-deck';
    a.download = `${safeTitle}.html`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function exportPDF() {
    preparePrintPagination();
    try {
      window.print();
    } catch (_) {
      cleanupPrintPagination();
    }
  }

  function initLiveDemos() {
    document.querySelectorAll('[data-live-demo]').forEach((demoRoot) => {
      const steps = Array.from(demoRoot.querySelectorAll('[data-demo-step], .c-demo-step'));
      const playBtn = demoRoot.querySelector('[data-demo-play]');
      const clockEl = demoRoot.querySelector('[data-demo-clock]');
      if (!steps.length) return;

      const intervalMs = parseInt(demoRoot.dataset.demoInterval || '1050', 10) || 1050;
      const defaultPlayLabel = playBtn ? playBtn.textContent.trim() : '▶ 现场回放 (D)';
      let timers = [];

      const clearTimers = () => {
        timers.forEach((id) => clearTimeout(id));
        timers = [];
      };

      const showCompleteRestState = () => {
        clearTimers();
        demoRoot.classList.remove('is-demo-running');
        steps.forEach((st, idx) => {
          st.classList.add('is-demo-visible');
          st.classList.toggle('is-demo-current', idx === steps.length - 1);
        });
        if (clockEl) {
          const lastMs = steps[steps.length - 1].dataset.demoMs || `${(steps.length * 0.6).toFixed(1)}s`;
          clockEl.textContent = lastMs;
        }
        if (playBtn) {
          playBtn.textContent = defaultPlayLabel;
        }
      };

      const playSequence = () => {
        if (demoRoot.classList.contains('is-demo-running')) {
          showCompleteRestState();
          return;
        }
        clearTimers();
        demoRoot.classList.add('is-demo-running');
        steps.forEach((st) => {
          st.classList.remove('is-demo-visible', 'is-demo-current');
        });
        if (clockEl) clockEl.textContent = '0.0s';
        if (playBtn) playBtn.textContent = '⏸ 停止并展开全流';

        steps.forEach((st, idx) => {
          const tId = setTimeout(() => {
            steps.forEach((s, j) => s.classList.toggle('is-demo-current', j === idx));
            st.classList.add('is-demo-visible');
            if (clockEl) {
              clockEl.textContent = st.dataset.demoMs || `${((idx + 1) * 0.6).toFixed(1)}s`;
            }
            if (idx === steps.length - 1) {
              const endId = setTimeout(() => {
                demoRoot.classList.remove('is-demo-running');
                if (playBtn) playBtn.textContent = '↻ 重播实战演示 (D)';
              }, Math.min(700, intervalMs * 0.6));
              timers.push(endId);
            }
          }, idx * intervalMs + 120);
          timers.push(tId);
        });
      };

      showCompleteRestState();

      if (playBtn) {
        playBtn.addEventListener('click', (e) => {
          e.stopPropagation();
          playSequence();
        });
      }

      steps.forEach((st, idx) => {
        if (!st.hasAttribute('tabindex')) st.setAttribute('tabindex', '0');
        const activateStep = (e) => {
          e.stopPropagation();
          clearTimers();
          demoRoot.classList.remove('is-demo-running');
          steps.forEach((s, j) => {
            s.classList.add('is-demo-visible');
            s.classList.toggle('is-demo-current', j === idx);
          });
          if (clockEl && st.dataset.demoMs) {
            clockEl.textContent = st.dataset.demoMs;
          }
          if (playBtn) playBtn.textContent = defaultPlayLabel;
        };
        st.addEventListener('click', activateStep);
        st.addEventListener('keydown', (e) => {
          if (e.isComposing || e.keyCode === 229) return;
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            activateStep(e);
          }
        });
      });

      demoControllers.set(demoRoot, { playSequence, showCompleteRestState, stopTimers: () => { clearTimers(); demoRoot.classList.remove('is-demo-running'); } });
    });
  }

  function triggerActiveSlideDemo() {
    const activeSlide = slides[current];
    if (!activeSlide) return false;
    const demoRoot = activeSlide.querySelector('[data-live-demo]');
    if (!demoRoot) return false;
    const ctrl = demoControllers.get(demoRoot);
    if (ctrl) {
      ctrl.playSequence();
      return true;
    }
    return false;
  }

  function initMicroInteractions() {
    document.querySelectorAll('[data-tabs]').forEach((tabRoot) => {
      const buttons = Array.from(tabRoot.querySelectorAll('[data-tab-target]'));
      const panels = Array.from(tabRoot.querySelectorAll('[data-tab-panel]'));
      if (!buttons.length || !panels.length) return;

      const tabListEl = buttons[0].parentElement;
      if (tabListEl) {
        tabListEl.setAttribute('role', 'tablist');
        tabListEl.setAttribute('focusgroup', 'tablist nomemory');
        if (!tabListEl.hasAttribute('aria-label') && !tabListEl.hasAttribute('aria-labelledby')) {
          tabListEl.setAttribute('aria-label', '内容视角切换');
        }
      }

      const btnIdByKey = new Map();
      buttons.forEach((btn) => {
        const key = btn.dataset.tabTarget;
        if (!btn.id) {
          tabIdSeed += 1;
          const safeKey = String(key || '').replace(/[^a-zA-Z0-9_-]/g, '-') || 'tab';
          btn.id = `deck-tab-${tabIdSeed}-${safeKey}`;
        }
        btn.setAttribute('role', 'tab');
        if (btn.tagName === 'BUTTON' && !btn.hasAttribute('type')) {
          btn.setAttribute('type', 'button');
        }
        btn.removeAttribute('aria-controls');
        btnIdByKey.set(key, btn.id);
      });

      panels.forEach((panel) => {
        const key = panel.dataset.tabPanel;
        panel.setAttribute('role', 'tabpanel');
        const ownerId = btnIdByKey.get(key);
        if (ownerId && !panel.hasAttribute('aria-labelledby') && !panel.hasAttribute('aria-label')) {
          panel.setAttribute('aria-labelledby', ownerId);
        }
        panel.addEventListener('beforematch', () => {
          const parentSlide = panel.closest('.slide');
          if (parentSlide) {
            const sIdx = slides.indexOf(parentSlide);
            if (sIdx >= 0 && (sIdx !== current || document.body.classList.contains('overview-mode'))) {
              goToSlide(sIdx, { fromSearch: true });
            }
          }
          setTabKeyOnRoot(tabRoot, key, false);
        });
      });

      const defaultBtn = buttons.find((b) => b.classList.contains('is-active') || b.getAttribute('aria-selected') === 'true') || buttons[0];
      setTabKeyOnRoot(tabRoot, defaultBtn.dataset.tabTarget, false);

      buttons.forEach((btn, bIdx) => {
        btn.addEventListener('click', (e) => {
          e.stopPropagation();
          setTabKeyOnRoot(tabRoot, btn.dataset.tabTarget, false);
          btn.scrollIntoView?.({ block: 'nearest', inline: 'nearest' });
        });
        btn.addEventListener('keydown', (e) => {
          if (e.isComposing || e.keyCode === 229) return;
          if (e.ctrlKey || e.metaKey || e.altKey) return;
          let targetIdx = -1;
          if (e.key === 'ArrowRight') targetIdx = (bIdx + 1) % buttons.length;
          else if (e.key === 'ArrowLeft') targetIdx = (bIdx - 1 + buttons.length) % buttons.length;
          else if (e.key === 'Home') targetIdx = 0;
          else if (e.key === 'End') targetIdx = buttons.length - 1;

          if (targetIdx >= 0) {
            e.preventDefault();
            e.stopPropagation();
            const targetBtn = buttons[targetIdx];
            setTabKeyOnRoot(tabRoot, targetBtn.dataset.tabTarget, true);
            targetBtn.scrollIntoView?.({ block: 'nearest', inline: 'nearest' });
          }
        });
      });
    });

    document.querySelectorAll('[data-spotlight-group]').forEach((group) => {
      const triggers = Array.from(group.querySelectorAll('[data-spotlight-trigger]'));
      const targets = Array.from(group.querySelectorAll('[data-spotlight-target]'));
      if (!triggers.length || !targets.length) return;

      let pinnedKey = null;

      const applySpotlight = (key) => {
        if (!key) {
          group.classList.remove('has-spotlight');
          triggers.forEach((t) => t.classList.remove('is-spotlighted'));
          targets.forEach((t) => t.classList.remove('is-spotlighted'));
          return;
        }
        group.classList.add('has-spotlight');
        triggers.forEach((t) => t.classList.toggle('is-spotlighted', t.dataset.spotlightTrigger === key));
        targets.forEach((t) => t.classList.toggle('is-spotlighted', t.dataset.spotlightTarget === key));
      };

      group.addEventListener('web-slide-reset-spotlight', () => {
        pinnedKey = null;
        applySpotlight(null);
      });

      triggers.forEach((trigger) => {
        const key = trigger.dataset.spotlightTrigger;
        if (!trigger.hasAttribute('tabindex') && !['BUTTON', 'A'].includes(trigger.tagName)) {
          trigger.setAttribute('tabindex', '0');
        }
        trigger.addEventListener('mouseenter', () => {
          if (!pinnedKey) applySpotlight(key);
        });
        trigger.addEventListener('mouseleave', () => {
          if (!pinnedKey) applySpotlight(null);
        });
        const togglePin = (e) => {
          e.stopPropagation();
          pinnedKey = pinnedKey === key ? null : key;
          applySpotlight(pinnedKey);
        };
        trigger.addEventListener('click', togglePin);
        trigger.addEventListener('keydown', (e) => {
          if (e.isComposing || e.keyCode === 229) return;
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            togglePin(e);
          }
        });
      });
    });

    document.querySelectorAll('[data-stepper]').forEach((stepper) => {
      const items = Array.from(stepper.querySelectorAll('[data-step-item]'));
      if (!items.length) return;

      items.forEach((item, idx) => {
        if (!item.hasAttribute('tabindex') && !['BUTTON', 'A'].includes(item.tagName)) {
          item.setAttribute('tabindex', '0');
        }
        const toggleItem = (e) => {
          e.stopPropagation();
          const alreadyActive = stepper.classList.contains('is-stepping') && item.classList.contains('is-step-active') && items.filter((i) => i.classList.contains('is-step-active')).length === 1;
          if (alreadyActive) {
            stepper.classList.remove('is-stepping');
            items.forEach((i) => i.classList.remove('is-step-active'));
          } else {
            stepper.classList.add('is-stepping');
            items.forEach((i, iIdx) => i.classList.toggle('is-step-active', iIdx === idx));
          }
        };
        item.addEventListener('click', toggleItem);
        item.addEventListener('keydown', (e) => {
          if (e.isComposing || e.keyCode === 229) return;
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            toggleItem(e);
          }
        });
      });
    });

    initLiveDemos();
  }

  function bindHudButtons() {
    const notesDrawer = document.getElementById('notes-drawer');
    const nativePopoverSupported =
      Boolean(notesDrawer && notesDrawer.hasAttribute('popover') && 'popover' in HTMLElement.prototype);

    if (notesDrawer) {
      notesDrawer.addEventListener('toggle', (e) => {
        syncNotesButtonState(e.newState === 'open');
      });
    }

    const bindings = [
      ['btn-prev', prevSlide],
      ['btn-next', nextSlide],
      ['timer-btn', toggleTimer],
      ['btn-presenter', openPresenterWindow],
      ['btn-overview', toggleOverview],
      ['btn-theme', toggleTheme],
      ['btn-fs', toggleFullscreen],
      ['btn-print', exportPDF],
      ['btn-download', downloadHTML]
    ];
    const btnNotes = document.getElementById('btn-notes');
    const btnNotesClose = document.getElementById('btn-notes-close');
    if (btnNotes && (!nativePopoverSupported || !btnNotes.hasAttribute('popovertarget'))) {
      bindings.push(['btn-notes', toggleNotes]);
    }
    if (btnNotesClose && (!nativePopoverSupported || !btnNotesClose.hasAttribute('popovertarget'))) {
      bindings.push(['btn-notes-close', closeNotes]);
    }

    for (const [id, handler] of bindings) {
      const el = document.getElementById(id);
      if (el) {
        el.addEventListener('click', handler);
      }
    }
  }

  function bindEvents() {
    bindHudButtons();
    window.addEventListener('resize', updateStageScale, { passive: true });
    window.addEventListener('pointermove', (e) => {
      lastPointerY = e.clientY || 0;
      wakeHud(2500);
    }, { passive: true });
    const hudEl = document.getElementById('hud');
    if (hudEl) {
      hudEl.addEventListener('focusin', () => wakeHud(4000));
    }

    const deckEl = document.getElementById('deck');
    if (deckEl) {
      deckEl.addEventListener('click', (e) => {
        if (!document.body.classList.contains('overview-mode')) return;
        const clickedSlide = e.target.closest('.slide');
        if (clickedSlide) {
          e.preventDefault();
          e.stopPropagation();
          const sIdx = slides.indexOf(clickedSlide);
          if (sIdx >= 0) goToSlide(sIdx);
        }
      }, true);
      deckEl.addEventListener('keydown', (e) => {
        if (e.isComposing || e.keyCode === 229) return;
        if (!document.body.classList.contains('overview-mode')) return;
        const focusedSlide = e.target.closest('.slide');
        if (!focusedSlide) return;
        const sIdx = slides.indexOf(focusedSlide);
        if (sIdx < 0) return;
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          e.stopPropagation();
          goToSlide(sIdx);
        } else if (['ArrowRight', 'ArrowDown', 'ArrowLeft', 'ArrowUp', 'Home', 'End'].includes(e.key)) {
          e.preventDefault();
          e.stopPropagation();
          const vw = window.innerWidth || 1920;
          const cols = vw >= 1440 ? 4 : vw >= 960 ? 3 : vw >= 600 ? 2 : 1;
          let nextIdx = sIdx;
          if (e.key === 'ArrowRight') nextIdx = Math.min(slides.length - 1, sIdx + 1);
          else if (e.key === 'ArrowLeft') nextIdx = Math.max(0, sIdx - 1);
          else if (e.key === 'ArrowDown') nextIdx = Math.min(slides.length - 1, sIdx + cols);
          else if (e.key === 'ArrowUp') nextIdx = Math.max(0, sIdx - cols);
          else if (e.key === 'Home') nextIdx = 0;
          else if (e.key === 'End') nextIdx = slides.length - 1;
          slides[nextIdx]?.focus({ preventScroll: false });
        }
      });
    }

    document.addEventListener('click', (e) => {
      if (window.getSelection?.()?.toString()?.length > 0) return;
      if (e.target.closest('#hud, #notes-drawer, #nav-prev-zone, #nav-next-zone, button, a, input, select, textarea, summary, [data-prevent-nav], [data-tab-target], [data-spotlight-trigger], [data-step-item], [data-live-demo]')) {
        return;
      }
      if (document.body.classList.contains('overview-mode')) return;

      const clickX = e.clientX;
      const screenWidth = window.innerWidth;
      if (clickX < screenWidth * 0.22) {
        prevSlide();
      } else {
        nextSlide();
      }
    });

    const prevZone = document.getElementById('nav-prev-zone');
    const nextZone = document.getElementById('nav-next-zone');
    if (prevZone) prevZone.addEventListener('click', (e) => { e.stopPropagation(); prevSlide(); });
    if (nextZone) nextZone.addEventListener('click', (e) => { e.stopPropagation(); nextSlide(); });

    let wheelLocked = false;
    window.addEventListener(
      'wheel',
      (e) => {
        if (document.body.classList.contains('overview-mode')) return;
        if (e.target.closest('#notes-drawer')) return;
        if (wheelLocked) return;
        if (Math.abs(e.deltaY) > 25) {
          wheelLocked = true;
          if (e.deltaY > 0) nextSlide();
          else prevSlide();
          setTimeout(() => { wheelLocked = false; }, 280);
        }
      },
      { passive: true }
    );

    window.addEventListener('keydown', (e) => {
      if (e.isComposing || e.keyCode === 229) return;
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target?.tagName) || e.target?.isContentEditable) return;

      if (e.key === 'Escape') {
        if (closeNotes()) {
          e.preventDefault();
        } else if (document.body.classList.contains('overview-mode')) {
          e.preventDefault();
          toggleOverview();
        } else if (resetActiveSlideOverlays()) {
          e.preventDefault();
        }
        return;
      }

      if (document.body.classList.contains('overview-mode')) {
        if (e.key.toLowerCase() === 'o') {
          e.preventDefault();
          toggleOverview();
        } else if (['ArrowRight', 'ArrowDown', 'ArrowLeft', 'ArrowUp', 'Home', 'End'].includes(e.key)) {
          e.preventDefault();
          const focusedSlide = e.target?.closest?.('.slide');
          const baseIdx = focusedSlide ? Math.max(0, slides.indexOf(focusedSlide)) : current;
          const vw = window.innerWidth || 1920;
          const cols = vw >= 1440 ? 4 : vw >= 960 ? 3 : vw >= 600 ? 2 : 1;
          let nextIdx = baseIdx;
          if (e.key === 'ArrowRight') nextIdx = Math.min(slides.length - 1, baseIdx + 1);
          else if (e.key === 'ArrowLeft') nextIdx = Math.max(0, baseIdx - 1);
          else if (e.key === 'ArrowDown') nextIdx = Math.min(slides.length - 1, baseIdx + cols);
          else if (e.key === 'ArrowUp') nextIdx = Math.max(0, baseIdx - cols);
          else if (e.key === 'Home') nextIdx = 0;
          else if (e.key === 'End') nextIdx = slides.length - 1;
          slides[nextIdx]?.focus({ preventScroll: false });
        }
        return;
      }

      if (e.target?.closest?.('#notes-drawer') && ['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End', ' '].includes(e.key)) {
        return;
      }

      if (e.key === ' ') {
        if (e.target?.closest('button, a, summary, [role="tab"], [tabindex="0"]:not([role="tabpanel"]):not(.slide)')) return;
        e.preventDefault();
        if (e.shiftKey) prevSlide();
        else nextSlide();
      } else if (['ArrowRight', 'ArrowDown', 'PageDown'].includes(e.key)) {
        if (e.shiftKey) return;
        e.preventDefault();
        nextSlide();
      } else if (['ArrowLeft', 'ArrowUp', 'PageUp'].includes(e.key)) {
        if (e.shiftKey) return;
        e.preventDefault();
        prevSlide();
      } else if (e.key === 'Home') {
        e.preventDefault();
        goToSlide(0);
      } else if (e.key === 'End') {
        e.preventDefault();
        goToSlide(slides.length - 1);
      } else if (e.key.toLowerCase() === 'd') {
        if (triggerActiveSlideDemo()) {
          e.preventDefault();
        }
      } else if (e.key.toLowerCase() === 't') {
        e.preventDefault();
        toggleTheme();
      } else if (e.key.toLowerCase() === 'p') {
        e.preventDefault();
        openPresenterWindow();
      } else if (e.key.toLowerCase() === 'h') {
        e.preventDefault();
        if (document.body.classList.contains('is-hud-idle')) wakeHud(4000);
        else document.body.classList.add('is-hud-idle');
      } else if (e.key.toLowerCase() === 'n') {
        e.preventDefault();
        toggleNotes();
      } else if (e.key.toLowerCase() === 'o') {
        e.preventDefault();
        toggleOverview();
      } else if (e.key.toLowerCase() === 'f') {
        e.preventDefault();
        toggleFullscreen();
      }
    });

    window.addEventListener('touchstart', (e) => {
      if ((e.touches && e.touches.length > 1) || document.body.classList.contains('overview-mode') || e.target?.closest?.('#notes-drawer')) {
        touchValid = false;
        return;
      }
      touchValid = true;
      touchStartX = e.changedTouches[0].screenX;
      touchStartY = e.changedTouches[0].screenY;
    }, { passive: true });
    window.addEventListener(
      'touchend',
      (e) => {
        if (!touchValid || (e.touches && e.touches.length > 0)) return;
        touchValid = false;
        const dx = e.changedTouches[0].screenX - touchStartX;
        const dy = e.changedTouches[0].screenY - touchStartY;
        if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.5) {
          if (dx < 0) nextSlide();
          else prevSlide();
        }
      },
      { passive: true }
    );

    window.addEventListener('hashchange', () => {
      const m = window.location.hash.match(/#slide-(\d+)/);
      if (m) {
        const idx = parseInt(m[1], 10) - 1;
        if (idx >= 0 && idx < slides.length && idx !== current) {
          goToSlide(idx, { fromSearch: true });
        }
      }
    });

    const schemeMql = window.matchMedia?.('(prefers-color-scheme: light)');
    schemeMql?.addEventListener?.('change', () => {
      const curMode = document.documentElement.dataset.themeMode || 'dark';
      if (curMode === 'system') {
        applyThemeMode('system');
      }
    });

    window.addEventListener('beforeprint', preparePrintPagination);
    window.addEventListener('afterprint', cleanupPrintPagination);
  }

  function boot() {
    try {
      captureCleanSnapshot();
      calibrateOpticalTypography();
      detectPlatform();

      const initialTheme = document.body?.dataset?.theme || document.documentElement?.dataset?.theme || 'swiss';
      document.documentElement.setAttribute('data-theme', initialTheme);

      const initialMode = document.body?.dataset?.themeMode || document.documentElement?.dataset?.themeMode || 'dark';
      applyThemeMode(initialMode);

      updateStageScale();

      if (window.lucide && typeof window.lucide.createIcons === 'function') {
        try { window.lucide.createIcons(); } catch (_) {}
      }

      slides = Array.from(document.querySelectorAll('.slide:not(.is-print-clone)'));
      slides.forEach((slide, idx) => {
        applySlideStepState(slide, 0);
        slide.addEventListener('beforematch', () => {
          goToSlide(idx, { fromSearch: true });
        });
      });
      computeCumulativeSchedule();

      const hashMatch = window.location.hash.match(/#slide-(\d+)/);
      if (hashMatch) {
        const idx = parseInt(hashMatch[1], 10) - 1;
        if (idx >= 0 && idx < slides.length) {
          current = idx;
          targetIndex = idx;
        }
      }

      initMicroInteractions();
      initSyncChannel();
      mountPresenterConsole();
      renderSlide({ announce: false });
      bindEvents();
      scheduleHudIdle(2500);

      window.prevSlide = prevSlide;
      window.nextSlide = nextSlide;
      window.openPresenterWindow = openPresenterWindow;
      window.advanceStep = advanceStep;
      window.retreatStep = retreatStep;
      window.revealAllSteps = revealAllSteps;
      window.goToSlide = goToSlide;
      window.toggleTheme = toggleTheme;
      window.applyThemeMode = applyThemeMode;
      window.toggleNotes = toggleNotes;
      window.closeNotes = closeNotes;
      window.toggleOverview = toggleOverview;
      window.toggleTimer = toggleTimer;
      window.toggleFullscreen = toggleFullscreen;
      window.downloadHTML = downloadHTML;
      window.exportPDF = exportPDF;
      window.updateStageScale = updateStageScale;
      window.triggerActiveSlideDemo = triggerActiveSlideDemo;
      window.preparePrintPagination = preparePrintPagination;
      window.cleanupPrintPagination = cleanupPrintPagination;
      window.__revealAnimatedContent = __revealAnimatedContent;

      __markDeckReady(null);
    } catch (err) {
      __markDeckReady(err);
    }
  }

  if (document.readyState === 'loading') {
    window.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();