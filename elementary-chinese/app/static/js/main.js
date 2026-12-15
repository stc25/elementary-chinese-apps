/* Elementary Chinese — shared page behaviour. © Language Centre, University of Cambridge. */
"use strict";

/* Pinyin on/off. The choice is kept in the browser (localStorage) and applied as a class on <html>,
   which CSS uses to hide the <rt> pinyin above characters. */
(function () {
  const KEY = "ec-pinyin";
  const root = document.documentElement;

  function apply(on) {
    root.classList.toggle("pinyin-off", !on);
    document.querySelectorAll("[data-pinyin-toggle]").forEach(function (button) {
      button.setAttribute("aria-pressed", String(on));
      button.textContent = on ? "Pinyin: on" : "Pinyin: off";
    });
  }

  // Apply the saved choice as early as possible (the script is deferred, so the DOM is ready).
  apply(localStorage.getItem(KEY) !== "off");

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
