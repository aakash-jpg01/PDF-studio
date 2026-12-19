/* ==========================================================================
   Phase 2 — PDF Quiz & Flashcards Module
   Strictly grounded questions | Timer | Weak Topics | Retry Wrong | Exports
   ========================================================================== */

window.QuizModule = {
  count: 10,
  difficulty: "medium",
  allQuestions: [],
  activeQuestions: [],
  currentIndex: 0,
  answeredCurrent: false,
  results: [], // { question, userAnswer, isCorrect }
  timerInterval: null,
  timerSeconds: 0,
  fcIndex: 0,
  fcDeck: [],

  resetForNewDoc(pageCount = 1) {
    this.stopTimer();
    this.allQuestions = [];
    this.activeQuestions = [];
    this.results = [];
    document.getElementById("quizPageStart").value = 1;
    document.getElementById("quizPageStart").max = pageCount;
    document.getElementById("quizPageEnd").value = pageCount;
    document.getElementById("quizPageEnd").max = pageCount;
    document.getElementById("quizSetupCard").classList.remove("hidden");
    document.getElementById("quizActiveArea").classList.add("hidden");
    window.PDFStudio.showError("quizError", "");
  },

  stopTimer() {
    if (this.timerInterval) {
      clearInterval(this.timerInterval);
      this.timerInterval = null;
    }
  },

  startTimer() {
    this.stopTimer();
    const setting = parseInt(document.getElementById("quizTimerSelect").value || "0", 10);
    const pill = document.getElementById("quizTimerPill");
    const text = document.getElementById("quizTimerText");
    if (!setting || setting <= 0) {
      pill.classList.add("hidden");
      return;
    }

    this.timerSeconds = setting;
    pill.classList.remove("hidden", "urgent");
    text.textContent = `${this.timerSeconds}s`;

    this.timerInterval = setInterval(() => {
      this.timerSeconds -= 1;
      text.textContent = `${Math.max(this.timerSeconds, 0)}s`;
      if (this.timerSeconds <= 7) pill.classList.add("urgent");
      if (this.timerSeconds <= 0) {
        this.stopTimer();
        if (!this.answeredCurrent) {
          this.handleAnswer("(Time ran out)", true);
        }
      }
    }, 1000);
  },

  async generateQuiz() {
    const app = window.PDFStudio;
    if (!app.state.docId) return;

    const btn = document.getElementById("generateQuizBtn");
    const progress = app.createProgressController("quiz");
    app.showError("quizError", "");

    const startPage = parseInt(document.getElementById("quizPageStart").value || "1", 10);
    const endPage = parseInt(document.getElementById("quizPageEnd").value || app.state.pageCount, 10);
    const questionType = document.getElementById("quizTypeSelect").value;

    if (startPage < 1 || endPage < startPage || endPage > app.state.pageCount) {
      app.showError("quizError", `Please choose a valid page range between 1 and ${app.state.pageCount}.`);
      return;
    }

    btn.disabled = true;
    progress.start("Generating PDF-grounded quiz questions...", 88);

    try {
      const resp = await fetch("/api/quiz/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          doc_id: app.state.docId,
          num_questions: this.count,
          difficulty: this.difficulty,
          question_type: questionType,
          start_page: startPage,
          end_page: endPage,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || "Quiz generation failed.");

      this.allQuestions = data.questions || [];
      app.state.quiz = this.allQuestions;
      progress.finish("Quiz ready!");

      document.getElementById("quizSetupCard").classList.add("hidden");
      document.getElementById("quizActiveArea").classList.remove("hidden");
      this.startQuizRun(this.allQuestions);
      this.fcDeck = [...this.allQuestions];
      this.fcIndex = 0;
      this.switchMode("quiz");
      app.toast(`${this.allQuestions.length} questions generated from your PDF!`, "success");
    } catch (err) {
      progress.hide();
      app.showError("quizError", err.message);
      app.toast(err.message, "error");
    } finally {
      btn.disabled = false;
    }
  },

  switchMode(mode) {
    const isQuiz = mode === "quiz";
    document.getElementById("modeQuizBtn").classList.toggle("active", isQuiz);
    document.getElementById("modeFlashcardBtn").classList.toggle("active", !isQuiz);

    if (isQuiz) {
      document.getElementById("flashcardPanel").classList.add("hidden");
      if (this.currentIndex >= this.activeQuestions.length && this.results.length > 0) {
        document.getElementById("quizResultsPanel").classList.remove("hidden");
        document.getElementById("quizPlayerPanel").classList.add("hidden");
      } else {
        document.getElementById("quizPlayerPanel").classList.remove("hidden");
        document.getElementById("quizResultsPanel").classList.add("hidden");
      }
    } else {
      this.stopTimer();
      document.getElementById("quizPlayerPanel").classList.add("hidden");
      document.getElementById("quizResultsPanel").classList.add("hidden");
      document.getElementById("flashcardPanel").classList.remove("hidden");
      this.renderFlashcard();
    }
  },

  startQuizRun(questions) {
    this.activeQuestions = [...questions];
    this.currentIndex = 0;
    this.results = [];
    document.getElementById("quizResultsPanel").classList.add("hidden");
    document.getElementById("quizPlayerPanel").classList.remove("hidden");
    this.renderQuestion();
  },

  renderQuestion() {
    this.answeredCurrent = false;
    const q = this.activeQuestions[this.currentIndex];
    if (!q) return this.showResults();

    const total = this.activeQuestions.length;
    document.getElementById("quizCounter").textContent = `Question ${this.currentIndex + 1} of ${total}`;

    const typeLabels = {
      mcq: "MCQ",
      true_false: "True / False",
      short_answer: "Short Answer",
      fill_blank: "Fill in the Blank",
    };
    document.getElementById("quizTypeBadge").textContent = typeLabels[q.type] || "Question";
    document.getElementById("quizTopicBadge").textContent = q.topic || "General";
    document.getElementById("quizPlayerProgress").style.width = `${Math.round((this.currentIndex / total) * 100)}%`;

    document.getElementById("quizQuestionText").textContent = q.question;
    document.getElementById("quizFeedbackBox").classList.add("hidden");
    document.getElementById("nextQuestionBtn").classList.add("hidden");

    const optContainer = document.getElementById("quizOptionsContainer");
    const textContainer = document.getElementById("quizTextAnswerContainer");
    const textInput = document.getElementById("quizTextInput");
    optContainer.innerHTML = "";

    if (q.options && q.options.length > 0) {
      optContainer.classList.remove("hidden");
      textContainer.classList.add("hidden");
      const letters = "ABCD";
      q.options.forEach((opt, idx) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "quiz-option";
        btn.dataset.option = opt;

        const key = document.createElement("span");
        key.className = "opt-key";
        key.textContent = letters[idx] || String(idx + 1);

        const label = document.createElement("span");
        label.textContent = opt;

        btn.append(key, label);
        btn.addEventListener("click", () => this.handleAnswer(opt));
        optContainer.appendChild(btn);
      });
    } else {
      optContainer.classList.add("hidden");
      textContainer.classList.remove("hidden");
      textInput.value = "";
      textInput.disabled = false;
      document.getElementById("submitTextAnswerBtn").disabled = false;
      setTimeout(() => textInput.focus(), 80);
    }

    this.startTimer();
  },

  evaluateTextAnswer(userAns, expectedAns, type) {
    const clean = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9\s]/g, "").trim();
    const u = clean(userAns);
    const e = clean(expectedAns);
    if (!u) return false;
    if (u === e) return true;
    if (type === "fill_blank") {
      return e.includes(u) && u.length >= Math.min(3, e.length);
    }
    // For short answer, check keyword overlap ratio
    const eWords = e.split(/\s+/).filter((w) => w.length > 2);
    if (!eWords.length) return u === e;
    const hits = eWords.filter((w) => u.includes(w)).length;
    return hits / eWords.length >= 0.55;
  },

  handleAnswer(userAnswer, timedOut = false) {
    if (this.answeredCurrent) return;
    this.answeredCurrent = true;
    this.stopTimer();

    const q = this.activeQuestions[this.currentIndex];
    let isCorrect = false;
    if (!timedOut) {
      if (q.options && q.options.length > 0) {
        isCorrect = userAnswer.trim().toLowerCase() === q.answer.trim().toLowerCase();
      } else {
        isCorrect = this.evaluateTextAnswer(userAnswer, q.answer, q.type);
      }
    }

    this.results.push({ question: q, userAnswer, isCorrect });

    // Highlight options
    if (q.options && q.options.length > 0) {
      document.querySelectorAll("#quizOptionsContainer .quiz-option").forEach((btn) => {
        btn.disabled = true;
        const opt = btn.dataset.option;
        if (opt.trim().toLowerCase() === q.answer.trim().toLowerCase()) {
          btn.classList.add("correct");
        } else if (opt === userAnswer && !isCorrect) {
          btn.classList.add("wrong");
        }
      });
    } else {
      document.getElementById("quizTextInput").disabled = true;
      document.getElementById("submitTextAnswerBtn").disabled = true;
    }

    const fb = document.getElementById("quizFeedbackBox");
    fb.className = `feedback-box ${isCorrect ? "correct" : "wrong"}`;
    fb.innerHTML = "";

    const title = document.createElement("div");
    title.className = "feedback-title";
    const status = document.createElement("span");
    status.textContent = isCorrect
      ? "Correct!"
      : timedOut
        ? "Time's up!"
        : "Not quite right";
    const pageBadge = document.createElement("span");
    pageBadge.className = "badge";
    pageBadge.textContent = `Found on Page ${q.page}`;
    title.append(status, pageBadge);

    const ansLine = document.createElement("div");
    ansLine.style.marginBottom = "6px";
    ansLine.innerHTML = "<strong>Correct Answer: </strong>";
    const ansSpan = document.createElement("span");
    ansSpan.textContent = q.answer;
    ansLine.appendChild(ansSpan);

    const expl = document.createElement("div");
    expl.style.fontSize = "0.92rem";
    expl.style.color = "var(--text-secondary)";
    expl.textContent = q.explanation;

    fb.append(title, ansLine, expl);
    fb.classList.remove("hidden");

    const nextBtn = document.getElementById("nextQuestionBtn");
    nextBtn.textContent = this.currentIndex + 1 >= this.activeQuestions.length ? "View Results →" : "Next Question →";
    nextBtn.classList.remove("hidden");
  },

  nextQuestion() {
    this.currentIndex += 1;
    if (this.currentIndex >= this.activeQuestions.length) {
      this.showResults();
    } else {
      this.renderQuestion();
    }
  },

  showResults() {
    this.stopTimer();
    document.getElementById("quizPlayerProgress").style.width = "100%";
    document.getElementById("quizPlayerPanel").classList.add("hidden");
    document.getElementById("quizResultsPanel").classList.remove("hidden");

    const total = this.results.length;
    const correct = this.results.filter((r) => r.isCorrect).length;
    const wrong = total - correct;
    const pct = total ? Math.round((correct / total) * 100) : 0;

    document.getElementById("scoreRing").style.setProperty("--score-pct", String(pct));
    document.getElementById("scorePctText").textContent = `${pct}%`;
    document.getElementById("resCorrect").textContent = String(correct);
    document.getElementById("resWrong").textContent = String(wrong);
    document.getElementById("resPercent").textContent = `${pct}%`;

    const headline = pct >= 85 ? "Outstanding!" : pct >= 65 ? "Good job!" : "Keep practicing!";
    document.getElementById("resultHeadline").textContent = headline;

    // Weak topics aggregation
    const topicMisses = {};
    this.results.filter((r) => !r.isCorrect).forEach((r) => {
      const t = r.question.topic || "General";
      topicMisses[t] = (topicMisses[t] || 0) + 1;
    });

    const weakWrap = document.getElementById("weakTopicsWrap");
    const weakList = document.getElementById("weakTopicsList");
    const missedEntries = Object.entries(topicMisses).sort((a, b) => b[1] - a[1]);

    if (missedEntries.length > 0) {
      weakWrap.classList.remove("hidden");
      weakList.innerHTML = "";
      missedEntries.forEach(([topic, misses]) => {
        const badge = document.createElement("span");
        badge.className = "badge badge-warning";
        badge.textContent = `${topic} (${misses} missed)`;
        weakList.appendChild(badge);
      });
    } else {
      weakWrap.classList.add("hidden");
    }

    document.getElementById("retryWrongBtn").classList.toggle("hidden", wrong === 0);
    window.PDFStudio.refreshIcons();
  },

  renderFlashcard() {
    const q = this.fcDeck[this.fcIndex];
    if (!q) return;
    document.getElementById("flashcard").classList.remove("flipped");
    document.getElementById("flashcardCounter").textContent = `Card ${this.fcIndex + 1} of ${this.fcDeck.length}`;
    document.getElementById("flashcardPageBadge").textContent = `Page ${q.page}`;
    document.getElementById("fcQuestion").textContent = q.question;
    document.getElementById("fcAnswer").textContent = q.answer;
    document.getElementById("fcExplanation").textContent = q.explanation;
  },

  async exportQuiz(spec) {
    const app = window.PDFStudio;
    if (!this.allQuestions.length) {
      app.toast("Generate a quiz first.", "error");
      return;
    }
    const format = spec.startsWith("docx") ? "docx" : "pdf";
    const includeAnswers = spec.endsWith("-ans");

    try {
      const resp = await fetch("/api/quiz/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          doc_id: app.state.docId,
          format,
          include_answers: includeAnswers,
          questions: this.allQuestions,
        }),
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw new Error(err.error || "Quiz export failed.");
      }
      const blob = await resp.blob();
      const base = (app.state.filename || "quiz").replace(/\.pdf$/i, "");
      const suffix = includeAnswers ? "with_answers" : "questions_only";
      app.downloadBlob(blob, `${base}_quiz_${suffix}.${format}`);
      app.toast(`Downloaded quiz (${format.toUpperCase()})!`, "success");
    } catch (err) {
      app.toast(err.message, "error");
    }
  },

  init() {
    document.querySelectorAll("#quizCountPills .pill-option").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#quizCountPills .pill-option").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        this.count = parseInt(btn.dataset.qcount, 10);
      });
    });

    document.querySelectorAll("#quizDiffPills .pill-option").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#quizDiffPills .pill-option").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        this.difficulty = btn.dataset.qdiff;
      });
    });

    document.getElementById("generateQuizBtn")?.addEventListener("click", () => this.generateQuiz());
    document.getElementById("modeQuizBtn")?.addEventListener("click", () => this.switchMode("quiz"));
    document.getElementById("modeFlashcardBtn")?.addEventListener("click", () => this.switchMode("flashcards"));

    document.getElementById("submitTextAnswerBtn")?.addEventListener("click", () => {
      this.handleAnswer(document.getElementById("quizTextInput").value);
    });
    document.getElementById("quizTextInput")?.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        if (!this.answeredCurrent) this.handleAnswer(e.target.value);
        else this.nextQuestion();
      }
    });

    document.getElementById("nextQuestionBtn")?.addEventListener("click", () => this.nextQuestion());
    document.getElementById("retryQuizBtn")?.addEventListener("click", () => this.startQuizRun(this.allQuestions));
    document.getElementById("retryWrongBtn")?.addEventListener("click", () => {
      const wrongQs = this.results.filter((r) => !r.isCorrect).map((r) => r.question);
      if (wrongQs.length) this.startQuizRun(wrongQs);
    });
    document.getElementById("newQuizResetBtn")?.addEventListener("click", () => {
      this.stopTimer();
      document.getElementById("quizSetupCard").classList.remove("hidden");
      document.getElementById("quizActiveArea").classList.add("hidden");
    });
    document.getElementById("generateNewQuizBtn")?.addEventListener("click", () => {
      this.stopTimer();
      document.getElementById("quizSetupCard").classList.remove("hidden");
      document.getElementById("quizActiveArea").classList.add("hidden");
    });

    // Flashcards
    const fcEl = document.getElementById("flashcard");
    const toggleFlip = () => fcEl.classList.toggle("flipped");
    fcEl?.addEventListener("click", toggleFlip);
    fcEl?.addEventListener("keydown", (e) => {
      if (e.key === " " || e.key === "Enter") {
        e.preventDefault();
        toggleFlip();
      }
    });
    document.getElementById("fcFlipBtn")?.addEventListener("click", toggleFlip);
    document.getElementById("fcPrevBtn")?.addEventListener("click", () => {
      if (!this.fcDeck.length) return;
      this.fcIndex = (this.fcIndex - 1 + this.fcDeck.length) % this.fcDeck.length;
      this.renderFlashcard();
    });
    document.getElementById("fcNextBtn")?.addEventListener("click", () => {
      if (!this.fcDeck.length) return;
      this.fcIndex = (this.fcIndex + 1) % this.fcDeck.length;
      this.renderFlashcard();
    });
    document.getElementById("fcShuffleBtn")?.addEventListener("click", () => {
      this.fcDeck = [...this.fcDeck].sort(() => Math.random() - 0.5);
      this.fcIndex = 0;
      this.renderFlashcard();
      window.PDFStudio.toast("Flashcards shuffled!", "info");
    });

    // Quiz exports
    document.querySelectorAll("[data-export-quiz]").forEach((btn) => {
      btn.addEventListener("click", () => this.exportQuiz(btn.dataset.exportQuiz));
    });

    // Keyboard shortcuts (1-4 for MCQ options during active quiz)
    document.addEventListener("keydown", (e) => {
      if (window.PDFStudio.state.currentView !== "quiz") return;
      if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
      if (document.getElementById("quizPlayerPanel").classList.contains("hidden")) return;

      if (!this.answeredCurrent && ["1", "2", "3", "4"].includes(e.key)) {
        const idx = parseInt(e.key, 10) - 1;
        const buttons = document.querySelectorAll("#quizOptionsContainer .quiz-option");
        if (buttons[idx]) buttons[idx].click();
      } else if (this.answeredCurrent && e.key === "Enter") {
        this.nextQuestion();
      }
    });
  },
};

document.addEventListener("DOMContentLoaded", () => window.QuizModule.init());
