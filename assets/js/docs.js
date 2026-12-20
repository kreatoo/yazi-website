(function () {
  'use strict';

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).then(function () { return true; }, function () { return false; });
    }
    var area = document.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.appendChild(area);
    area.select();
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    document.body.removeChild(area);
    return Promise.resolve(ok);
  }

  function initCodeCopy() {
    document.querySelectorAll('[data-code]').forEach(function (block) {
      var button = block.querySelector('[data-code-copy]');
      var code = block.querySelector('pre code');
      if (!button || !code) return;
      var label = button.querySelector('span');
      var timer = 0;
      button.hidden = false;
      button.addEventListener('click', function () {
        copyText(code.textContent || '').then(function (ok) {
          window.clearTimeout(timer);
          label.textContent = ok ? 'Copied' : 'Select to copy';
          button.classList.toggle('is-copied', ok);
          timer = window.setTimeout(function () {
            label.textContent = 'Copy';
            button.classList.remove('is-copied');
          }, 1600);
        });
      });
    });
  }

  function initSide() {
    var side = document.querySelector('[data-docs-side]');
    var toggle = document.querySelector('[data-side-toggle]');
    if (side) {
      var current = side.querySelector('[aria-current="page"]');
      if (current && side.scrollHeight > side.clientHeight) {
        var top = current.offsetTop - side.clientHeight / 3;
        side.scrollTop = Math.max(0, top);
      }
    }
    if (!side || !toggle) return;
    toggle.addEventListener('click', function () {
      var open = toggle.getAttribute('aria-expanded') !== 'true';
      toggle.setAttribute('aria-expanded', String(open));
      side.classList.toggle('is-open', open);
    });
  }

  function initToc() {
    var links = Array.prototype.slice.call(document.querySelectorAll('[data-toc-link]'));
    if (!links.length || !('IntersectionObserver' in window)) return;
    var byId = {};
    var targets = [];
    links.forEach(function (link) {
      var id = decodeURIComponent(link.getAttribute('href').slice(1));
      var target = document.getElementById(id);
      if (!target) return;
      byId[id] = link;
      targets.push(target);
    });
    var visible = {};
    var active = null;
    function pick() {
      var chosen = null;
      for (var i = 0; i < targets.length; i++) {
        var rect = targets[i].getBoundingClientRect();
        if (rect.top - 120 <= 0) chosen = targets[i];
        else break;
      }
      if (!chosen) chosen = targets[0];
      var link = byId[chosen.id];
      if (link === active) return;
      if (active) active.classList.remove('is-active');
      active = link;
      if (active) {
        active.classList.add('is-active');
        var box = active.closest('.toc__inner');
        if (box) {
          var offset = active.offsetTop - box.clientHeight / 2;
          if (offset > box.scrollTop + box.clientHeight / 2 || offset < box.scrollTop - box.clientHeight / 2) {
            box.scrollTop = Math.max(0, offset);
          }
        }
      }
    }
    var queued = false;
    window.addEventListener('scroll', function () {
      if (queued) return;
      queued = true;
      window.requestAnimationFrame(function () { queued = false; pick(); });
    }, { passive: true });
    pick();
  }

  function initSearch() {
    var root = document.querySelector('[data-search]');
    if (!root) return;
    var input = root.querySelector('[data-search-input]');
    var list = root.querySelector('[data-search-results]');
    var empty = root.querySelector('[data-search-empty]');
    var openers = document.querySelectorAll('[data-search-open]');
    var data = null;
    var rows = [];
    var selected = -1;
    var lastFocus = null;

    function load() {
      if (data) return data;
      var raw = window.YAZI_DOCS || [];
      data = raw.map(function (entry) {
        return {
          page: entry[0], heading: entry[1], url: entry[2], category: entry[3], text: entry[4],
          pageL: entry[0].toLowerCase(), headingL: entry[1].toLowerCase(), textL: entry[4].toLowerCase()
        };
      });
      return data;
    }

    function escapeHtml(value) {
      return value.replace(/[&<>"']/g, function (ch) {
        return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
      });
    }

    function mark(value, terms) {
      var html = escapeHtml(value);
      terms.forEach(function (term) {
        var safe = escapeHtml(term).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        html = html.replace(new RegExp('(' + safe + ')', 'gi'), '<mark>$1</mark>');
      });
      return html;
    }

    function excerpt(entry, terms) {
      var text = entry.text;
      if (!text) return '';
      var at = -1;
      for (var i = 0; i < terms.length && at < 0; i++) at = entry.textL.indexOf(terms[i]);
      if (at < 60) return text.slice(0, 180);
      return '…' + text.slice(at - 50, at + 140);
    }

    function score(entry, terms, phrase) {
      var total = 0;
      for (var i = 0; i < terms.length; i++) {
        var term = terms[i];
        var s = 0;
        if (entry.headingL.indexOf(term) >= 0) s += entry.headingL.indexOf(term) === 0 ? 14 : 9;
        if (entry.pageL.indexOf(term) >= 0) s += entry.pageL.indexOf(term) === 0 ? 10 : 6;
        if (entry.textL.indexOf(term) >= 0) s += 2 + Math.min(3, entry.textL.split(term).length - 1);
        if (!s) return 0;
        total += s;
      }
      if (phrase.length > 3 && (entry.headingL + ' ' + entry.textL).indexOf(phrase) >= 0) total += 8;
      if (!entry.heading) total += 2;
      return total;
    }

    function render() {
      var phrase = input.value.trim().toLowerCase();
      var terms = phrase.split(/\s+/).filter(Boolean);
      list.innerHTML = '';
      rows = [];
      selected = -1;
      if (!terms.length) { empty.hidden = true; return; }
      var hits = [];
      load().forEach(function (entry) {
        var s = score(entry, terms, phrase);
        if (s) hits.push({ entry: entry, score: s });
      });
      hits.sort(function (a, b) { return b.score - a.score; });
      hits = hits.slice(0, 40);
      empty.hidden = hits.length > 0;
      hits.forEach(function (hit, index) {
        var entry = hit.entry;
        var li = document.createElement('li');
        li.className = 'search__result';
        li.setAttribute('role', 'option');
        li.id = 'search-hit-' + index;
        li.innerHTML =
          '<a href="' + escapeHtml(entry.url) + '">' +
          '<span class="search__crumb">' + escapeHtml(entry.category) + ' / ' + escapeHtml(entry.page) + '</span>' +
          '<span class="search__title">' + mark(entry.heading || entry.page, terms) + '</span>' +
          '<span class="search__text">' + mark(excerpt(entry, terms), terms) + '</span></a>';
        li.addEventListener('mousemove', function () { select(index, false); });
        li.querySelector('a').addEventListener('click', function () { close(true); });
        list.appendChild(li);
        rows.push(li);
      });
      if (rows.length) select(0, false);
    }

    function select(index, scroll) {
      if (selected >= 0 && rows[selected]) rows[selected].setAttribute('aria-selected', 'false');
      selected = index;
      var row = rows[selected];
      if (!row) return;
      row.setAttribute('aria-selected', 'true');
      input.setAttribute('aria-activedescendant', row.id);
      if (scroll) row.scrollIntoView({ block: 'nearest' });
    }

    function open() {
      lastFocus = document.activeElement;
      root.hidden = false;
      document.body.classList.add('is-searching');
      input.focus();
      input.select();
      render();
    }

    function close(navigating) {
      root.hidden = true;
      document.body.classList.remove('is-searching');
      if (!navigating && lastFocus && lastFocus.focus) lastFocus.focus();
    }

    openers.forEach(function (button) { button.addEventListener('click', open); });
    root.querySelectorAll('[data-search-close]').forEach(function (el) { el.addEventListener('click', function () { close(false); }); });
    input.addEventListener('input', render);
    input.addEventListener('keydown', function (event) {
      if (event.key === 'ArrowDown') { event.preventDefault(); if (rows.length) select(Math.min(rows.length - 1, selected + 1), true); }
      else if (event.key === 'ArrowUp') { event.preventDefault(); if (rows.length) select(Math.max(0, selected - 1), true); }
      else if (event.key === 'Enter') {
        var row = rows[selected];
        if (row) { event.preventDefault(); close(true); window.location.href = row.querySelector('a').getAttribute('href'); }
      } else if (event.key === 'Escape') { event.preventDefault(); close(false); }
    });
    document.addEventListener('keydown', function (event) {
      if (!root.hidden) return;
      var tag = (event.target && event.target.tagName) || '';
      var typing = /INPUT|TEXTAREA|SELECT/.test(tag) || (event.target && event.target.isContentEditable);
      if ((event.key === '/' && !typing) || ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k')) {
        event.preventDefault();
        open();
      }
    });
  }

  function boot() {
    initCodeCopy();
    initSide();
    initToc();
    initSearch();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
