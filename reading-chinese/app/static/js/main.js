/* Reading Chinese — shared page behaviour. © Language Centre, University of Cambridge. */
"use strict";

/* Pinyin on/off. Pinyin is off unless the learner turns it on. The choice is kept in the browser
   (localStorage) and applied as a class on <html>, which CSS uses to hide the <rt> pinyin. */
(function () {
  const KEY = "rc-pinyin";
  const root = document.documentElement;

  function apply(on) {
    root.classList.toggle("pinyin-off", !on);
    document.querySelectorAll("[data-pinyin-toggle]").forEach(function (button) {
      button.setAttribute("aria-pressed", String(on));
      button.textContent = on ? "Pinyin: on" : "Pinyin: off";
    });
  }

  // Apply the saved choice as early as possible (the script is deferred, so the DOM is ready).
  apply(localStorage.getItem(KEY) === "on");

  document.addEventListener("click", function (event) {
    const button = event.target.closest("[data-pinyin-toggle]");
    if (!button) return;
    const on = root.classList.contains("pinyin-off");
    localStorage.setItem(KEY, on ? "on" : "off");
    apply(on);
  });
})();

/* Characters. The server puts both forms in the page. By default each text shows the script it was
   written in (texts written in traditional characters sit in .as-trad). The learner can choose one script
   for everything: class script-simp or script-trad on <html>. The choice is kept in localStorage. */
(function () {
  const KEY = "rc-script";
  const root = document.documentElement;
  const VALUES = ["written", "simp", "trad"];

  function apply(value) {
    if (VALUES.indexOf(value) < 0) value = "written";
    root.classList.toggle("script-simp", value === "simp");
    root.classList.toggle("script-trad", value === "trad");
    document.querySelectorAll("[data-script-select]").forEach(function (select) { select.value = value; });
  }

  apply(localStorage.getItem(KEY));

  document.addEventListener("change", function (event) {
    const select = event.target.closest("[data-script-select]");
    if (!select) return;
    localStorage.setItem(KEY, select.value);
    apply(select.value);
  });
})();

/* Is this element shown in traditional characters at the moment? */
function rcShowsTraditional(node) {
  const root = document.documentElement;
  if (root.classList.contains("script-trad")) return true;
  if (root.classList.contains("script-simp")) return false;
  return Boolean(node && node.closest(".as-trad"));
}

/* Tap-to-gloss. In a text with data-gloss-url, every word is a span.zh-w with data-w (simplified).
   Click or tap a word to see its pinyin and meaning. Keyboard: the text is one tab stop; the arrow
   keys move from word to word, Enter or Space shows the meaning, Escape closes it.
   Text added to the page later (My text) is set up with window.rcGlossSetup(element). */
(function () {

  const pop = document.createElement("div");
  pop.className = "gloss-pop";
  pop.hidden = true;
  const live = document.createElement("div");
  live.className = "visually-hidden";
  live.setAttribute("aria-live", "polite");
  document.body.append(pop, live);

  const cache = new Map();
  let current = null;

  function el(tag, cls, text, lang) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    if (lang) node.lang = lang;
    return node;
  }

  function close(returnFocus) {
    if (!current) return;
    pop.hidden = true;
    current.classList.remove("is-glossed");
    if (returnFocus) current.focus();
    current = null;
  }

  function render(data, word) {
    const trad = rcShowsTraditional(word);
    pop.replaceChildren();
    const button = el("button", "gloss-pop__close", "×");
    button.type = "button";
    button.setAttribute("aria-label", "Close");
    button.addEventListener("click", function () { close(true); });
    const head = el("p", "gloss-pop__word", trad ? data.trad : data.word, trad ? "zh-Hant" : "zh-Hans");
    pop.append(button, head);
    if (!data.entries.length) pop.append(el("p", "gloss-pop__entry", "No dictionary entry for this word."));
    data.entries.forEach(function (entry) {
      const p = el("p", "gloss-pop__entry");
      p.append(el("span", "pinyin", entry.pinyin), document.createTextNode(" " + entry.meanings.join("; ")),
               el("span", "gloss-pop__source", entry.source));
      pop.append(p);
    });
    live.textContent = (trad ? data.trad : data.word) + ": " +
      data.entries.map(function (e) { return e.pinyin + ", " + e.meanings.join("; "); }).join(". ");
  }

  function place(word) {
    pop.hidden = false;
    const r = word.getBoundingClientRect();
    const width = pop.offsetWidth;
    const left = Math.min(Math.max(8, r.left), document.documentElement.clientWidth - width - 8);
    pop.style.left = (left + window.scrollX) + "px";
    pop.style.top = (r.bottom + window.scrollY + 6) + "px";
  }

  function show(word) {
    if (current === word) { close(false); return; }
    close(false);
    current = word;
    word.classList.add("is-glossed");
    const text = word.closest("[data-gloss-url]");
    const url = text.dataset.glossUrl + "?w=" + encodeURIComponent(word.dataset.w);
    const request = cache.has(url) ? Promise.resolve(cache.get(url))
      : fetch(url, { credentials: "same-origin" }).then(function (r) {
          if (!r.ok) throw new Error(r.status);
          return r.json();
        }).then(function (data) { cache.set(url, data); return data; });
    request.then(function (data) {
      if (current !== word) return;
      render(data, word);
      place(word);
    }).catch(function () {
      if (current !== word) return;
      pop.replaceChildren(el("p", "gloss-pop__entry", "The meaning could not be loaded."));
      place(word);
    });
  }

  function setUp(text) {
    const words = text.querySelectorAll(".zh-w");
    words.forEach(function (w, i) { w.tabIndex = i === 0 ? 0 : -1; });
  }
  document.querySelectorAll("[data-gloss-url]").forEach(setUp);
  window.rcGlossSetup = setUp;

  document.addEventListener("click", function (event) {
    const word = event.target.closest("[data-gloss-url] .zh-w");
    if (word) { event.stopPropagation(); show(word); }
  }, true);

  document.addEventListener("keydown", function (event) {
    const word = event.target.closest && event.target.closest("[data-gloss-url] .zh-w");
    if (!word) return;
    const words = Array.from(word.closest("[data-gloss-url]").querySelectorAll(".zh-w"));
    const i = words.indexOf(word);
    let next = null;
    if (event.key === "ArrowRight" || event.key === "ArrowDown") next = words[i + 1];
    else if (event.key === "ArrowLeft" || event.key === "ArrowUp") next = words[i - 1];
    else if (event.key === "Home") next = words[0];
    else if (event.key === "End") next = words[words.length - 1];
    else if (event.key === "Enter" || event.key === " ") { event.preventDefault(); show(word); return; }
    else return;
    event.preventDefault();
    if (!next) return;
    word.tabIndex = -1;
    next.tabIndex = 0;
    next.focus();
    if (current) close(false);
  });

  document.addEventListener("click", function (event) {
    if (current && !pop.contains(event.target) && !event.target.closest(".zh-w")) close(false);
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && current) close(true);
  });
  window.addEventListener("resize", function () { close(false); });
})();

/* Reading timer on extensive-reading texts: start, read, stop. Only the time is sent to the server,
   which works out the speed from the length of the text and keeps it. */
(function () {
  const csrf = document.querySelector('meta[name="csrf-token"]');
  document.querySelectorAll("[data-timer]").forEach(function (box) {
    const start = box.querySelector("[data-timer-start]");
    const section = box.closest("section") || document;
    const stops = section.querySelectorAll("[data-timer-stop]");
    const clock = box.querySelector("[data-timer-clock]");
    const status = box.querySelector("[data-timer-status]");
    let began = null, tick = null;

    function show(seconds) {
      const m = Math.floor(seconds / 60), s = Math.floor(seconds % 60);
      clock.textContent = m + ":" + (s < 10 ? "0" : "") + s;
    }

    start.addEventListener("click", function () {
      began = Date.now();
      start.hidden = true;
      stops.forEach(function (b) { b.hidden = false; });
      clock.hidden = false;
      status.textContent = "The timer is running. Read the text, then press “I've finished reading”.";
      show(0);
      tick = window.setInterval(function () { show((Date.now() - began) / 1000); }, 1000);
      const text = box.parentElement.querySelector(".text-card");
      if (text) text.scrollIntoView({ block: "start" });
    });

    function finish() {
      window.clearInterval(tick);
      const seconds = (Date.now() - began) / 1000;
      stops.forEach(function (b) { b.hidden = true; });
      box.scrollIntoView({ block: "center" });
      start.hidden = false;
      start.textContent = "Time yourself again";
      if (seconds < 10) { status.textContent = "That was too quick to measure. Try again."; return; }
      window.postJSON(box.dataset.speedUrl, { seconds: Math.round(seconds) }).then(function (r) {
        if (!r.ok) throw new Error();
        return r.json();
      }).then(function (data) {
        status.textContent = "You read " + data.chars + " characters in " + (data.seconds / 60).toFixed(1) +
          " minutes: " + data.cpm + " characters a minute.";
      }).catch(function () {
        status.textContent = "Your time couldn't be saved. Please try again.";
      });
    }
    stops.forEach(function (b) { b.addEventListener("click", finish); });
  });
})();

/* Sending answers to the server. window.postJSON(url, body) posts JSON with the page's CSRF token.
   If the server says the token no longer matches the session (the browser was closed and the learner
   signed in again, or the page is very old), it fetches a fresh token and tries once more, so the
   learner's answer isn't lost. Resolves with the fetch Response. */
(function () {
  const meta = document.querySelector('meta[name="csrf-token"]');
  const urlMeta = document.querySelector('meta[name="csrf-url"]');
  const csrfUrl = urlMeta ? urlMeta.content : "/csrf-token";

  function send(url, body) {
    return fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": meta ? meta.content : "" },
      body: JSON.stringify(body)
    });
  }

  function staleToken(response) {
    if (response.status !== 400) return Promise.resolve(false);
    return response.clone().json().then(function (data) { return Boolean(data && data.csrf); },
                                        function () { return false; });
  }

  window.postJSON = function (url, body) {
    return send(url, body).then(function (response) {
      return staleToken(response).then(function (stale) {
        if (!stale || !meta) return response;
        return fetch(csrfUrl, { credentials: "same-origin", cache: "no-store" })
          .then(function (r) { return r.ok ? r.json() : Promise.reject(r); })
          .then(function (data) { meta.content = data.token; return send(url, body); },
                function () { return response; });
      });
    });
  };
})();


/* Back to top: a floating button that appears once the reader has scrolled down. It scrolls smoothly
   unless the reader prefers reduced motion, then returns keyboard focus to the top of the page. */
(function () {
  const button = document.querySelector("[data-back-to-top]");
  if (!button) return;
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  let queued = false;

  function update() {
    queued = false;
    button.classList.toggle("is-visible", window.scrollY > 400);
  }
  window.addEventListener("scroll", function () {
    if (!queued) { queued = true; window.requestAnimationFrame(update); }
  }, { passive: true });

  button.addEventListener("click", function () {
    window.scrollTo({ top: 0, left: 0, behavior: reduceMotion.matches ? "auto" : "smooth" });
    const home = document.querySelector(".site-header a");
    if (home) home.focus({ preventScroll: true });
  });
  update();
})();
