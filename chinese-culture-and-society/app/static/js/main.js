/* Chinese Culture and Society — shared page behaviour. © Language Centre, University of Cambridge. */
"use strict";

/* Pinyin on/off. Pinyin is off unless the learner turns it on. The choice is kept in the browser
   (localStorage) and applied as a class on <html>, which CSS uses to hide the <rt> pinyin. */
(function () {
  const KEY = "ccs-pinyin";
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

/* Playback speed buttons: <div data-speed-for="audio-id"><button data-speed="0.9">… */
(function () {
  document.querySelectorAll("[data-speed-for]").forEach(function (group) {
    const audio = document.getElementById(group.dataset.speedFor);
    if (!audio) return;
    group.addEventListener("click", function (event) {
      const button = event.target.closest("[data-speed]");
      if (!button) return;
      audio.playbackRate = Number(button.dataset.speed);
      group.querySelectorAll("[data-speed]").forEach(function (b) {
        b.setAttribute("aria-pressed", String(b === button));
      });
    });
  });
})();

/* Play buttons for single words and examples: <button data-play="url">. One sound at a time. */
(function () {
  let player = null;
  let current = null;
  document.addEventListener("click", function (event) {
    const button = event.target.closest("[data-play]");
    if (!button) return;
    if (player) player.pause();
    if (current) current.classList.remove("is-playing");
    if (current === button) { current = null; return; }
    player = new Audio(button.dataset.play);
    current = button;
    button.classList.add("is-playing");
    player.addEventListener("ended", function () {
      button.classList.remove("is-playing");
      if (current === button) current = null;
    });
    player.play().catch(function () { button.classList.remove("is-playing"); current = null; });
  });
})();

/* Simplified or traditional characters. The server puts both forms in the page; the class
   script-trad on <html> shows the traditional ones. Simplified unless the learner chooses otherwise. */
(function () {
  const KEY = "ccs-script";
  const root = document.documentElement;

  function apply(trad) {
    root.classList.toggle("script-trad", trad);
    document.querySelectorAll("[data-script-toggle]").forEach(function (button) {
      button.setAttribute("aria-pressed", String(trad));
      button.textContent = trad ? "Traditional: on" : "Traditional: off";
    });
  }

  apply(localStorage.getItem(KEY) === "trad");

  document.addEventListener("click", function (event) {
    if (!event.target.closest("[data-script-toggle]")) return;
    const trad = !root.classList.contains("script-trad");
    localStorage.setItem(KEY, trad ? "trad" : "simp");
    apply(trad);
  });
})();

/* Tap-to-gloss. In a text with data-gloss-url, every word is a span.zh-w with data-w (simplified).
   Click or tap a word to see its pinyin and meaning. Keyboard: the text is one tab stop; the arrow
   keys move from word to word, Enter or Space shows the meaning, Escape closes it. */
(function () {
  const texts = document.querySelectorAll("[data-gloss-url]");
  if (!texts.length) return;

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

  function render(data) {
    const trad = document.documentElement.classList.contains("script-trad");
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
      render(data);
      place(word);
    }).catch(function () {
      if (current !== word) return;
      pop.replaceChildren(el("p", "gloss-pop__entry", "The meaning could not be loaded."));
      place(word);
    });
  }

  texts.forEach(function (text) {
    const words = Array.from(text.querySelectorAll(".zh-w"));
    words.forEach(function (w, i) { w.tabIndex = i === 0 ? 0 : -1; });

    text.addEventListener("click", function (event) {
      const word = event.target.closest(".zh-w");
      if (word) { event.stopPropagation(); show(word); }
    });

    text.addEventListener("keydown", function (event) {
      const word = event.target.closest(".zh-w");
      if (!word) return;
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
  });

  document.addEventListener("click", function (event) {
    if (current && !pop.contains(event.target)) close(false);
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && current) close(true);
  });
  window.addEventListener("resize", function () { close(false); });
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
