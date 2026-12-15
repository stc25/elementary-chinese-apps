/* Reading Chinese — automatically marked exercises. © Language Centre, University of Cambridge.

   Each exercise is a <form data-exercise data-type="…" data-check-url="…">. The page holds no answers:
   the learner's response is sent to the server, which marks it, saves the best score and replies with
   {score, correct, parts, solution, explanation, best}. See app/exercises.py for the response formats. */
"use strict";

(function () {

  /* ---------- Collecting the learner's response ---------- */

  function chosen(form) {
    const input = form.querySelector('input[name="choice"]:checked');
    return input ? input.value : null;
  }

  const collect = {
    multiple_choice: function (form) {
      const value = chosen(form);
      return value === null ? null : { choice: Number(value) };
    },
    true_false: function (form) {
      const value = chosen(form);
      return value === null ? null : { choice: value };
    },
    gap_fill: function (form) {
      const gaps = {};
      let filled = false;
      form.querySelectorAll("[data-gap]").forEach(function (input) {
        gaps[input.dataset.gap] = input.value;
        if (input.value.trim()) filled = true;
      });
      return filled ? { gaps: gaps } : null;
    },
    matching: function (form) {
      const pairs = {};
      let filled = false;
      form.querySelectorAll("[data-pair]").forEach(function (select) {
        pairs[select.dataset.pair] = select.value;
        if (select.value) filled = true;
      });
      return filled ? { pairs: pairs } : null;
    },
    word_order: function (form) {
      if (form.querySelector("[data-order-bank] [data-token]")) return null;  // words still unused
      const order = [];
      form.querySelectorAll("[data-order-answer] [data-token]").forEach(function (b) {
        order.push(Number(b.dataset.token));
      });
      return { order: order };
    },
    select_word: function (form) {
      const value = chosen(form);
      return value === null ? null : { choice: Number(value) };
    },
    sentence_order: function (form) {
      const order = [];
      form.querySelectorAll("[data-sentences] [data-index]").forEach(function (li) {
        order.push(Number(li.dataset.index));
      });
      return { order: order };
    }
  };

  const NOT_READY = {
    multiple_choice: "Choose an answer first.",
    true_false: "Choose an answer first.",
    gap_fill: "Fill in the gaps first.",
    matching: "Choose a meaning for each item first.",
    word_order: "Use all the words first.",
    select_word: "Select a word first."
  };

  /* ---------- Interactions ---------- */

  // Gap fill with a word bank: a word goes into the gap that last had focus, or the first empty one.
  function setUpGapFill(form) {
    let target = null;
    form.querySelectorAll("[data-gap]").forEach(function (input) {
      input.addEventListener("focus", function () { target = input; });
    });
    form.addEventListener("click", function (event) {
      const word = event.target.closest("[data-bank-word]");
      if (!word || form.classList.contains("is-checked")) return;
      const gaps = Array.from(form.querySelectorAll("[data-gap]"));
      const gap = target || gaps.find(function (g) { return !g.value; }) || gaps[0];
      gap.value = word.dataset.bankWord;
      const next = gaps[gaps.indexOf(gap) + 1];
      target = next || null;
      (next || gap).focus();
    });
  }

  // Word order: selecting a word moves it between the bank and the sentence.
  function setUpWordOrder(form) {
    const answer = form.querySelector("[data-order-answer]");
    const bank = form.querySelector("[data-order-bank]");
    form.addEventListener("click", function (event) {
      const token = event.target.closest("[data-token]");
      if (!token || form.classList.contains("is-checked")) return;
      (token.parentElement === bank ? answer : bank).appendChild(token);
      token.focus();
    });
  }

  // Sentence order: up and down buttons.
  function setUpSentenceOrder(form) {
    const list = form.querySelector("[data-sentences]");
    form.addEventListener("click", function (event) {
      const button = event.target.closest("[data-move]");
      if (!button || form.classList.contains("is-checked")) return;
      const item = button.closest("li");
      if (button.dataset.move === "-1" && item.previousElementSibling) {
        list.insertBefore(item, item.previousElementSibling);
      } else if (button.dataset.move === "1" && item.nextElementSibling) {
        list.insertBefore(item.nextElementSibling, item);
      }
      button.focus();
    });
  }

  /* ---------- Checking ---------- */

  function controls(form) {
    return form.querySelectorAll("input, select, .token, .move");
  }

  function lock(form, locked) {
    form.classList.toggle("is-checked", locked);
    controls(form).forEach(function (el) {
      if (el.tagName === "BUTTON") el.setAttribute("aria-disabled", String(locked));
      else el.disabled = locked;
    });
  }

  function clearMarks(form) {
    form.querySelectorAll(".is-correct, .is-wrong").forEach(function (el) {
      el.classList.remove("is-correct", "is-wrong");
    });
  }

  function partElements(form, key) {
    if (form.dataset.type === "sentence_order") {
      const item = form.querySelectorAll("[data-sentences] li")[Number(key)];
      return item ? [item] : [];
    }
    return Array.from(form.querySelectorAll('[data-part="' + key + '"]'));
  }

  function showResult(form, result) {
    const feedback = form.querySelector("[data-feedback]");
    const status = form.querySelector("[data-status]");
    clearMarks(form);
    Object.keys(result.parts).forEach(function (key) {
      partElements(form, key).forEach(function (el) {
        el.classList.add(result.parts[key] ? "is-correct" : "is-wrong");
      });
    });
    if (form.dataset.type === "word_order") {
      form.querySelector("[data-order-answer]").classList.add(result.correct ? "is-correct" : "is-wrong");
    }

    feedback.textContent = "";
    const message = document.createElement("p");
    message.className = "exercise__message " + (result.correct ? "is-correct" : "is-wrong");
    message.textContent = result.correct ? "Correct!" :
      (result.score > 0 ? "Partly right: " + Math.round(result.score * 100) + "%. Try again, or show the answer."
                        : "Not quite. Try again, or show the answer.");
    feedback.appendChild(message);
    if (result.correct && result.explanation) addExplanation(form, result.explanation);

    status.hidden = false;
    status.textContent = "Best: " + Math.round(result.best * 100) + "%";
    form.querySelector("[data-retry]").hidden = false;
    form.querySelector("[data-show]").hidden = result.correct;
    form.querySelector("[data-check]").hidden = true;
    form.dataset.answered = "";
    form._result = result;
    form.dispatchEvent(new CustomEvent("exercise:checked", { bubbles: true }));
  }

  // The explanation is HTML made on the server from the course content (Chinese with pinyin).
  function addExplanation(form, html) {
    const feedback = form.querySelector("[data-feedback]");
    if (feedback.querySelector(".exercise__explanation")) return;
    const box = document.createElement("div");
    box.className = "exercise__explanation";
    box.innerHTML = html;
    feedback.appendChild(box);
  }

  function showSolution(form) {
    const result = form._result;
    const box = form.querySelector("[data-solution]");
    box.textContent = "";
    const heading = document.createElement("p");
    heading.className = "exercise__solution-title";
    heading.textContent = result.solution.length > 1 && form.dataset.type !== "word_order"
      ? "Answers:" : "Answer:";
    box.appendChild(heading);
    const list = document.createElement(form.dataset.type === "sentence_order" ? "ol" : "ul");
    result.solution.forEach(function (text, i) {
      const li = document.createElement("li");
      li.lang = "zh-Hans";
      li.textContent = (form.dataset.type === "word_order" && i > 0 ? "or: " : "") + text;
      list.appendChild(li);
    });
    box.appendChild(list);
    box.hidden = false;
    if (result.explanation) addExplanation(form, result.explanation);
    form.querySelector("[data-show]").hidden = true;
  }

  function retry(form) {
    lock(form, false);
    clearMarks(form);
    form.querySelector("[data-feedback]").textContent = "";
    form.querySelector("[data-solution]").hidden = true;
    form.querySelector("[data-retry]").hidden = true;
    form.querySelector("[data-show]").hidden = true;
    form.querySelector("[data-check]").hidden = false;
    const first = form.querySelector("input:not([type=hidden]), select, .token, .move");
    if (first) first.focus();
  }

  function check(form) {
    const response = collect[form.dataset.type](form);
    const feedback = form.querySelector("[data-feedback]");
    if (response === null) {
      feedback.textContent = NOT_READY[form.dataset.type] || "Answer first.";
      return;
    }
    lock(form, true);
    feedback.textContent = "Checking…";
    window.postJSON(form.dataset.checkUrl, { response: response }).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    }).then(function (result) {
      showResult(form, result);
    }).catch(function () {
      lock(form, false);
      feedback.textContent = "Sorry, your answer couldn't be checked. Please try again.";
    });
  }

  /* ---------- Set-up ---------- */

  document.querySelectorAll("[data-exercise]").forEach(function (form) {
    const type = form.dataset.type;
    if (type === "gap_fill") setUpGapFill(form);
    if (type === "word_order") setUpWordOrder(form);
    if (type === "sentence_order") setUpSentenceOrder(form);

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      if (!form.classList.contains("is-checked")) check(form);
    });
    form.querySelector("[data-retry]").addEventListener("click", function () { retry(form); });
    form.querySelector("[data-show]").addEventListener("click", function () { showSolution(form); });
    // A button with aria-disabled stays focusable but does nothing.
    form.addEventListener("click", function (event) {
      const b = event.target.closest('[aria-disabled="true"]');
      if (b) event.stopImmediatePropagation();
    }, true);
  });

  /* ---------- Listening transcripts: available once every question has been checked ---------- */

  document.querySelectorAll("[data-text-group]").forEach(function (group) {
    const button = group.querySelector("[data-transcript-button]");
    const transcript = group.querySelector("[data-transcript]");
    const hint = group.querySelector("[data-transcript-hint]");
    if (!button || !transcript) return;

    group.addEventListener("exercise:checked", function () {
      const all = group.querySelectorAll("[data-exercise]");
      const done = group.querySelectorAll("[data-exercise][data-answered]");
      if (all.length === done.length) {
        button.disabled = false;
        if (hint) hint.hidden = true;
      }
    });
    button.addEventListener("click", function () {
      transcript.hidden = !transcript.hidden;
      button.setAttribute("aria-expanded", String(!transcript.hidden));
      button.textContent = transcript.hidden ? "Show transcript" : "Hide transcript";
    });
  });
})();
