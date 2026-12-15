/* Reading Chinese — English tasks and the text tutor, with AI feedback. © Language Centre, University of Cambridge.

   Learners' answers are never stored on the server. While the tab is open, drafts and chat histories are
   kept in sessionStorage (cleared when the tab closes), and the whole conversation is sent with each
   message. Text from the model is always inserted with textContent; only HTML made by the server from
   that text (escaped, with pinyin added to Chinese) is inserted as HTML. */
"use strict";

(function () {
  const WORDS = /[A-Za-z0-9’']+|[一-鿿]/g;
  const WAIT = "Getting feedback… This can take up to a minute.";

  function post(url, body) {
    return window.postJSON(url, body).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (data) {
        if (!r.ok) throw new Error(data.error || "Something went wrong. Please try again.");
        return data;
      });
    });
  }

  function store(key, value) {
    try {
      if (value === null) sessionStorage.removeItem(key);
      else sessionStorage.setItem(key, JSON.stringify(value));
    } catch (e) { /* storage full or blocked: carry on without it */ }
  }

  function restore(key) {
    try { return JSON.parse(sessionStorage.getItem(key)); } catch (e) { return null; }
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  /* ---------- Feedback panel ---------- */

  function renderFeedback(panel, fb) {
    panel.querySelector("[data-fb-summary]").textContent = fb.summary;

    const tbody = panel.querySelector("[data-fb-criteria]");
    tbody.textContent = "";
    fb.criteria.forEach(function (c) {
      const tr = el("tr");
      const name = el("th", "", c.name);
      name.scope = "row";
      const score = el("td", "feedback__score");
      score.appendChild(el("span", "score score--" + c.score, c.score + " / 4"));
      score.appendChild(el("span", "small feedback__descriptor", c.descriptor));
      tr.append(name, score, el("td", "", c.comment));
      tbody.appendChild(tr);
    });

    const goalsBox = panel.querySelector("[data-fb-goals]");
    if (fb.goals) {
      const list = panel.querySelector("[data-fb-goal-list]");
      list.textContent = "";
      fb.goals.forEach(function (g) {
        const li = el("li", g.achieved ? "is-achieved" : "is-missed");
        li.appendChild(el("span", "visually-hidden", g.achieved ? "Achieved: " : "Not yet achieved: "));
        li.appendChild(el("strong", "", g.en));
        if (g.comment) li.appendChild(el("span", "goal-list__comment", " " + g.comment));
        list.appendChild(li);
      });
      goalsBox.hidden = false;
    } else {
      goalsBox.hidden = true;
    }

    const corrections = panel.querySelector("[data-fb-corrections]");
    corrections.textContent = "";
    fb.corrections.forEach(function (c) {
      const li = el("li");
      const pair = el("p", "corrections__pair");
      const wrong = el("del", "", c.original);
      const right = el("ins", "", c.corrected);
      pair.append(el("span", "visually-hidden", "You wrote: "), wrong,
                  el("span", "corrections__arrow", " → "), el("span", "visually-hidden", "The text says: "), right);
      li.append(pair, el("p", "small", c.explanation));
      corrections.appendChild(li);
    });
    panel.querySelector("[data-fb-corrections-box]").hidden = fb.corrections.length === 0;

    const suggestions = panel.querySelector("[data-fb-suggestions]");
    suggestions.textContent = "";
    fb.suggestions.forEach(function (s) { suggestions.appendChild(el("li", "", s)); });
    panel.querySelector("[data-fb-suggestions-box]").hidden = fb.suggestions.length === 0;

    panel.hidden = false;
    panel.focus();
  }

  /* ---------- English tasks ---------- */

  document.querySelectorAll("[data-writing]").forEach(function (form) {
    const section = form.closest(".unit-section");
    const textarea = form.querySelector("textarea");
    const count = form.querySelector("[data-count]");
    const status = form.querySelector("[data-status]");
    const button = form.querySelector("[data-submit]");
    const panel = section.querySelector("[data-feedback-panel]");
    const model = section.querySelector("[data-model-answer]");
    const min = Number(form.dataset.min), max = Number(form.dataset.max);

    function updateCount() {
      const n = (textarea.value.match(WORDS) || []).length;
      if (!max) { count.textContent = n + " words"; return; }
      let note = "aim for " + min + "–" + max;
      if (n > 0 && n < min) note = "a little short: aim for " + min + "–" + max;
      if (n > max) note = "a little long: aim for " + min + "–" + max;
      count.textContent = n + " words (" + note + ")";
    }

    textarea.value = restore(form.dataset.storeKey) || "";
    updateCount();
    textarea.addEventListener("input", function () {
      store(form.dataset.storeKey, textarea.value);
      updateCount();
    });

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      button.disabled = true;
      status.textContent = WAIT;
      post(form.dataset.feedbackUrl, { text: textarea.value }).then(function (fb) {
        status.textContent = "";
        renderFeedback(panel, fb);
        if (model && fb.model_answer) {
          // HTML made by the server from the course content (Markdown, with pinyin added to Chinese)
          model.querySelector("[data-model-lines]").innerHTML = fb.model_answer;
          model.hidden = false;
        }
      }).catch(function (error) {
        status.textContent = error.message;
      }).finally(function () {
        button.disabled = false;
      });
    });
  });

  /* ---------- Text tutor ---------- */

  document.querySelectorAll("[data-chat]").forEach(function (section) {
    const log = section.querySelector("[data-log]");
    const form = section.querySelector("[data-chat-form]");
    const input = section.querySelector("[data-input]");
    const send = section.querySelector("[data-send]");
    const status = section.querySelector("[data-status]");
    const turnsLabel = section.querySelector("[data-turns]");
    const finish = section.querySelector("[data-finish]");
    const restart = section.querySelector("[data-restart]");
    const panel = section.querySelector("[data-feedback-panel]");
    const key = section.dataset.storeKey;
    const maxTurns = Number(section.dataset.maxTurns);
    const openingHTML = log.firstElementChild.outerHTML;
    let state = fresh();
    let busy = false;

    function fresh() {
      return { messages: [{ role: "tutor", text: section.dataset.opening }], finished: false };
    }

    function turns() {
      return state.messages.filter(function (m) { return m.role === "learner"; }).length;
    }

    function addMessage(m, html) {
      const li = el("li", "msg msg--" + m.role);
      li.appendChild(el("span", "msg__who", m.role === "learner" ? "You" : "Tutor"));
      const text = el("span", "msg__text");
      if (html) text.innerHTML = html;  // HTML made by the server: the text escaped, pinyin added
      else text.textContent = m.text;
      li.appendChild(text);
      log.appendChild(li);
      li.scrollIntoView({ block: "nearest" });
      return text;
    }

    function update() {
      const t = turns();
      turnsLabel.textContent = state.finished
        ? "The session has finished. Ask for feedback, or start again."
        : "Answer " + t + " of " + maxTurns + ".";
      input.disabled = state.finished;
      send.disabled = state.finished || busy;
      finish.disabled = busy || t < 2;
      store(key, state.messages.length > 1 ? state : null);
    }

    function setBusy(value, message) {
      busy = value;
      status.textContent = message || "";
      update();
    }

    // Rebuild a conversation saved earlier in this tab; pinyin is added again by the server.
    const saved = restore(key);
    if (saved && Array.isArray(saved.messages) && saved.messages.length > 1) {
      state = saved;
      const spans = state.messages.slice(1).map(function (m) { return addMessage(m); });
      const tutorTexts = state.messages.slice(1).filter(function (m) { return m.role === "tutor"; });
      if (tutorTexts.length) {
        post(section.dataset.renderUrl, { texts: tutorTexts.map(function (m) { return m.text; }) }).then(function (data) {
          let i = 0;
          state.messages.slice(1).forEach(function (m, j) {
            if (m.role === "tutor") spans[j].innerHTML = data.html[i++];
          });
        }).catch(function () { /* plain text is fine */ });
      }
    }
    update();

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      const text = input.value.trim();
      if (!text || busy || state.finished) return;
      const m = { role: "learner", text: text };
      state.messages.push(m);
      addMessage(m);
      input.value = "";
      setBusy(true, "The tutor is writing…");
      post(section.dataset.replyUrl, { messages: state.messages }).then(function (data) {
        const reply = { role: "tutor", text: data.text };
        state.messages.push(reply);
        addMessage(reply, data.html);
        state.finished = data.finished;
        setBusy(false);
        if (!state.finished) input.focus();
      }).catch(function (error) {
        // Take the unanswered message back so the learner can send it again.
        state.messages.pop();
        log.removeChild(log.lastElementChild);
        input.value = text;
        setBusy(false, error.message);
      });
    });

    // Enter sends; Shift+Enter starts a new line. Ignore Enter while an input method is composing.
    input.addEventListener("keydown", function (event) {
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
        event.preventDefault();
        form.requestSubmit();
      }
    });

    finish.addEventListener("click", function () {
      if (busy) return;
      setBusy(true, WAIT);
      post(section.dataset.feedbackUrl, { messages: state.messages }).then(function (fb) {
        state.finished = true;
        setBusy(false);
        renderFeedback(panel, fb);
      }).catch(function (error) {
        setBusy(false, error.message);
      });
    });

    restart.addEventListener("click", function () {
      if (busy) return;
      if (turns() > 0 && !window.confirm("Start the session again? This conversation will be cleared.")) return;
      state = fresh();
      log.innerHTML = openingHTML;  // the server-rendered opening line, kept from page load
      panel.hidden = true;
      status.textContent = "";
      update();
      input.focus();
    });
  });
})();
