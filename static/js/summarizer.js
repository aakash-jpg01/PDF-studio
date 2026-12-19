/* ==========================================================================
   Phase 1 — Summarizer, Page/Chapter Breakdown, Keywords, Translate & Chat
   ========================================================================== */

window.SummarizerModule = {
  length: "medium",
  style: "bullets",
  pageMode: "page",
  isSendingChat: false,

  switchTab(tabName) {
    document.querySelectorAll("[data-studio-tab]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.studioTab === tabName);
    });
    ["summary", "pages", "keywords", "chat"].forEach((t) => {
      const panel = document.getElementById(`studio-tab-${t}`);
      if (panel) panel.classList.toggle("hidden", t !== tabName);
    });
    window.PDFStudio.refreshIcons();
  },

  resetForNewDoc() {
    document.getElementById("summaryResultCard")?.classList.add("hidden");
    document.getElementById("translatedCard")?.classList.add("hidden");
    document.getElementById("summaryTextOutput").textContent = "";
    document.getElementById("translatedTextOutput").textContent = "";
    window.PDFStudio.showError("summaryError", "");
    window.PDFStudio.showError("pageSummaryError", "");
    window.PDFStudio.showError("keywordsError", "");

    document.getElementById("pageSummaryOutput").innerHTML = `
      <div class="empty-state">
        <i data-lucide="book-open" width="38" height="38"></i>
        <h3>Page &amp; Chapter Breakdown</h3>
        <p>Click "Generate Breakdown" to get concise summaries for each page or logical chapter.</p>
      </div>`;

    document.getElementById("keywordsOutput").innerHTML = `
      <div class="empty-state">
        <i data-lucide="tags" width="38" height="38"></i>
        <h3>Discover Key Terms</h3>
        <p>Automatically pull important vocabulary, definitions, and document headings.</p>
      </div>`;

    document.getElementById("chatMessages").innerHTML = `
      <div class="chat-bubble assistant">
        Hi! Ask me anything about your uploaded PDF. I'll answer strictly from its content and show the exact page numbers.
      </div>`;
    window.PDFStudio.refreshIcons();
  },

  async generateSummary() {
    const app = window.PDFStudio;
    if (!app.state.docId) return;

    const btn = document.getElementById("generateSummaryBtn");
    const lang = document.getElementById("summaryLangSelect").value;
    const progress = app.createProgressController("summary");
    app.showError("summaryError", "");

    btn.disabled = true;
    progress.start("Reading document & generating summary...", 88);

    try {
      const resp = await fetch("/api/summarize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          doc_id: app.state.docId,
          length: this.length,
          style: this.style,
          language: lang,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || "Summarization failed.");

      app.state.summary = data.summary;
      app.state.translatedText = "";
      document.getElementById("summaryTextOutput").textContent = data.summary;
      document.getElementById("translatedCard").classList.add("hidden");

      const chunkBadge = document.getElementById("chunkBadge");
      if (data.chunks_processed > 1) {
        chunkBadge.textContent = `Chunked (${data.chunks_processed} parts)`;
        chunkBadge.classList.remove("hidden");
      } else {
        chunkBadge.classList.add("hidden");
      }

      document.getElementById("summaryResultCard").classList.remove("hidden");
      progress.finish("Summary ready!");
      app.toast("Summary generated!", "success");
    } catch (err) {
      progress.hide();
      app.showError("summaryError", err.message);
      app.toast(err.message, "error");
    } finally {
      btn.disabled = false;
    }
  },

  async translateSummary() {
    const app = window.PDFStudio;
    const sourceText = app.state.summary || document.getElementById("summaryTextOutput").textContent;
    if (!sourceText.trim()) {
      app.toast("Generate a summary first before translating.", "error");
      return;
    }

    const langSelect = document.getElementById("translateLangSelect");
    const targetLang = langSelect.value;
    const targetLabel = langSelect.options[langSelect.selectedIndex].text;
    const btn = document.getElementById("translateBtn");

    btn.disabled = true;
    btn.textContent = "Translating...";

    try {
      const resp = await fetch("/api/translate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          doc_id: app.state.docId,
          text: sourceText,
          language: targetLang,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || "Translation failed.");

      app.state.translatedText = data.translated_text;
      document.getElementById("translatedLabel").textContent = `Translated into ${targetLabel}`;
      document.getElementById("translatedTextOutput").textContent = data.translated_text;
      document.getElementById("translatedCard").classList.remove("hidden");
      app.toast(`Translated to ${targetLabel}!`, "success");
    } catch (err) {
      app.toast(err.message, "error");
    } finally {
      btn.disabled = false;
      btn.textContent = "Translate";
    }
  },

  async exportSummary(format, textOverride = null) {
    const app = window.PDFStudio;
    const text = textOverride || app.state.summary;
    if (!text) {
      app.toast("No summary available to export yet.", "error");
      return;
    }

    try {
      const resp = await fetch("/api/export/summary", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          doc_id: app.state.docId,
          format,
          text,
          title: textOverride ? `Translated Summary - ${app.state.filename}` : `Summary - ${app.state.filename}`,
        }),
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw new Error(err.error || "Export failed.");
      }
      const blob = await resp.blob();
      const base = (app.state.filename || "summary").replace(/\.pdf$/i, "");
      const ext = format === "docx" ? "docx" : format === "txt" ? "txt" : "pdf";
      app.downloadBlob(blob, `${base}_summary.${ext}`);
      app.toast(`Downloaded ${ext.toUpperCase()} summary!`, "success");
    } catch (err) {
      app.toast(err.message, "error");
    }
  },

  async generatePageSummary() {
    const app = window.PDFStudio;
    if (!app.state.docId) return;

    const btn = document.getElementById("generatePageSummaryBtn");
    const lang = document.getElementById("summaryLangSelect").value;
    const progress = app.createProgressController("pageSummary");
    app.showError("pageSummaryError", "");
    btn.disabled = true;
    progress.start(`Building ${this.pageMode}-wise summary...`, 86);

    try {
      const resp = await fetch("/api/page-summary", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          doc_id: app.state.docId,
          mode: this.pageMode,
          language: lang,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || "Breakdown failed.");

      const container = document.getElementById("pageSummaryOutput");
      container.innerHTML = "";
      (data.sections || []).forEach((sec) => {
        const item = document.createElement("div");
        item.className = "section-item";
        const head = document.createElement("div");
        head.className = "section-item-head";

        const badge = document.createElement("span");
        badge.className = "badge";
        badge.textContent = sec.pages || sec.label;

        const title = document.createElement("h4");
        title.textContent = sec.title || sec.label;

        const body = document.createElement("p");
        body.textContent = sec.summary;

        head.append(badge, title);
        item.append(head, body);
        container.appendChild(item);
      });

      progress.finish("Breakdown complete!");
    } catch (err) {
      progress.hide();
      app.showError("pageSummaryError", err.message);
    } finally {
      btn.disabled = false;
    }
  },

  async extractKeywords() {
    const app = window.PDFStudio;
    if (!app.state.docId) return;

    const btn = document.getElementById("extractKeywordsBtn");
    const lang = document.getElementById("summaryLangSelect").value;
    const progress = app.createProgressController("keywords");
    app.showError("keywordsError", "");
    btn.disabled = true;
    progress.start("Extracting keywords & headings...", 86);

    try {
      const resp = await fetch("/api/keywords", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ doc_id: app.state.docId, language: lang }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || "Extraction failed.");

      const out = document.getElementById("keywordsOutput");
      out.innerHTML = "";
      const grid = document.createElement("div");
      grid.className = "split-two";

      // Keywords column
      const kwCol = document.createElement("div");
      const kwHead = document.createElement("h4");
      kwHead.style.marginBottom = "12px";
      kwHead.textContent = `Important Keywords (${(data.keywords || []).length})`;
      const kwList = document.createElement("div");
      kwList.className = "keyword-grid";
      (data.keywords || []).forEach((kw) => {
        const card = document.createElement("div");
        card.className = "keyword-card";
        const strong = document.createElement("strong");
        strong.textContent = kw.term || "";
        const span = document.createElement("span");
        span.textContent = kw.meaning || "";
        card.append(strong, span);
        kwList.appendChild(card);
      });
      kwCol.append(kwHead, kwList);

      // Headings column
      const hdCol = document.createElement("div");
      const hdHead = document.createElement("h4");
      hdHead.style.marginBottom = "12px";
      hdHead.textContent = `Document Headings (${(data.headings || []).length})`;
      const hdList = document.createElement("div");
      hdList.className = "heading-list";
      (data.headings || []).forEach((hd) => {
        const row = document.createElement("div");
        row.className = "heading-row";
        const t = document.createElement("span");
        t.textContent = hd.title || "";
        const p = document.createElement("span");
        p.className = "badge";
        p.textContent = hd.page || "—";
        row.append(t, p);
        hdList.appendChild(row);
      });
      hdCol.append(hdHead, hdList);

      grid.append(kwCol, hdCol);
      out.appendChild(grid);
      progress.finish("Extraction complete!");
    } catch (err) {
      progress.hide();
      app.showError("keywordsError", err.message);
    } finally {
      btn.disabled = false;
    }
  },

  appendChatBubble(role, text, pages = []) {
    const box = document.getElementById("chatMessages");
    const bubble = document.createElement("div");
    bubble.className = `chat-bubble ${role}`;
    bubble.textContent = text;

    if (role === "assistant" && pages && pages.length) {
      const cites = document.createElement("div");
      cites.className = "chat-citations";
      pages.forEach((p) => {
        const badge = document.createElement("span");
        badge.className = "badge";
        badge.textContent = `Page ${p}`;
        cites.appendChild(badge);
      });
      bubble.appendChild(cites);
    }

    box.appendChild(bubble);
    box.scrollTop = box.scrollHeight;
    return bubble;
  },

  async sendChat(questionText) {
    const app = window.PDFStudio;
    if (!app.state.docId || this.isSendingChat) return;
    const question = (questionText || "").trim();
    if (!question) return;

    this.isSendingChat = true;
    const input = document.getElementById("chatInput");
    const sendBtn = document.getElementById("chatSendBtn");
    input.value = "";
    sendBtn.disabled = true;

    this.appendChatBubble("user", question);
    const thinking = this.appendChatBubble("assistant", "Searching your PDF...");

    try {
      const resp = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ doc_id: app.state.docId, question }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || "Chat failed.");

      thinking.remove();
      this.appendChatBubble("assistant", data.answer, data.pages || []);
    } catch (err) {
      thinking.textContent = `Error: ${err.message}`;
    } finally {
      this.isSendingChat = false;
      sendBtn.disabled = false;
      input.focus();
    }
  },

  init() {
    // Tabs
    document.querySelectorAll("[data-studio-tab]").forEach((btn) => {
      btn.addEventListener("click", () => this.switchTab(btn.dataset.studioTab));
    });

    // Pills: length / style / page mode
    document.querySelectorAll("#lengthPills .pill-option").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#lengthPills .pill-option").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        this.length = btn.dataset.length;
      });
    });

    document.querySelectorAll("#stylePills .pill-option").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#stylePills .pill-option").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        this.style = btn.dataset.style;
      });
    });

    document.querySelectorAll("#pageModePills .pill-option").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#pageModePills .pill-option").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        this.pageMode = btn.dataset.pagemode;
      });
    });

    // Actions
    document.getElementById("generateSummaryBtn")?.addEventListener("click", () => this.generateSummary());
    document.getElementById("copySummaryBtn")?.addEventListener("click", () =>
      window.PDFStudio.copyText(window.PDFStudio.state.summary, "Summary copied!")
    );
    document.querySelectorAll("[data-export-summary]").forEach((btn) => {
      btn.addEventListener("click", () => this.exportSummary(btn.dataset.exportSummary));
    });

    document.getElementById("translateBtn")?.addEventListener("click", () => this.translateSummary());
    document.getElementById("copyTranslationBtn")?.addEventListener("click", () =>
      window.PDFStudio.copyText(window.PDFStudio.state.translatedText, "Translation copied!")
    );
    document.getElementById("exportTranslationPdfBtn")?.addEventListener("click", () =>
      this.exportSummary("pdf", window.PDFStudio.state.translatedText)
    );

    document.getElementById("generatePageSummaryBtn")?.addEventListener("click", () => this.generatePageSummary());
    document.getElementById("extractKeywordsBtn")?.addEventListener("click", () => this.extractKeywords());

    // Chat
    document.getElementById("chatForm")?.addEventListener("submit", (e) => {
      e.preventDefault();
      this.sendChat(document.getElementById("chatInput").value);
    });
    document.querySelectorAll("#chatSuggestions [data-ask]").forEach((btn) => {
      btn.addEventListener("click", () => this.sendChat(btn.dataset.ask));
    });
  },
};

document.addEventListener("DOMContentLoaded", () => window.SummarizerModule.init());
