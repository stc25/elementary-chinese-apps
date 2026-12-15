/* Reading Chinese — My text: a text from the learner's own reading. © Language Centre, University of Cambridge.

   The text is never stored on the server: it is kept in sessionStorage while the tab is open and sent
   with each request. The server returns the text with pinyin and tap-to-gloss words, and answers to the
   learner's questions, as HTML in which everything from the text and the model is escaped. */
"use strict";

(function () {
  const root = document.querySelector("[data-my-text]");
  if (!root) return;
  const KEY = "rc-my-text";
  const $ = function (sel) { return root.querySelector(sel); };
  const form = $("[data-my-text-form]"), input = $("[data-my-text-input]"), status = $("[data-my-text-status]");
  const result = $("[data-my-text-result]"), box = $("[data-my-text-box]"), lines = $("[data-my-text-lines]");
  const ask = $("[data-my-text-ask]"), question = ask.querySelector("textarea");
  const askStatus = $("[data-my-text-ask-status]"), answers = $("[data-my-text-answers]");
  let shown = "";
  let busy = false;

  function post(url, body) {
    return window.postJSON(url, body).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (data) {
        if (!r.ok) throw new Error(data.error || "Something went wrong. Please try again.");
        return data;
      });
    });
  }

  function save() {
    try { sessionStorage.setItem(KEY, input.value); } catch (e) { /* carry on without it */ }
  }

  function showText() {
    const text = input.value.trim();
    if (!text) { status.textContent = "Paste a Chinese text first."; return; }
    status.textContent = "Preparing the text…";
    post(root.dataset.showUrl, { text: text }).then(function (data) {
      status.textContent = "";
      lines.textContent = "";
      data.lines.forEach(function (html) {
        const p = document.createElement("p");
        p.className = "zh-text__line";
        p.innerHTML = html;  // made by the server: the text escaped, with pinyin and word spans
        lines.appendChild(p);
      });
      box.classList.toggle("as-trad", data.trad);
      if (window.rcGlossSetup) window.rcGlossSetup(lines);
      shown = text;
      result.hidden = false;
      result.querySelector("h2").focus({ preventScroll: false });
    }).catch(function (error) { status.textContent = error.message; });
  }

  function askAbout(q) {
    q = q.trim();
    if (!q || busy) return;
    if (!shown) { askStatus.textContent = "Show the text first."; return; }
    busy = true;
    askStatus.textContent = "Getting an answer… This can take up to a minute.";
    const li = document.createElement("li");
    li.className = "msg msg--learner";
    const who = document.createElement("span");
    who.className = "msg__who";
    who.textContent = "You";
    const text = document.createElement("span");
    text.className = "msg__text";
    text.textContent = q;
    li.append(who, text);
    answers.appendChild(li);
    post(root.dataset.askUrl, { text: shown, question: q }).then(function (data) {
      const reply = document.createElement("li");
      reply.className = "msg msg--tutor";
      const name = document.createElement("span");
      name.className = "msg__who";
      name.textContent = "Tutor";
      const body = document.createElement("span");
      body.className = "msg__text";
      body.innerHTML = data.html;  // made by the server: the answer escaped, with pinyin added
      reply.append(name, body);
      answers.appendChild(reply);
      askStatus.textContent = "";
      question.value = "";
    }).catch(function (error) {
      answers.removeChild(li);
      askStatus.textContent = error.message;
    }).finally(function () { busy = false; });
  }

  result.querySelector("h2").tabIndex = -1;
  try { input.value = sessionStorage.getItem(KEY) || ""; } catch (e) { /* empty */ }
  input.addEventListener("input", save);
  form.addEventListener("submit", function (event) { event.preventDefault(); showText(); });
  $("[data-my-text-clear]").addEventListener("click", function () {
    input.value = "";
    save();
    shown = "";
    result.hidden = true;
    answers.textContent = "";
    input.focus();
  });
  ask.addEventListener("submit", function (event) { event.preventDefault(); askAbout(question.value); });
  root.querySelectorAll("[data-my-text-preset]").forEach(function (button) {
    button.addEventListener("click", function () { askAbout(button.dataset.myTextPreset); });
  });
  if (input.value.trim()) showText();
})();
