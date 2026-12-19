/* ==========================================================================
   Phase 3 — PDF Tools (Merge, Split, Compress, Rotate, Convert, OCR)
   ========================================================================== */

window.ToolsModule = {
  mergeFiles: [],
  splitFile: null,
  compressFile: null,
  compressLevel: "balanced",
  rotateFile: null,
  rotateAngle: 90,
  convertFile: null,
  ocrFile: null,
  ocrResultText: "",

  switchTool(toolId) {
    document.querySelectorAll("[data-pdf-tool]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.pdfTool === toolId);
    });
    ["merge", "split", "compress", "rotate", "convert", "ocr"].forEach((id) => {
      const panel = document.getElementById(`tool-panel-${id}`);
      if (panel) panel.classList.toggle("hidden", id !== toolId);
    });
    window.PDFStudio.showError("toolError", "");
    window.PDFStudio.refreshIcons();
  },

  renderMergeList() {
    const list = document.getElementById("mergeFileList");
    list.innerHTML = "";
    this.mergeFiles.forEach((file, idx) => {
      const row = document.createElement("div");
      row.className = "file-row";

      const name = document.createElement("div");
      name.className = "file-row-name";
      name.textContent = `${idx + 1}. ${file.name} (${window.PDFStudio.formatBytes(file.size)})`;

      const actions = document.createElement("div");
      actions.style.display = "flex";
      actions.style.gap = "6px";

      if (idx > 0) {
        const up = document.createElement("button");
        up.type = "button";
        up.className = "btn btn-secondary btn-sm";
        up.textContent = "↑";
        up.title = "Move up";
        up.addEventListener("click", () => {
          [this.mergeFiles[idx - 1], this.mergeFiles[idx]] = [this.mergeFiles[idx], this.mergeFiles[idx - 1]];
          this.renderMergeList();
        });
        actions.appendChild(up);
      }
      if (idx < this.mergeFiles.length - 1) {
        const down = document.createElement("button");
        down.type = "button";
        down.className = "btn btn-secondary btn-sm";
        down.textContent = "↓";
        down.title = "Move down";
        down.addEventListener("click", () => {
          [this.mergeFiles[idx + 1], this.mergeFiles[idx]] = [this.mergeFiles[idx], this.mergeFiles[idx + 1]];
          this.renderMergeList();
        });
        actions.appendChild(down);
      }
      const rm = document.createElement("button");
      rm.type = "button";
      rm.className = "btn btn-danger-ghost btn-sm";
      rm.textContent = "Remove";
      rm.addEventListener("click", () => {
        this.mergeFiles.splice(idx, 1);
        this.renderMergeList();
      });
      actions.appendChild(rm);

      row.append(name, actions);
      list.appendChild(row);
    });
    document.getElementById("mergeSubmitBtn").disabled = this.mergeFiles.length < 2;
  },

  async postAndDownload(endpoint, formData, fallbackFilename, label, onSuccess = null) {
    const app = window.PDFStudio;
    const progress = app.createProgressController("tool");
    app.showError("toolError", "");
    progress.start(label, 86);

    try {
      const resp = await fetch(endpoint, { method: "POST", body: formData });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw new Error(err.error || "Tool processing failed.");
      }

      const disposition = resp.headers.get("Content-Disposition") || "";
      const match = disposition.match(/filename="?([^";]+)"?/i);
      const filename = match ? match[1] : fallbackFilename;

      const blob = await resp.blob();
      progress.finish("Complete! Downloading...");
      app.downloadBlob(blob, filename);
      if (onSuccess) onSuccess(resp);
      app.toast(`Downloaded ${filename}`, "success");
    } catch (err) {
      progress.hide();
      app.showError("toolError", err.message);
      app.toast(err.message, "error");
    }
  },

  init() {
    const app = window.PDFStudio;

    // Tool tab switches
    document.querySelectorAll("[data-pdf-tool]").forEach((btn) => {
      btn.addEventListener("click", () => this.switchTool(btn.dataset.pdfTool));
    });

    // MERGE
    app.bindDropzone(
      document.getElementById("mergeDropzone"),
      document.getElementById("mergeFileInput"),
      (files) => {
        const pdfs = files.filter((f) => f.name.toLowerCase().endsWith(".pdf"));
        if (pdfs.length !== files.length) app.toast("Only .pdf files were added.", "info");
        this.mergeFiles = [...this.mergeFiles, ...pdfs].slice(0, 15);
        this.renderMergeList();
      }
    );
    document.getElementById("mergeSubmitBtn")?.addEventListener("click", async () => {
      const fd = new FormData();
      this.mergeFiles.forEach((f) => fd.append("pdfs", f));
      await this.postAndDownload("/api/tools/merge", fd, "merged.pdf", "Merging PDFs...");
    });

    // SPLIT
    app.bindDropzone(
      document.getElementById("splitDropzone"),
      document.getElementById("splitFileInput"),
      (files) => {
        this.splitFile = files[0];
        document.getElementById("splitFileLabel").textContent = this.splitFile.name;
        document.getElementById("splitSubmitBtn").disabled = false;
      }
    );
    document.getElementById("splitModeSelect")?.addEventListener("change", (e) => {
      document.getElementById("splitRangeWrap").classList.toggle("hidden", e.target.value === "all");
    });
    document.getElementById("splitSubmitBtn")?.addEventListener("click", async () => {
      const mode = document.getElementById("splitModeSelect").value;
      const fd = new FormData();
      fd.append("pdf", this.splitFile);
      fd.append("mode", mode);
      fd.append("range", document.getElementById("splitRangeInput").value);
      await this.postAndDownload("/api/tools/split", fd, mode === "all" ? "split_pages.zip" : "split.pdf", "Splitting PDF...");
    });

    // COMPRESS
    app.bindDropzone(
      document.getElementById("compressDropzone"),
      document.getElementById("compressFileInput"),
      (files) => {
        this.compressFile = files[0];
        document.getElementById("compressFileLabel").textContent = `${this.compressFile.name} (${app.formatBytes(this.compressFile.size)})`;
        document.getElementById("compressSubmitBtn").disabled = false;
        document.getElementById("compressStatsBanner").classList.add("hidden");
      }
    );
    document.querySelectorAll("#compressLevelPills .pill-option").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#compressLevelPills .pill-option").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        this.compressLevel = btn.dataset.level;
      });
    });
    document.getElementById("compressSubmitBtn")?.addEventListener("click", async () => {
      const fd = new FormData();
      fd.append("pdf", this.compressFile);
      fd.append("level", this.compressLevel);
      await this.postAndDownload("/api/tools/compress", fd, "compressed.pdf", "Compressing PDF...", (resp) => {
        const orig = parseInt(resp.headers.get("X-Original-Size") || "0", 10);
        const comp = parseInt(resp.headers.get("X-Compressed-Size") || "0", 10);
        const pct = resp.headers.get("X-Saved-Percent") || "0";
        const banner = document.getElementById("compressStatsBanner");
        banner.innerHTML = "";
        const left = document.createElement("strong");
        left.textContent = `Compressed: ${app.formatBytes(orig)} → ${app.formatBytes(comp)}`;
        const right = document.createElement("span");
        right.className = "badge badge-success";
        right.textContent = `${pct}% smaller`;
        banner.append(left, right);
        banner.classList.remove("hidden");
      });
    });

    // ROTATE
    app.bindDropzone(
      document.getElementById("rotateDropzone"),
      document.getElementById("rotateFileInput"),
      (files) => {
        this.rotateFile = files[0];
        document.getElementById("rotateFileLabel").textContent = this.rotateFile.name;
        document.getElementById("rotateSubmitBtn").disabled = false;
      }
    );
    document.querySelectorAll("#rotateAnglePills .pill-option").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#rotateAnglePills .pill-option").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        this.rotateAngle = parseInt(btn.dataset.angle, 10);
      });
    });
    document.getElementById("rotateSubmitBtn")?.addEventListener("click", async () => {
      const fd = new FormData();
      fd.append("pdf", this.rotateFile);
      fd.append("angle", String(this.rotateAngle));
      fd.append("range", document.getElementById("rotateRangeInput").value);
      await this.postAndDownload("/api/tools/rotate", fd, "rotated.pdf", "Rotating pages...");
    });

    // CONVERT (PDF to Word / Text)
    app.bindDropzone(
      document.getElementById("convertDropzone"),
      document.getElementById("convertFileInput"),
      (files) => {
        this.convertFile = files[0];
        document.getElementById("convertFileLabel").textContent = this.convertFile.name;
        document.getElementById("convertWordBtn").disabled = false;
        document.getElementById("convertTextBtn").disabled = false;
      }
    );
    document.getElementById("convertWordBtn")?.addEventListener("click", async () => {
      const fd = new FormData();
      fd.append("pdf", this.convertFile);
      await this.postAndDownload("/api/tools/to-word", fd, "converted.docx", "Converting PDF to Word...");
    });
    document.getElementById("convertTextBtn")?.addEventListener("click", async () => {
      const fd = new FormData();
      fd.append("pdf", this.convertFile);
      await this.postAndDownload("/api/tools/to-text", fd, "converted.txt", "Extracting plain text...");
    });

    // OCR
    app.bindDropzone(
      document.getElementById("ocrDropzone"),
      document.getElementById("ocrFileInput"),
      (files) => {
        this.ocrFile = files[0];
        document.getElementById("ocrFileLabel").textContent = this.ocrFile.name;
        document.getElementById("ocrSubmitBtn").disabled = false;
      }
    );
    document.getElementById("ocrSubmitBtn")?.addEventListener("click", async () => {
      if (!this.ocrFile) return;
      const progress = app.createProgressController("tool");
      app.showError("toolError", "");
      progress.start("Running AI Vision OCR on scanned pages...", 88);
      const fd = new FormData();
      fd.append("pdf", this.ocrFile);

      try {
        const resp = await fetch("/api/tools/ocr", { method: "POST", body: fd });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.error || "OCR failed.");
        this.ocrResultText = data.text || "";
        document.getElementById("ocrOutputText").textContent = this.ocrResultText;
        document.getElementById("ocrMetaBadge").textContent = `${data.page_count} page(s) · ${data.word_count} words extracted`;
        document.getElementById("ocrResultWrap").classList.remove("hidden");
        progress.finish("OCR complete!");
        app.toast("Text extracted from scanned PDF!", "success");
      } catch (err) {
        progress.hide();
        app.showError("toolError", err.message);
        app.toast(err.message, "error");
      }
    });
    document.getElementById("ocrCopyBtn")?.addEventListener("click", () =>
      app.copyText(this.ocrResultText, "OCR text copied!")
    );
    document.getElementById("ocrDownloadTxtBtn")?.addEventListener("click", () => {
      if (!this.ocrResultText) return;
      const blob = new Blob([this.ocrResultText], { type: "text/plain;charset=utf-8" });
      const base = (this.ocrFile?.name || "ocr").replace(/\.pdf$/i, "");
      app.downloadBlob(blob, `${base}_ocr.txt`);
    });
  },
};

document.addEventListener("DOMContentLoaded", () => window.ToolsModule.init());
