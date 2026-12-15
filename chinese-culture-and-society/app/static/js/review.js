/* Chinese Culture and Society — vocabulary review with spaced repetition. © Language Centre, University of Cambridge.
   The server chooses the cards and keeps each word's schedule (app/srs.py). Cards graded "Again" come
   back at the end of this session. */
"use strict";

(function () {
  const root = document.querySelector("[data-review]");
  if (!root) return;
  const $ = function (sel) { return root.querySelector(sel); };
  const card = $("[data-card]"), back = $("[data-back]"), reveal = $("[data-reveal]"), grades = $("[data-grades]");
  const progress = $("[data-progress]"), status = $("[data-status]");
  let emptyMessage = "";
  let cards = [], gradeUrl = "", index = 0, total = 0, done = 0, revealed = false, busy = false;
  let player = null;

  function days(n) {
    if (n === 0) return "again today";
    if (n === 1) return "1 day";
    if (n < 31) return n + " days";
    if (n < 365) return Math.round(n / 30) + " mo";
    return "1 year";
  }

  function play(url) {
    if (!url) return;
    if (player) player.pause();
    player = new Audio(url);
    player.play().catch(function () {});
  }

  function show() {
    if (index >= cards.length) return finish();
    const c = cards[index];
    revealed = false;
    $("[data-word]").textContent = c.word;
    $("[data-new]").hidden = !c.new;
    $("[data-pinyin]").textContent = c.pinyin;
    $("[data-pos]").textContent = c.pos;
    $("[data-meaning]").textContent = c.en;
    $("[data-example]").hidden = !c.example_html;
    $("[data-example-zh]").innerHTML = c.example_html;  // pinyin HTML made by the server from course content
    $("[data-example-en]").textContent = c.example_en;
    $("[data-play-example]").hidden = !c.example_audio;
    Object.keys(c.previews).forEach(function (g) {
      $('[data-preview="' + g + '"]').textContent = days(c.previews[g]);
    });
    back.hidden = true;
    grades.hidden = true;
    reveal.hidden = false;
    card.hidden = false;
    progress.textContent = "Card " + (done + 1) + " of " + total + (c.new ? " · new word" : "");
    reveal.focus();
  }

  function showAnswer() {
    if (revealed) return;
    revealed = true;
    back.hidden = false;
    reveal.hidden = true;
    grades.hidden = false;
    play(cards[index].audio);
    grades.querySelector('[data-grade="good"]').focus();
  }

  function grade(g) {
    if (!revealed || busy) return;
    const c = cards[index];
    busy = true;
    window.postJSON(gradeUrl, { word: c.word, grade: g }).then(function (r) {
      if (!r.ok) throw new Error();
      return r.json();
    }).then(function (result) {
      status.textContent = "";
      if (result.again) {
        // See it again at the end of this session, with fresh button labels.
        cards.push(Object.assign({}, c, { new: false, previews: { again: 0, hard: 1, good: 1, easy: 4 } }));
      } else {
        done += 1;
      }
      index += 1;
      busy = false;
      show();
    }).catch(function () {
      busy = false;
      status.textContent = "Your answer couldn't be saved. Please try again.";
    });
  }

  function finish() {
    card.hidden = true;
    progress.textContent = "";
    const box = $("[data-done]");
    $("[data-done-text]").textContent = total === 0
      ? emptyMessage
      : "You reviewed " + total + (total === 1 ? " word" : " words") +
        ". Come back tomorrow: words are scheduled so you see them just before you'd forget them.";
    box.hidden = false;
    box.focus();
  }

  root.addEventListener("click", function (event) {
    if (event.target.closest("[data-reveal]")) showAnswer();
    const g = event.target.closest("[data-grade]");
    if (g) grade(g.dataset.grade);
    if (event.target.closest("[data-play-word]")) play(cards[index].audio);
    if (event.target.closest("[data-play-example]")) play(cards[index].example_audio);
  });

  document.addEventListener("keydown", function (event) {
    if (card.hidden || event.ctrlKey || event.metaKey || event.altKey) return;
    if (event.target.matches("input, textarea, select")) return;
    if ((event.key === " " || event.key === "Enter") && !revealed) {
      event.preventDefault();
      showAnswer();
    } else if (revealed && "1234".indexOf(event.key) >= 0 && event.key.length === 1) {
      event.preventDefault();
      grade(["again", "hard", "good", "easy"][Number(event.key) - 1]);
    }
  });

  fetch(root.dataset.cardsUrl, { credentials: "same-origin" }).then(function (r) {
    if (!r.ok) throw new Error();
    return r.json();
  }).then(function (data) {
    cards = data.cards;
    gradeUrl = data.grade_url;
    emptyMessage = data.message;
    total = cards.length;
    show();
  }).catch(function () {
    progress.textContent = "";
    status.textContent = "The review couldn't be loaded. Please reload the page.";
  });
})();
