// 源内AI（全国950自治体版）非公式デモサイト — Interactive UI & Motion Atlas Engine
import { createPlayer } from '../motion-atlas/player.js';
import {
  TEAM_SEVEN,
  PLATFORM_COMMON_FEATURES,
  APP_CATEGORIES,
  APPS_35,
  DATABANK_GROUPS,
  FAQ_ITEMS,
} from './data.js';

const REDUCED_MOTION = window.matchMedia('(prefers-reduced-motion: reduce)');

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

/* ==========================================================================
   1. Platform Common Features Chips
   ========================================================================== */
function renderCommonFeatures() {
  const root = document.getElementById('common-features-root');
  if (!root) return;
  root.innerHTML = PLATFORM_COMMON_FEATURES.map(
    (item) => `<span class="chip">${escapeHtml(item)}</span>`
  ).join('');
}

/* ==========================================================================
   2. 35 Applications — Filterable & Searchable Ledger (All 35 in DOM)
   ========================================================================== */
function renderAppsLedger() {
  const tabsRoot = document.getElementById('cat-tabs-root');
  const groupsRoot = document.getElementById('apps-groups-root');
  const collapsible = document.getElementById('apps-collapsible');
  const toggleBtn = document.getElementById('apps-toggle-btn');
  const closeBottomBtn = document.getElementById('apps-close-bottom');
  const closeBottomWrap = document.getElementById('apps-close-bottom-wrap');
  const searchInput = document.getElementById('app-search');
  const statusEl = document.getElementById('apps-status');
  const emptyEl = document.getElementById('apps-empty');
  const resetBtn = document.getElementById('apps-reset');
  if (!tabsRoot || !groupsRoot) return;

  let activeCat = 'all';
  let query = '';
  let isExpanded = false;

  tabsRoot.innerHTML = APP_CATEGORIES.map(
    (cat) => `
      <button type="button" class="cat-tab" data-cat="${cat.id}" aria-pressed="${cat.id === 'all' ? 'true' : 'false'}">
        <span>${escapeHtml(cat.short)}</span>
        <span class="cat-range">${escapeHtml(cat.range.replace('機能 ', ''))}</span>
      </button>
    `
  ).join('');

  const dataCats = APP_CATEGORIES.filter((c) => c.id !== 'all');
  groupsRoot.innerHTML = dataCats
    .map((cat) => {
      const items = APPS_35.filter((a) => a.category === cat.id);
      const cardsHtml = items
        .map((app) => {
          const noStr = String(app.no).padStart(2, '0');
          const bulletsHtml = app.bullets
            ? `<ul class="app-mini-list">${app.bullets
                .map((b) => `<li><strong>${escapeHtml(b.label)}：</strong>${escapeHtml(b.text)}</li>`)
                .join('')}</ul>`
            : '';
          const linkHtml = app.link
            ? `<p style="margin-top:8px"><a href="${app.link.href}" target="_blank" rel="noopener">${escapeHtml(app.link.label)} ↗</a></p>`
            : '';
          const mcpBadge = app.mcp ? `<span class="mcp-pill">MCP連携</span>` : '';
          const searchBlob = `${app.no} ${app.title} ${app.description} ${(app.bullets || [])
            .map((b) => b.label + ' ' + b.text)
            .join(' ')}`.toLowerCase();

          return `
            <article class="app-card" data-cat="${app.category}" data-search="${escapeHtml(searchBlob)}">
              <div class="app-card-top">
                <span class="app-no">APP ${noStr}</span>
                ${mcpBadge}
              </div>
              <h4>${escapeHtml(app.title)}</h4>
              <p>${escapeHtml(app.description)}</p>
              ${bulletsHtml}
              ${linkHtml}
            </article>
          `;
        })
        .join('');

      return `
        <div class="apps-group" data-group="${cat.id}">
          <div class="apps-group-head">
            <h3>${escapeHtml(cat.kanji)}．${escapeHtml(cat.label)}</h3>
            <span class="apps-group-range">${escapeHtml(cat.range)}${cat.subtitle ? ' ／ ' + escapeHtml(cat.subtitle) : ''}</span>
          </div>
          ${cat.intro ? `<p class="apps-group-intro">${escapeHtml(cat.intro)}</p>` : ''}
          <div class="apps-grid">${cardsHtml}</div>
        </div>
      `;
    })
    .join('');

  const allCards = Array.from(groupsRoot.querySelectorAll('.app-card'));
  const allGroups = Array.from(groupsRoot.querySelectorAll('.apps-group'));
  const tabBtns = Array.from(tabsRoot.querySelectorAll('.cat-tab'));

  function setExpanded(next) {
    isExpanded = next;
    if (collapsible) collapsible.hidden = !isExpanded;
    if (toggleBtn) {
      toggleBtn.setAttribute('aria-expanded', isExpanded ? 'true' : 'false');
      toggleBtn.textContent = isExpanded ? '全35機能の一覧を閉じる（−）' : '全35機能の一覧を開く（＋）';
      toggleBtn.classList.toggle('btn-shu', !isExpanded);
      toggleBtn.classList.toggle('btn-outline-ink', isExpanded);
    }
    applyFilter();
  }

  function applyFilter() {
    const terms = query
      .trim()
      .toLowerCase()
      .split(/\s+/)
      .filter(Boolean);
    let shown = 0;

    for (const card of allCards) {
      const catMatch = activeCat === 'all' || card.dataset.cat === activeCat;
      const blob = card.dataset.search || '';
      const textMatch = terms.every((t) => blob.includes(t));
      const visible = catMatch && textMatch;
      card.classList.toggle('is-hidden', !visible);
      if (visible) shown += 1;
    }

    for (const group of allGroups) {
      const hasVisible = group.querySelector('.app-card:not(.is-hidden)') !== null;
      group.classList.toggle('is-hidden', !hasVisible);
    }

    if (statusEl) {
      statusEl.textContent = isExpanded
        ? `${shown} / ${APPS_35.length} 件表示`
        : `全${APPS_35.length}機能（閉じています）`;
    }
    if (emptyEl) {
      emptyEl.hidden = !isExpanded || shown > 0;
    }
    if (closeBottomWrap) {
      closeBottomWrap.hidden = !isExpanded || shown === 0;
    }
  }

  toggleBtn?.addEventListener('click', () => {
    setExpanded(!isExpanded);
  });

  closeBottomBtn?.addEventListener('click', () => {
    setExpanded(false);
    document.getElementById('features')?.scrollIntoView({ behavior: REDUCED_MOTION.matches ? 'auto' : 'smooth' });
  });

  tabsRoot.addEventListener('click', (e) => {
    const btn = e.target.closest('.cat-tab');
    if (!btn) return;
    activeCat = btn.dataset.cat;
    tabBtns.forEach((b) => b.setAttribute('aria-pressed', b === btn ? 'true' : 'false'));
    if (!isExpanded) setExpanded(true);
    else applyFilter();
  });

  if (searchInput) {
    searchInput.addEventListener('input', () => {
      query = searchInput.value;
      if (query.trim().length > 0 && !isExpanded) {
        setExpanded(true);
      } else {
        applyFilter();
      }
    });
  }

  if (resetBtn) {
    resetBtn.addEventListener('click', () => {
      activeCat = 'all';
      query = '';
      if (searchInput) searchInput.value = '';
      tabBtns.forEach((b) => b.setAttribute('aria-pressed', b.dataset.cat === 'all' ? 'true' : 'false'));
      applyFilter();
      searchInput?.focus();
    });
  }

  setExpanded(false);
}

/* ==========================================================================
   3. Interactive 7人衆 Edo Council Theater (#two)
   ========================================================================== */
function renderCouncilTheater() {
  const rosterRoot = document.getElementById('council-roster');
  const detailRoot = document.getElementById('council-detail');
  if (!rosterRoot || !detailRoot) return;

  let activeIdx = 0;

  rosterRoot.innerHTML = TEAM_SEVEN.map(
    (m, i) => `
      <button
        type="button"
        class="council-member-btn"
        role="tab"
        id="tab-${m.id}"
        aria-controls="council-detail"
        aria-selected="${i === 0 ? 'true' : 'false'}"
        tabindex="${i === 0 ? '0' : '-1'}"
        data-index="${i}"
      >
        <span>${escapeHtml(m.name)}</span>
        <span class="council-stamp">${escapeHtml(m.stamp)}</span>
      </button>
    `
  ).join('');

  const buttons = Array.from(rosterRoot.querySelectorAll('.council-member-btn'));

  function showMember(idx) {
    activeIdx = (idx + TEAM_SEVEN.length) % TEAM_SEVEN.length;
    const m = TEAM_SEVEN[activeIdx];
    buttons.forEach((btn, i) => {
      const selected = i === activeIdx;
      btn.setAttribute('aria-selected', selected ? 'true' : 'false');
      btn.setAttribute('tabindex', selected ? '0' : '-1');
    });
    detailRoot.setAttribute('aria-labelledby', `tab-${m.id}`);
    detailRoot.style.borderLeftColor = m.accent;
    detailRoot.innerHTML = `
      <div class="council-mon" aria-hidden="true">${escapeHtml(m.stamp)}</div>
      <div>
        <div class="council-meta-row">
          <span class="council-name">${escapeHtml(m.name)}</span>
          <span class="council-reading">${escapeHtml(m.reading)} ／ ${escapeHtml(m.eraRole)}</span>
          <span class="council-lens">${escapeHtml(m.aiLens)}</span>
        </div>
        <p class="council-quote">${escapeHtml(m.quote)}</p>
        <p style="margin:0;font-size:0.9rem;color:var(--ink-body)">${escapeHtml(m.focus)}</p>
      </div>
    `;
  }

  rosterRoot.addEventListener('click', (e) => {
    const btn = e.target.closest('.council-member-btn');
    if (!btn) return;
    showMember(Number(btn.dataset.index));
  });

  rosterRoot.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') {
      e.preventDefault();
      showMember(activeIdx + 1);
      buttons[activeIdx].focus();
    } else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') {
      e.preventDefault();
      showMember(activeIdx - 1);
      buttons[activeIdx].focus();
    } else if (e.key === 'Home') {
      e.preventDefault();
      showMember(0);
      buttons[activeIdx].focus();
    } else if (e.key === 'End') {
      e.preventDefault();
      showMember(TEAM_SEVEN.length - 1);
      buttons[activeIdx].focus();
    }
  });

  showMember(0);
}

/* ==========================================================================
   4. Databank × 25 Apps Rendering
   ========================================================================== */
function renderDatabankApps() {
  const root = document.getElementById('databank-apps-root');
  if (!root) return;

  root.innerHTML = DATABANK_GROUPS.map(
    (g) => `
      <div class="kb-group">
        <div class="kb-group-head">
          <span class="seal-stamp seal-stamp--on-washi">${escapeHtml(g.kanji)}</span>
          <h3>${escapeHtml(g.title)}</h3>
          <span class="apps-group-range">${escapeHtml(g.count)}</span>
        </div>
        ${g.baseNote ? `<p class="kb-base-note">${escapeHtml(g.baseNote)}</p>` : ''}
        <div class="apps-grid">
          ${g.items
            .map((item) => {
              const tagsHtml = item.tags
                .map((t) => {
                  if (typeof t === 'string') {
                    return `<span class="kb-tag">${escapeHtml(t)}</span>`;
                  }
                  return `<span class="kb-tag kb-tag--base">${escapeHtml(t.label)}</span>`;
                })
                .join('');
              return `
                <article class="app-card">
                  <h4>${escapeHtml(item.name)}</h4>
                  ${item.sub ? `<p class="kb-sub">${escapeHtml(item.sub)}</p>` : ''}
                  <div class="kb-tags">${tagsHtml}</div>
                  <p class="kb-meta">${escapeHtml(item.meta)}</p>
                </article>
              `;
            })
            .join('')}
        </div>
      </div>
    `
  ).join('');
}

/* ==========================================================================
   5. FAQ Rendering
   ========================================================================== */
function renderFaqs() {
  const root = document.getElementById('faq-root');
  if (!root) return;

  root.innerHTML = FAQ_ITEMS.map(
    (item) => `
      <details class="faq-item"${item.open ? ' open' : ''}>
        <summary>
          <span class="faq-q-wrap">
            <span class="faq-q-badge" aria-hidden="true">Q</span>
            <span>${escapeHtml(item.q)}</span>
          </span>
          <span class="faq-plus" aria-hidden="true">+</span>
        </summary>
        <div class="faq-ans">${escapeHtml(item.a)}</div>
      </details>
    `
  ).join('');
}

/* ==========================================================================
   6. Scroll-Spy Navigation, Progress Hairline & Mobile Drawer (Escape-safe)
   ========================================================================== */
function initNavigation() {
  const toggle = document.getElementById('nav-toggle');
  const drawer = document.getElementById('nav-drawer');
  const progress = document.getElementById('scroll-progress');
  const navLinks = Array.from(document.querySelectorAll('.nav-desktop a.nav-link'));
  const sections = navLinks
    .map((a) => document.querySelector(a.getAttribute('href')))
    .filter(Boolean);

  function closeDrawer(returnFocus = false) {
    if (!drawer || !toggle) return;
    if (!drawer.classList.contains('is-open')) return;
    drawer.classList.remove('is-open');
    toggle.setAttribute('aria-expanded', 'false');
    if (returnFocus) toggle.focus();
  }

  if (toggle && drawer) {
    toggle.addEventListener('click', () => {
      const open = drawer.classList.toggle('is-open');
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
    drawer.addEventListener('click', (e) => {
      if (e.target.closest('a')) {
        closeDrawer(false);
      }
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && drawer.classList.contains('is-open')) {
        e.preventDefault();
        closeDrawer(true);
      }
    });
  }

  function updateScrollUi() {
    const maxScroll = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
    const pct = Math.min(100, Math.max(0, (window.scrollY / maxScroll) * 100));
    if (progress) progress.style.width = `${pct.toFixed(1)}%`;

    let currentId = '';
    const offset = window.scrollY + 160;
    for (const sec of sections) {
      if (sec.offsetTop <= offset) {
        currentId = `#${sec.id}`;
      }
    }
    for (const link of navLinks) {
      link.classList.toggle('is-active', link.getAttribute('href') === currentId);
    }
  }

  window.addEventListener('scroll', updateScrollUi, { passive: true });
  updateScrollUi();
}

/* ==========================================================================
   8. Subtle Magnetic CTA & Odometer Stat Roll-in (Motion Atlas inspired)
   ========================================================================== */
function initMicroPhysics() {
  if (REDUCED_MOTION.matches) return;

  // Magnetic pull on primary buttons (pointer: fine only)
  if (window.matchMedia('(pointer: fine)').matches) {
    document.querySelectorAll('.btn-magnetic').forEach((btn) => {
      btn.addEventListener('pointermove', (ev) => {
        const r = btn.getBoundingClientRect();
        const dx = ((ev.clientX - r.left) / r.width - 0.5) * 10;
        const dy = ((ev.clientY - r.top) / r.height - 0.5) * 8;
        btn.style.transform = `translate3d(${dx.toFixed(1)}px, ${dy.toFixed(1)}px, 0)`;
      });
      btn.addEventListener('pointerleave', () => {
        btn.style.transform = '';
      });
    });
  }

  // Odometer roll-in for hero KPI numbers (clamped >= 0, anchored on first RAF timestamp)
  document.querySelectorAll('[data-count]').forEach((el) => {
    const target = Number(el.dataset.count);
    if (!Number.isFinite(target)) return;
    const format = el.dataset.format === 'comma';
    let start = null;
    const duration = 760;

    function step(now) {
      if (start === null) start = now;
      const t = Math.min(1, Math.max(0, (now - start) / duration));
      const eased = t === 1 ? 1 : 1 - Math.pow(2, -10 * t);
      const val = Math.max(0, Math.round(target * eased));
      el.textContent = format ? val.toLocaleString('ja-JP') : String(val);
      if (t < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  });
}

function initElekiterUnofficialBanner() {
  const canvas = document.getElementById('elekiter-unofficial-canvas');
  if (!canvas) return;
  try {
    const player = createPlayer(canvas, 'lightning', {
      preview: true,
      autoplay: !REDUCED_MOTION.matches,
    });
    player.setAccent('#ff2e2e');
    player.setSpeed(1.15);
    player.setStrength(1.35);
  } catch (err) {
    console.warn('Elekiter unofficial banner fallback:', err);
  }
}

/* ==========================================================================
   9. Official URL Sticker Injector (公式URLステッカーを全公式遷移リンクに貼付)
   ========================================================================== */
const OFFICIAL_DOMAINS = [
  'digital-supporter.net',
  'ai-yamato.east-cloud.jp',
  'east-cloud.jp',
  'www.digital.go.jp',
  'digital.go.jp',
  'www.soumu.go.jp',
  'soumu.go.jp',
  'edu-ai.jp',
  'ed-fusion.co.jp',
  'aieduaward.com',
];

function isOfficialHref(href) {
  if (!href || !href.startsWith('http')) return false;
  try {
    const url = new URL(href);
    if (OFFICIAL_DOMAINS.includes(url.hostname)) return true;
    if (url.hostname === 'github.com' && url.pathname.startsWith('/digital-go-jp/')) return true;
    return false;
  } catch {
    return false;
  }
}

function attachOfficialUrlStickers() {
  document.querySelectorAll('a[href]').forEach((anchor) => {
    const href = anchor.getAttribute('href');
    if (!isOfficialHref(href)) return;
    if (anchor.dataset.officialStickerApplied === 'true') return;

    anchor.dataset.officialStickerApplied = 'true';
    anchor.dataset.officialUrl = 'true';

    const sticker = document.createElement('span');
    const isCard =
      anchor.classList.contains('launch-card') ||
      anchor.classList.contains('fork-card') ||
      anchor.classList.contains('databank-visual');

    sticker.className = isCard ? 'official-sticker official-sticker--corner' : 'official-sticker';
    sticker.textContent = isCard ? '公式URL ↗' : '公式URL';
    sticker.setAttribute('aria-label', '外部の公式URLへ遷移');
    anchor.appendChild(sticker);
  });
}

/* ==========================================================================
   Bootstrap
   ========================================================================== */
document.addEventListener('DOMContentLoaded', () => {
  renderCommonFeatures();
  renderAppsLedger();
  renderCouncilTheater();
  renderDatabankApps();
  renderFaqs();
  initElekiterUnofficialBanner();
  initNavigation();
  initMicroPhysics();
  attachOfficialUrlStickers();
});
