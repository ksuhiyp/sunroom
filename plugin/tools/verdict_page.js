// The eye-verdict page's answer state: the answers, the picture he is on, a copy in localStorage and the payload he
// downloads. Plain script, one global (`VerdictState`), no modules: verdict_page.py inlines it into the page, and the
// tests load it with node's `vm`. Tests: test_verdict_page_js.mjs (node --test).
(function () {
  "use strict";

  // The answers every question of a kind offers; a "which" question lists its own. "cant-see" and "not-sure" are on
  // every question and never count as pass or fail (the Python side, eye_questions.outcome, reads them so).
  var KIND_CHOICES = Object.assign(Object.create(null), { looks: ["right", "off"], pair: ["left", "right"] });
  var ALWAYS = ["cant-see", "not-sure"];

  // Only a "which" question brings its own choices; looks and pair always offer their fixed ones. A settings page (data
  // `pairSame` true, BL-135: today's render against the default) also lets a pair be "same": the two look alike.
  function offered(question, pairSame) {
    var own = question.kind === "which" ? (Array.isArray(question.choices) ? question.choices : []) : KIND_CHOICES[question.kind] || [];
    if (pairSame && question.kind === "pair") {
      own = own.concat(["same"]);
    }
    return own.concat(ALWAYS);
  }

  function isEntry(value) {
    return value !== null && typeof value === "object" && typeof value.choice === "string" && typeof value.at === "string";
  }

  function read(storage, key) {
    try {
      var text = storage.getItem(key);
      var stored = text === null || text === undefined ? null : JSON.parse(text);
      if (stored !== null && typeof stored === "object" && !Array.isArray(stored)) {
        return stored;
      }
    } catch (error) {
      // unreadable or corrupt: he starts again, nothing is lost that was readable
    }
    return {};
  }

  // data: the page's embedded JSON {run, build, pairSame, pictures: [{id, questions: [{id, kind, choices, sig}]}]}.
  // A question's `sig` says what it asks (verdict_page.py); an answer is kept with the sig it was given to.
  // storage: getItem/setItem (window.localStorage). now: a clock, for the tests only.
  function create(data, storage, now) {
    var clock = now || function () { return new Date(); };
    var key = "sunroom-verdicts:" + data.run;
    var pairSame = data.pairSame === true;   // anything but the boolean true is the eye page's pair: left or right
    var questions = Object.create(null);   // no prototype: "constructor" or "__proto__" is no question
    data.pictures.forEach(function (picture) {
      picture.questions.forEach(function (question) { questions[question.id] = question; });
    });

    var stored = read(storage, key);
    var given = Object.create(null);
    var dropped = 0;
    var kept = stored.answers !== null && typeof stored.answers === "object" && !Array.isArray(stored.answers) ? stored.answers : {};
    Object.keys(kept).forEach(function (id) {
      // A rebuild keeps an answer while its question is on the page, still offers the choice and still asks the same
      // thing (equal sig, so a reworded question or a moved box starts unanswered); the rest is dropped.
      var question = questions[id];
      if (question && isEntry(kept[id]) && offered(question, pairSame).indexOf(kept[id].choice) >= 0 && kept[id].sig === question.sig) {
        given[id] = { choice: kept[id].choice, words: typeof kept[id].words === "string" ? kept[id].words : "", at: kept[id].at, sig: question.sig };
      } else {
        dropped += 1;
      }
    });

    var last = data.pictures.length - 1;
    var current = 0;

    function clamp(index) {
      var whole = Math.trunc(Number(index));
      return isNaN(whole) ? 0 : Math.max(0, Math.min(last < 0 ? 0 : last, whole));
    }
    current = clamp(stored.picture);

    var state = { dropped: dropped, saveFailed: false };

    function save() {
      try {
        storage.setItem(key, JSON.stringify({ answers: given, picture: current }));
        state.saveFailed = false;
      } catch (error) {
        state.saveFailed = true;   // the page says so; the download still holds every answer
      }
    }

    state.answer = function (questionId, choice, words) {
      var question = questions[questionId];
      if (!question) {
        throw new Error("unknown question " + questionId);
      }
      if (offered(question, pairSame).indexOf(choice) < 0) {
        throw new Error("question " + questionId + " does not offer " + choice);
      }
      given[questionId] = { choice: choice, words: words === undefined || words === null ? "" : String(words), at: clock().toISOString(), sig: question.sig };
      save();
    };

    state.answers = function () {
      var copy = {};
      Object.keys(given).forEach(function (id) {
        copy[id] = { choice: given[id].choice, words: given[id].words, at: given[id].at };
      });
      return copy;
    };

    state.picture = function () { return current; };
    state.go = function (index) { current = clamp(index); save(); return current; };
    state.next = function () { return state.go(current + 1); };
    state.prev = function () { return state.go(current - 1); };

    state.done = function (pictureIndex) {
      var picture = data.pictures[pictureIndex];
      return !!picture && picture.questions.every(function (question) { return given[question.id] !== undefined; });
    };

    state.payload = function () {
      return { run: data.run, build: data.build, answers: state.answers() };
    };

    return state;
  }

  // The download's name: ASCII only, so it opens from any folder and any shell.
  function fileName(run) {
    return "answers-" + String(run).replace(/[^A-Za-z0-9._-]/gu, "_") + ".json";
  }

  globalThis.VerdictState = { create: create, fileName: fileName };
})();
