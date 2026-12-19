/* ==========================================================================
   PDF Studio — Core App Shell (Theme, Navigation, Upload, Toasts, Progress)
   ========================================================================== */

window.PDFStudio = {
  state: {
    docId: null,
    filename: "",
    pageCount: 0,
    wordCount: 0,
    fileSizeBytes: 0,
    isScanned: false,
    usedOcr: false,
    pages: [],
    chatHistory: [],
    summary: "",
    translatedText: "",
    quiz: [],
    currentView: "home",
  },

  buildDocContext() {
    if (!this.state.pages || !this.state.pages.length) return null;
    return {
      filename: this.state.filename,
      pages: this.state.pages,
      used_ocr: this.state.usedOcr,
      file_size_bytes: this.state.fileSizeBytes,
      summary: this.state.summary,
      chat_history: this.state.chatHistory.slice(-10),
    };
  },

  async apiPostJson(url, body) {
    let resp = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    // Serverless resilience (e.g. Vercel): if instance lost in-memory session, retry once with doc_context
    if (resp.status === 404 && this.state.pages && this.state.pages.length) {
      resp = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...body, doc_context: this.buildDocContext() }),
      });
    }
    return resp;
  },

  refreshIcons() {
    if (window.lucide && typeof window.lucide.createIcons === "function") {
      window.lucide.createIcons();
    }
  },

  toast(message, type = "info") {
    const container = document.getElementById("toastContainer");
    if (!container) return;
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transform = "translateY(8px)";
      el.style.transition = "opacity 0.2s ease, transform 0.2s ease";
      setTimeout(() => el.remove(), 220);
    }, 3400);
  },

  formatBytes(bytes) {
    if (!bytes || bytes <= 0) return "0 B";
    const units = ["B", "KB", "MB", "GB"];
    const i = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
    return `${(bytes / Math.pow(1024, i)).toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
  },

  async copyText(text, successMsg = "Copied to clipboard!") {
    if (!text || !text.trim()) {
      this.toast("Nothing to copy yet.", "error");
      return;
    }
    try {
      await navigator.clipboard.writeText(text);
      this.toast(successMsg, "success");
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand("copy");
        this.toast(successMsg, "success");
      } catch {
        this.toast("Could not copy automatically. Please copy manually.", "error");
      }
      ta.remove();
    }
  },

  downloadBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  },

  createProgressController(prefix) {
    const card = document.getElementById(`${prefix}Progress`);
    const label = document.getElementById(`${prefix}ProgressLabel`);
    const pct = document.getElementById(`${prefix}ProgressPct`);
    const fill = document.getElementById(`${prefix}ProgressFill`);
    let timer = null;
    let current = 0;

    return {
      start(text = "Processing...", target = 88) {
        if (!card) return;
        clearInterval(timer);
        current = 8;
        card.classList.remove("hidden");
        if (label) label.textContent = text;
        if (pct) pct.textContent = `${current}%`;
        if (fill) fill.style.width = `${current}%`;

        timer = setInterval(() => {
          if (current < target) {
            current = Math.min(target, current + Math.max(1, Math.round((target - current) * 0.14)));
            if (pct) pct.textContent = `${current}%`;
            if (fill) fill.style.width = `${current}%`;
          }
        }, 420);
      },
      finish(text = "Done!") {
        clearInterval(timer);
        if (!card) return;
        if (label) label.textContent = text;
        if (pct) pct.textContent = "100%";
        if (fill) fill.style.width = "100%";
        setTimeout(() => card.classList.add("hidden"), 450);
      },
      hide() {
        clearInterval(timer);
        if (card) card.classList.add("hidden");
      },
    };
  },

  showError(elId, msg) {
    const el = document.getElementById(elId);
    if (!el) return;
    if (!msg) {
      el.classList.add("hidden");
      el.textContent = "";
      return;
    }
    el.textContent = msg;
    el.classList.remove("hidden");
  },

  bindDropzone(zoneEl, inputEl, onFiles) {
    if (!zoneEl || !inputEl) return;

    zoneEl.addEventListener("click", (e) => {
      if (e.target.closest("button") && e.target !== zoneEl) return;
      inputEl.click();
    });

    zoneEl.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        inputEl.click();
      }
    });

    inputEl.addEventListener("change", () => {
      if (inputEl.files && inputEl.files.length) {
        onFiles(Array.from(inputEl.files));
        inputEl.value = "";
      }
    });

    ["dragenter", "dragover"].forEach((ev) => {
      zoneEl.addEventListener(ev, (e) => {
        e.preventDefault();
        e.stopPropagation();
        zoneEl.classList.add("dragover");
      });
    });

    ["dragleave", "drop"].forEach((ev) => {
      zoneEl.addEventListener(ev, (e) => {
        e.preventDefault();
        e.stopPropagation();
        zoneEl.classList.remove("dragover");
      });
    });

    zoneEl.addEventListener("drop", (e) => {
      const files = e.dataTransfer?.files ? Array.from(e.dataTransfer.files) : [];
      if (files.length) onFiles(files);
    });
  },

  switchView(viewName) {
    this.state.currentView = viewName;
    document.querySelectorAll(".view-section").forEach((s) => s.classList.add("hidden"));
    const target = document.getElementById(`view-${viewName}`);
    if (target) target.classList.remove("hidden");

    document.querySelectorAll(".nav-link").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.nav === viewName);
    });

    this.updateDocBar();
    window.scrollTo({ top: 0, behavior: "smooth" });
    this.refreshIcons();
  },

  updateDocBar() {
    const bar = document.getElementById("activeDocBar");
    const showBar = Boolean(this.state.docId) && (this.state.currentView === "studio" || this.state.currentView === "quiz");
    if (bar) bar.classList.toggle("hidden", !showBar);

    const studioEmpty = document.getElementById("studioEmptyUpload");
    const studioWork = document.getElementById("studioWorkspace");
    if (studioEmpty && studioWork) {
      studioEmpty.classList.toggle("hidden", Boolean(this.state.docId));
      studioWork.classList.toggle("hidden", !this.state.docId);
    }

    const quizEmpty = document.getElementById("quizEmptyUpload");
    const quizWork = document.getElementById("quizWorkspace");
    if (quizEmpty && quizWork) {
      quizEmpty.classList.toggle("hidden", Boolean(this.state.docId));
      quizWork.classList.toggle("hidden", !this.state.docId);
    }

    if (this.state.docId) {
      document.getElementById("docName").textContent = this.state.filename;
      document.getElementById("docPages").textContent = `${this.state.pageCount} page${this.state.pageCount === 1 ? "" : "s"}`;
      document.getElementById("docWords").textContent = `${this.state.wordCount.toLocaleString()} words`;
      document.getElementById("docSize").textContent = this.formatBytes(this.state.fileSizeBytes);
      document.getElementById("docOcrBadge").classList.toggle("hidden", !this.state.usedOcr);
    }
  },

  async uploadDocument(file, navigateTo = "studio", studioTab = "summary") {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      this.showError("heroError", "Invalid file type. Please upload a PDF (.pdf) file.");
      this.toast("Only PDF (.pdf) files are accepted.", "error");
      return;
    }

    this.showError("heroError", "");
    const progress = this.createProgressController("hero");
    if (this.state.currentView !== "home") {
      this.toast(`Processing ${file.name}...`, "info");
    }
    progress.start("Extracting PDF text (auto-OCR if scanned)...", 86);

    const formData = new FormData();
    formData.append("pdf", file);
    formData.append("auto_ocr", "true");

    try {
      const resp = await fetch("/api/upload", { method: "POST", body: formData });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || "Upload failed.");

      this.state.docId = data.doc_id;
      this.state.filename = data.filename;
      this.state.pageCount = data.page_count;
      this.state.wordCount = data.word_count;
      this.state.fileSizeBytes = data.file_size_bytes;
      this.state.isScanned = data.is_scanned;
      this.state.usedOcr = data.used_ocr;
      this.state.pages = Array.isArray(data.pages) ? data.pages : [];
      this.state.chatHistory = [];
      this.state.summary = "";
      this.state.translatedText = "";
      this.state.quiz = [];

      progress.finish("PDF ready! Original file deleted.");

      // Reset downstream views cleanly
      window.SummarizerModule?.resetForNewDoc();
      window.QuizModule?.resetForNewDoc(data.page_count);

      this.switchView(navigateTo);
      if (navigateTo === "studio" && studioTab) {
        window.SummarizerModule?.switchTab(studioTab);
      }

      const ocrNote = data.used_ocr ? " (OCR applied to scanned pages)" : "";
      this.toast(`Ready! ${data.page_count} page(s) loaded${ocrNote}.`, "success");
    } catch (err) {
      progress.hide();
      this.showError("heroError", err.message);
      this.toast(err.message, "error");
    }
  },

  async clearSession() {
    if (this.state.docId) {
      try {
        await fetch("/api/session/clear", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ doc_id: this.state.docId }),
        });
      } catch { /* ignore */ }
    }
    this.state.docId = null;
    this.state.filename = "";
    this.state.pageCount = 0;
    this.state.wordCount = 0;
    this.state.fileSizeBytes = 0;
    this.state.pages = [];
    this.state.chatHistory = [];
    this.state.summary = "";
    this.state.translatedText = "";
    this.state.quiz = [];
    this.updateDocBar();
    this.toast("Document cleared from memory.", "info");
  },

  initTheme() {
    const saved = localStorage.getItem("pdfstudio-theme");
    const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    const theme = saved || (prefersDark ? "dark" : "light");
    this.applyTheme(theme);

    document.getElementById("themeToggle")?.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme") || "light";
      this.applyTheme(current === "dark" ? "light" : "dark");
    });
  },

  applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("pdfstudio-theme", theme);
    const btn = document.getElementById("themeToggle");
    if (btn) {
      btn.innerHTML = theme === "dark"
        ? '<i data-lucide="sun" width="18" height="18"></i>'
        : '<i data-lucide="moon" width="18" height="18"></i>';
      this.refreshIcons();
    }
  },

  init() {
    this.initTheme();
    this.refreshIcons();

    // Top nav clicks
    document.querySelectorAll("[data-nav]").forEach((btn) => {
      btn.addEventListener("click", () => this.switchView(btn.dataset.nav));
    });

    // Home tool cards
    document.querySelectorAll("[data-open-tool]").forEach((card) => {
      card.addEventListener("click", () => {
        const id = card.dataset.openTool;
        if (id === "summarizer") {
          this.switchView("studio");
          window.SummarizerModule?.switchTab("summary");
        } else if (id === "chat") {
          this.switchView("studio");
          window.SummarizerModule?.switchTab("chat");
        } else if (id === "quiz") {
          this.switchView("quiz");
        } else {
          this.switchView("tools");
          window.ToolsModule?.switchTool(id);
        }
      });
    });

    // Hero, Studio, Quiz dropzones
    this.bindDropzone(
      document.getElementById("heroDropzone"),
      document.getElementById("heroFileInput"),
      (files) => this.uploadDocument(files[0], "studio", "summary")
    );
    this.bindDropzone(
      document.getElementById("studioDropzone"),
      document.getElementById("studioFileInput"),
      (files) => this.uploadDocument(files[0], "studio", "summary")
    );
    this.bindDropzone(
      document.getElementById("quizDropzone"),
      document.getElementById("quizFileInput"),
      (files) => this.uploadDocument(files[0], "quiz")
    );

    // Active doc bar actions
    document.getElementById("replacePdfBtn")?.addEventListener("click", () => {
      document.getElementById("heroFileInput")?.click();
    });
    document.getElementById("clearSessionBtn")?.addEventListener("click", () => this.clearSession());
  },
};

document.addEventListener("DOMContentLoaded", () => window.PDFStudio.init());
