const { Plugin, Notice, TFile, MarkdownView } = require("obsidian");
const { spawn } = require("child_process");
const path = require("path");

const DEFAULTS = {
  enabled: false,
  literatureFolder: "05-Literature/Papers",
  pythonExecutable: "python",
  processorPath: "",
  configPath: "",
  delayMilliseconds: 3000,
};

module.exports = class ZotLitAiAnalysisPlugin extends Plugin {
  async onload() {
    this.settings = Object.assign({}, DEFAULTS, await this.loadData());
    this.pending = new Map();
    this.queue = Promise.resolve();
    this.queuedJobs = 0;
    this.activeProgress = null;
    this.statusBarItem = this.addStatusBarItem();
    this.statusBarItem.addClass("zotlit-ai-status");
    this.statusBarItem.hide();

    const seed = await this.runProcessor(["ensure-seeded"]);
    if (seed.code !== 0) {
      new Notice("ZotLit AI Analysis could not seed its citekey inventory. Automatic processing is disabled.");
      this.settings.enabled = false;
    }

    // Register after the vault has loaded: Obsidian fires "create" for every existing file
    // while it indexes on startup, which used to send each note through the processor.
    this.app.workspace.onLayoutReady(() => {
      this.registerEvent(this.app.vault.on("create", (file) => this.onCreated(file)));
    });

    this.addCommand({
      id: "seed-existing-citekeys",
      name: "Seed existing literature citekeys as pre-existing",
      callback: async () => {
        const result = await this.runProcessor(["seed", "--force"]);
        new Notice(result.code === 0 ? "ZotLit AI inventory seeded." : "ZotLit AI inventory seed failed; see workflow log.");
      },
    });

    this.addCommand({
      id: "dry-run-active-note",
      name: "Dry-run active literature note",
      checkCallback: (checking) => {
        const file = this.app.workspace.getActiveFile();
        if (!(file instanceof TFile) || !this.isLiteratureNote(file)) return false;
        if (!checking) void this.enqueueFile(file, true);
        return true;
      },
    });

    this.addCommand({
      id: "process-active-note",
      name: "Process active note if eligible as new",
      checkCallback: (checking) => {
        const file = this.app.workspace.getActiveFile();
        if (!(file instanceof TFile) || !this.isLiteratureNote(file)) return false;
        if (!checking) void this.enqueueFile(file, false);
        return true;
      },
    });

    this.addCommand({
      id: "answer-linked-pdf-question",
      name: "Answer ZotLit question from linked PDF",
      checkCallback: (checking) => {
        const file = this.app.workspace.getActiveFile();
        const view = this.app.workspace.getActiveViewOfType(MarkdownView);
        if (!(file instanceof TFile) || !this.isLiteratureNote(file) || !view?.editor) return false;
        if (!checking) void this.answerPdfQuestion(file, view.editor);
        return true;
      },
    });

    this.addCommand({
      id: "rerun-normal-active-note",
      name: "Re-run normal AI analysis for active note (replace AI block only)",
      checkCallback: (checking) => {
        const file = this.app.workspace.getActiveFile();
        if (!(file instanceof TFile) || !this.isLiteratureNote(file)) return false;
        if (!checking) void this.enqueueFile(file, false, "rerun");
        return true;
      },
    });

    this.addCommand({
      id: "regenerate-active-note",
      name: "Regenerate AI analysis for active note (replace AI block only)",
      checkCallback: (checking) => {
        const file = this.app.workspace.getActiveFile();
        if (!(file instanceof TFile) || !this.isLiteratureNote(file)) return false;
        if (!checking) void this.enqueueFile(file, false, "regenerate");
        return true;
      },
    });

    this.addCommand({
      id: "system-breakdown-active-note",
      name: "Append or refresh System Breakdown for active note",
      checkCallback: (checking) => {
        const file = this.app.workspace.getActiveFile();
        if (!(file instanceof TFile) || !this.isLiteratureNote(file)) return false;
        if (!checking) void this.enqueueFile(file, false, "system-breakdown");
        return true;
      },
    });
  }

  onunload() {
    for (const timer of this.pending.values()) clearTimeout(timer);
    this.pending.clear();
    if (this.activeProgress?.timer) clearInterval(this.activeProgress.timer);
    if (this.activeProgress?.notice) this.activeProgress.notice.hide();
  }

  isLiteratureNote(file) {
    const folder = this.settings.literatureFolder.replace(/\\/g, "/").replace(/\/$/, "");
    return file.extension === "md" && file.path.replace(/\\/g, "/").startsWith(folder + "/");
  }

  onCreated(file) {
    if (!this.settings.enabled || !(file instanceof TFile) || !this.isLiteratureNote(file)) return;
    const prior = this.pending.get(file.path);
    if (prior) clearTimeout(prior);
    const timer = setTimeout(() => {
      this.pending.delete(file.path);
      void this.enqueueFile(file, false, "process", true);
    }, Math.max(1000, Number(this.settings.delayMilliseconds) || 3000));
    this.pending.set(file.path, timer);
  }

  enqueueFile(file, dryRun, operation = "process", auto = false) {
    this.queuedJobs += 1;
    const job = () => {
      this.queuedJobs = Math.max(0, this.queuedJobs - 1);
      return this.processFile(file, dryRun, operation, auto);
    };
    this.queue = this.queue.catch(() => undefined).then(job);
    return this.queue;
  }

  jobLabel(operation, dryRun = false) {
    if (dryRun) return "Checking paper";
    return ({
      process: "Paper summary",
      rerun: "Paper summary",
      regenerate: "Deep paper summary",
      "system-breakdown": "System Breakdown",
      answer: "PDF question",
    })[operation] || "Paper analysis";
  }

  paperTitle(file) {
    const title = this.app.metadataCache.getFileCache(file)?.frontmatter?.title;
    return typeof title === "string" && title.trim() ? title.trim() : file.basename;
  }

  formatElapsed(startedAt) {
    const seconds = Math.max(0, Math.floor((Date.now() - startedAt) / 1000));
    const minutes = Math.floor(seconds / 60);
    return minutes ? `${minutes}:${String(seconds % 60).padStart(2, "0")}` : `${seconds}s`;
  }

  startProgress(file, operation, dryRun = false) {
    const notice = new Notice("", 0);
    const root = notice.noticeEl;
    root.textContent = "";
    root.addClass("zotlit-ai-progress-notice");
    const header = root.createDiv({ cls: "zotlit-ai-progress-header" });
    header.createSpan({ cls: "zotlit-ai-progress-pulse" });
    const label = header.createDiv({ cls: "zotlit-ai-progress-job", text: this.jobLabel(operation, dryRun) });
    const elapsed = header.createSpan({ cls: "zotlit-ai-progress-elapsed", text: "0s" });
    const title = root.createDiv({ cls: "zotlit-ai-progress-title", text: this.paperTitle(file) });
    const stage = root.createDiv({ cls: "zotlit-ai-progress-stage", text: this.queuedJobs ? `Starting · ${this.queuedJobs} queued` : "Starting" });
    const track = root.createDiv({ cls: "zotlit-ai-progress-track" });
    track.createDiv({ cls: "zotlit-ai-progress-bar" });
    const progress = { notice, root, label, elapsed, title, stage, track, startedAt: Date.now(), timer: null };
    progress.timer = setInterval(() => {
      elapsed.setText(this.formatElapsed(progress.startedAt));
    }, 1000);
    this.activeProgress = progress;
    this.statusBarItem.show();
    this.statusBarItem.setText(`${this.jobLabel(operation, dryRun)} · ${this.paperTitle(file)}`);
    return progress;
  }

  updateProgress(progress, stage) {
    if (!progress || !stage) return;
    progress.stage.setText(this.queuedJobs ? `${stage} · ${this.queuedJobs} queued` : stage);
    this.statusBarItem.setText(`${stage} · ${progress.title.textContent}`);
  }

  finishProgress(progress, success, message) {
    if (!progress) return;
    clearInterval(progress.timer);
    progress.elapsed.setText(this.formatElapsed(progress.startedAt));
    progress.stage.setText(message);
    progress.root.toggleClass("is-success", success);
    progress.root.toggleClass("is-failure", !success);
    progress.track.addClass("is-complete");
    this.statusBarItem.setText(message);
    setTimeout(() => {
      progress.notice.hide();
      if (this.activeProgress === progress) {
        this.activeProgress = null;
        this.statusBarItem.hide();
      }
    }, success ? 4500 : 12000);
  }

  findQuestionHeaderLine(editor) {
    let line = editor.getCursor().line;
    while (line >= 0) {
      const text = editor.getLine(line);
      if (/^>\s*\[!zotlit-question\](?:[+-])?(?:\s+.*)?$/i.test(text)) return line;
      if (!/^>/.test(text)) break;
      line -= 1;
    }
    return null;
  }

  async answerPdfQuestion(file, editor) {
    const headerLine = this.findQuestionHeaderLine(editor);
    if (headerLine === null) {
      new Notice("Place the cursor inside a [!zotlit-question] callout first.");
      return;
    }
    const adapter = this.app.vault.adapter;
    if (typeof adapter.getBasePath !== "function") {
      new Notice("ZotLit AI Analysis requires a local desktop vault.");
      return;
    }
    const absolute = path.join(adapter.getBasePath(), ...file.path.split("/"));
    const progress = this.startProgress(file, "answer");
    const result = await this.runProcessor([
      "answer", "--note", absolute, "--line", String(headerLine + 1),
    ], (event) => this.updateProgress(progress, event.stage));
    this.finishProgress(
      progress,
      result.code === 0,
      result.code === 0 ? "Answer added" : result.code === 2 ? "Linked PDF not found" : "PDF question failed",
    );
  }

  async processFile(file, dryRun, operation = "process", auto = false) {
    const adapter = this.app.vault.adapter;
    if (typeof adapter.getBasePath !== "function") {
      new Notice("ZotLit AI Analysis requires a local desktop vault.");
      return;
    }
    const absolute = path.join(adapter.getBasePath(), ...file.path.split("/"));
    const args = [operation, "--note", absolute];
    if (dryRun) args.push("--dry-run");
    if (auto) args.push("--auto"); // started by a file event: never retries a failed paper
    let progress = dryRun || operation === "process" ? null : this.startProgress(file, operation, dryRun);
    const result = await this.runProcessor(args, (event) => {
      if (!progress && !dryRun) progress = this.startProgress(file, operation, dryRun);
      this.updateProgress(progress, event.stage);
    });
    const outcome = [...(result.events || [])].reverse().find((event) => event.event !== "progress");
    if (operation === "process" && outcome?.event === "process_skipped") return;
    const successMessage = operation === "system-breakdown" ? "System Breakdown ready" : "Paper analysis ready";
    this.finishProgress(
      progress,
      result.code === 0,
      result.code === 0 ? successMessage : result.code === 2 ? "Linked PDF not found" : `${this.jobLabel(operation)} failed`,
    );
    if (progress) return;
    if (operation === "rerun") {
      new Notice(result.code === 0 ? "Normal ZotLit AI analysis re-run; manual content was preserved." : "Normal ZotLit AI re-run failed; the existing note was preserved.");
    } else if (operation === "regenerate") {
      new Notice(result.code === 0 ? "ZotLit AI analysis regenerated; manual content was preserved." : "ZotLit AI regeneration failed; the existing analysis was preserved.");
    } else if (operation === "system-breakdown") {
      new Notice(result.code === 0 ? "System Breakdown appended or refreshed, with relevant visuals imported." : "System Breakdown failed; the existing note was preserved.");
    } else if (dryRun) {
      new Notice(result.code === 0 ? "ZotLit AI dry-run complete; see workflow log." : "ZotLit AI dry-run failed; see workflow log.");
    } else if (result.code !== 0 && result.code !== 2) {
      new Notice("ZotLit AI analysis failed; your note was not changed.");
    }
  }

  runProcessor(commandArgs, onProgress = null) {
    return new Promise((resolve) => {
      const args = [this.settings.processorPath, "--config", this.settings.configPath, ...commandArgs];
      const child = spawn(this.settings.pythonExecutable, args, {
        cwd: path.dirname(this.settings.processorPath),
        windowsHide: true,
        shell: false,
        stdio: ["ignore", "pipe", "pipe"],
      });
      let stdout = "";
      let stderr = "";
      let lineBuffer = "";
      const events = [];
      const inspectLine = (line) => {
        if (!line.trim()) return;
        try {
          const event = JSON.parse(line);
          events.push(event);
          if (event.event === "progress" && onProgress) onProgress(event);
        } catch (_) {}
      };
      child.stdout.on("data", (chunk) => {
        const text = chunk.toString();
        stdout += text;
        lineBuffer += text;
        const lines = lineBuffer.split(/\r?\n/);
        lineBuffer = lines.pop() || "";
        lines.forEach(inspectLine);
      });
      child.stderr.on("data", (chunk) => { stderr += chunk.toString(); });
      child.on("error", (error) => resolve({ code: 1, stdout, stderr: String(error) }));
      child.on("close", (code) => {
        inspectLine(lineBuffer);
        resolve({ code: code ?? 1, stdout, stderr, events });
      });
    });
  }
};
