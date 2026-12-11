// Screenshots and a walkthrough GIF for a pull request, from a steps file, on a web app you already have running.
// Usage (run from the repo you are shooting, so --upload finds its GitHub remote):
//   bun <skill folder>/scripts/shots.ts <steps file> [--out <dir>] [--upload <PR#>]
//   bun <skill folder>/scripts/shots.ts <out dir> --upload <PR#>     (upload an earlier run's images only)
// --upload puts the GIF and shots on GitHub (nothing is posted) and writes images.md with the <img> tags.
// See SKILL.md in this skill for the steps file format. Run `bun install` once in the skill folder first.
import { spawn, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, dirname, join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { applyPalette, GIFEncoder, quantize } from "gifenc";
import { PNG } from "pngjs";
import { uploadImages } from "./upload";

type Target = string | { text: string; near?: string; nth?: number };
type Step = {
    as?: string;
    go?: string;
    api?: string;
    body?: unknown;
    save?: string;
    do?: "click" | "type" | "press" | "hover" | "scroll" | "wait" | "upload";
    /** For `upload`: the file to put in the page's file input (`on` is the input's CSS selector). */
    file?: string;
    on?: Target;
    text?: string;
    at?: "end";
    clear?: boolean;
    key?: string;
    ms?: number;
    show?: Target[];
    caption?: string;
    shot?: string;
    crop?: Target;
    pad?: number;
    hold?: number;
    gif?: boolean;
};
type Cookie = { name: string; value: string; path?: string; httpOnly?: boolean };
type Flow = {
    /** Who to sign in as first. Needs `signIn` below (or leave it out when the page needs no sign-in). */
    as?: string;
    /** Turns a name from `as` into the cookies that sign that person in. Use test people only. */
    signIn?: (who: string, ctx: { base: string }) => Promise<Cookie[]>;
    /** Cookies set before the first page load. */
    cookies?: Cookie[];
    /** CSS selectors hidden on every page (a dev-only banner, a debug badge). */
    hide?: string[];
    /** JavaScript run in the page after every load, for anything `hide` can't do (hide a dev-only widget by its text). */
    prepare?: string;
    /** Caption bar colour in the GIF. */
    barColor?: string;
    start?: string;
    base?: string;
    width?: number;
    height?: number;
    gifWidth?: number;
    mask?: Record<string, string>;
    steps: Step[];
};

const args = process.argv.slice(2);
const flagValue = (name: string) => {
    const i = args.indexOf(name);
    return i >= 0 ? args[i + 1] : undefined;
};
const outFlag = args.indexOf("--out");
const uploadFlag = args.indexOf("--upload");
const uploadPr = flagValue("--upload");
if (uploadFlag >= 0 && !/^\d+$/.test(uploadPr ?? "")) {
    console.error("shots: --upload needs a PR number, e.g. --upload 338");
    process.exit(1);
}
const valueAt = new Set([outFlag, uploadFlag].filter((i) => i >= 0).map((i) => i + 1));
const stepsFile = args.find((a, i) => !a.startsWith("--") && !valueAt.has(i));
if (!stepsFile) {
    console.error("Usage: bun shots.ts <steps file> [--out <dir>] [--upload <PR#>]");
    process.exit(1);
}

// Uploads walkthrough.gif and shots/*.png from an output folder and writes images.md beside them.
async function uploadOut(dir: string, pr: number) {
    const shots = existsSync(join(dir, "shots"))
        ? readdirSync(join(dir, "shots"))
              .filter((f) => f.endsWith(".png"))
              .sort()
              .map((f) => join(dir, "shots", f))
        : [];
    const files = [...(existsSync(join(dir, "walkthrough.gif")) ? [join(dir, "walkthrough.gif")] : []), ...shots];
    if (!files.length) throw new Error(`nothing to upload in ${dir}`);
    const links = await uploadImages(findChrome(), pr, files);
    const md = files
        .map((f, i) => `<img alt="${basename(f).replace(/\.\w+$/, "")}" src="${links[i]}" width="900" />`)
        .join("\n");
    writeFileSync(join(dir, "images.md"), `${md}\n`);
    console.log(`\nsaved ${join(dir, "images.md")}:\n${md}`);
}

if (existsSync(stepsFile) && statSync(stepsFile).isDirectory()) {
    if (!uploadPr) {
        console.error("shots: a folder needs --upload <PR#>");
        process.exit(1);
    }
    try {
        await uploadOut(resolve(stepsFile), Number(uploadPr));
    } catch (e) {
        console.error(`shots: ${(e as Error).message}`);
        process.exit(1);
    }
    process.exit(0);
}
const flow: Flow = (await import(pathToFileURL(resolve(stepsFile)).href)).default;
const outDir = resolve(outFlag >= 0 ? args[outFlag + 1] : join(dirname(resolve(stepsFile)), "shots-out"));
mkdirSync(join(outDir, "shots"), { recursive: true });

const BASE = flow.base ?? process.env.SHOTS_BASE ?? "http://localhost:3000";
const W = flow.width ?? 1440;
const H = flow.height ?? 900;
const GIF_W = flow.gifWidth ?? 1280;
const PORT = 9350 + Math.floor(Math.random() * 40);
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

function findChrome(): string {
    const env = process.env.CHROME;
    if (env && existsSync(env)) return env;
    const candidates =
        process.platform === "win32"
            ? [
                  "C:/Program Files/Google/Chrome/Application/chrome.exe",
                  "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
                  `${process.env.LOCALAPPDATA}/Google/Chrome/Application/chrome.exe`,
                  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
              ]
            : process.platform === "darwin"
              ? [
                    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                    "/Applications/Chromium.app/Contents/MacOS/Chromium",
                    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                ]
              : ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]
                    .map((c) => spawnSync("which", [c]).stdout?.toString().trim())
                    .filter((p): p is string => !!p);
    const found = candidates.find((c) => existsSync(c));
    if (!found) throw new Error("Chrome not found. Set CHROME to its path.");
    return found;
}

const chrome = spawn(findChrome(), [
    "--headless=new",
    `--remote-debugging-port=${PORT}`,
    `--user-data-dir=${mkdtempSync(join(tmpdir(), "pr-writeup-"))}`,
    "--no-first-run",
    "--hide-scrollbars",
    "about:blank",
]);
function fail(message: string): never {
    console.error(`shots: ${message}`);
    chrome.kill();
    process.exit(1);
}

async function connect(url: string) {
    const ws = new WebSocket(url);
    await new Promise((r) => ws.addEventListener("open", r, { once: true }));
    let next = 1;
    const pending = new Map<number, (m: any) => void>();
    const send = (method: string, params: object = {}, timeoutMs = 30_000) =>
        new Promise<any>((res, rej) => {
            const id = next++;
            const timer = setTimeout(() => {
                pending.delete(id);
                rej(new Error(`${method} timed out after ${timeoutMs / 1000}s`));
            }, timeoutMs);
            pending.set(id, (m) => {
                clearTimeout(timer);
                res(m);
            });
            ws.send(JSON.stringify({ id, method, params }));
        });
    ws.addEventListener("message", (e) => {
        const m = JSON.parse(String(e.data));
        if (m.id && pending.has(m.id)) {
            pending.get(m.id)?.(m);
            pending.delete(m.id);
        }
        // "Leave page?" and other dialogs would block every later call; accept them.
        if (m.method === "Page.javascriptDialogOpening") send("Page.handleJavaScriptDialog", { accept: true });
    });
    const evaluate = async (expression: string) => {
        const m = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
        if (m.result?.exceptionDetails)
            throw new Error(m.result.exceptionDetails.exception?.description ?? "page error");
        return m.result?.result?.value;
    };
    return { ws, send, evaluate };
}

async function pageUrl(): Promise<string> {
    for (let i = 0; i < 75; i++) {
        try {
            const list = (await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json()) as any[];
            const page = list.find((t) => t.type === "page");
            if (page) return page.webSocketDebuggerUrl;
        } catch {}
        await sleep(200);
    }
    throw new Error("Chrome did not start");
}

// Drawn into the page so boxes always sit on the element. pointer-events: none keeps them out of the way.
const HELPERS = `(() => {
  if (window.__prs) return;
  const visible = (e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const interactive = 'button,a,input,textarea,select,[role=button],[role=tab],[role=option],[role=menuitem],[role=checkbox],[role=switch],label,summary';
  const textOf = (e) => (e.getAttribute('aria-label') || e.getAttribute('placeholder') || e.textContent || '').trim().replace(/\\s+/g, ' ').toLowerCase();
  const deepest = (list) => list.filter((e) => !list.some((o) => o !== e && e.contains(o)));
  const center = (e) => { const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };
  const matches = (text) => {
    const want = text.trim().replace(/\\s+/g, ' ').toLowerCase();
    const all = [...document.querySelectorAll('body *')].filter((e) => !e.closest('#__prs') && visible(e));
    let list = deepest(all.filter((e) => textOf(e) === want));
    if (!list.length) list = deepest(all.filter((e) => textOf(e).includes(want)));
    if (!list.length) { try { list = [...document.querySelectorAll(text)].filter(visible); } catch {} }
    // Prefer what is actually on top: an open dialog beats the page under it.
    const onTop = (e) => { const [x, y] = center(e); const top = document.elementFromPoint(x, y); return !!top && (e.contains(top) || top.contains(e)); };
    const shown = list.filter(onTop);
    return shown.length ? shown : list;
  };
  // forAction: climb to the clickable control. Otherwise box the matched element itself.
  const find = (t, forAction) => {
    const spec = typeof t === 'string' ? { text: t } : t;
    let list = matches(spec.text);
    if (spec.near) {
      const anchor = matches(spec.near)[0];
      if (!anchor) return null;
      const [ax, ay] = center(anchor);
      list = list.map((e) => [e, Math.hypot(center(e)[0] - ax, center(e)[1] - ay)]).sort((a, b) => a[1] - b[1]).map((p) => p[0]);
    }
    const el = list[(spec.nth ?? 1) - 1];
    if (!el) return null;
    return forAction ? (el.closest(interactive) || el) : el;
  };
  const layer = () => { let l = document.getElementById('__prs');
    if (!l) { l = document.createElement('div'); l.id = '__prs';
      l.style.cssText = 'position:fixed;inset:0;pointer-events:none;z-index:2147483647'; document.body.appendChild(l); }
    return l; };
  const box = (el) => { const r = el.getBoundingClientRect(); const b = document.createElement('div');
    b.style.cssText = 'position:fixed;border:3px solid #f59e0b;border-radius:8px;box-shadow:0 0 0 4px rgba(245,158,11,.25);'
      + 'left:' + (r.left - 6) + 'px;top:' + (r.top - 6) + 'px;width:' + (r.width + 12) + 'px;height:' + (r.height + 12) + 'px';
    layer().appendChild(b); };
  const ripple = (x, y) => { const d = document.createElement('div');
    d.style.cssText = 'position:fixed;width:44px;height:44px;border-radius:50%;background:rgba(245,158,11,.35);border:3px solid #f59e0b;'
      + 'left:' + (x - 22) + 'px;top:' + (y - 22) + 'px'; layer().appendChild(d); };
  const clear = () => document.getElementById('__prs')?.remove();
  window.__prs = { find, box, ripple, clear };
})()`;

const { send, evaluate } = await connect(await pageUrl());
await send("Page.enable");
await send("Network.enable");
await send("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: 2, mobile: false });

async function signIn(who: string) {
    if (!flow.signIn) fail(`a step uses as: "${who}" but the steps file has no signIn function`);
    for (const c of await flow.signIn(who, { base: BASE }))
        await send("Network.setCookie", { path: "/", httpOnly: true, ...c, url: BASE });
}

// "${name.path}" in a later step's strings reads a value an api step saved.
const saved: Record<string, unknown> = {};
function fill<T>(value: T): T {
    if (typeof value === "string")
        return value.replace(/\$\{([\w.[\]]+)\}/g, (_, path: string) => {
            const v = path
                .split(/[.[\]]+/)
                .filter(Boolean)
                .reduce<any>((o, k) => o?.[k], saved);
            if (v === undefined) fail(`\${${path}} has no saved value`);
            return String(v);
        }) as T;
    if (Array.isArray(value)) return value.map(fill) as T;
    if (value && typeof value === "object")
        return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, fill(v)])) as T;
    return value;
}

async function settle(ms: number) {
    await sleep(ms);
    for (let i = 0; i < 20; i++) {
        if ((await evaluate("document.readyState")) === "complete") break;
        await sleep(250);
    }
    await evaluate(HELPERS);
    if (flow.hide?.length)
        await evaluate(
            `document.querySelectorAll(${JSON.stringify(flow.hide.join(","))}).forEach((e) => { e.style.visibility = 'hidden'; })`,
        );
    if (flow.prepare) await evaluate(flow.prepare);
    if (flow.mask) {
        await evaluate(`(() => { const pairs = Object.entries(${JSON.stringify(flow.mask)});
          const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n;
          while ((n = walk.nextNode())) for (const [a, b] of pairs) if (n.nodeValue.includes(a)) n.nodeValue = n.nodeValue.split(a).join(b);
          document.querySelectorAll('input,textarea').forEach((e) => { for (const [a, b] of pairs) if (e.value.includes(a)) e.value = e.value.split(a).join(b); });
        })()`);
    }
}

const label = (t: Target) => (typeof t === "string" ? t : JSON.stringify(t));
async function rectOf(target: Target, forAction: boolean, stepNo: number, what: string) {
    for (let i = 0; i < 32; i++) {
        const r =
            await evaluate(`(() => { const el = window.__prs.find(${JSON.stringify(target)}, ${forAction}); if (!el) return null;
          el.scrollIntoView({ block: 'nearest', inline: 'nearest' }); const r = el.getBoundingClientRect();
          return { x: r.left, y: r.top, width: r.width, height: r.height }; })()`);
        if (r) return r as { x: number; y: number; width: number; height: number };
        await sleep(250);
        await evaluate(HELPERS);
    }
    fail(`step ${stepNo}: can't find ${what} ${label(target)} on ${await evaluate("location.pathname")}`);
}

const VK: Record<string, number> = {
    Enter: 13,
    Escape: 27,
    Backspace: 8,
    Tab: 9,
    Delete: 46,
    Home: 36,
    End: 35,
    ArrowLeft: 37,
    ArrowUp: 38,
    ArrowRight: 39,
    ArrowDown: 40,
    PageUp: 33,
    PageDown: 34,
    " ": 32,
};
const MOD: Record<string, number> = { Alt: 1, Control: 2, Ctrl: 2, Meta: 4, Cmd: 4, Shift: 8 };
async function press(combo: string) {
    const parts = combo.split("+");
    const key = parts.pop() as string;
    const modifiers = parts.reduce((m, p) => m | (MOD[p] ?? 0), 0);
    const single = key.length === 1;
    const code = single ? (/[a-z]/i.test(key) ? `Key${key.toUpperCase()}` : /\d/.test(key) ? `Digit${key}` : key) : key;
    const vk = single ? key.toUpperCase().charCodeAt(0) : (VK[key] ?? 0);
    const text = single && !(modifiers & 2) && !(modifiers & 4) ? key : undefined;
    await send("Input.dispatchKeyEvent", {
        type: text ? "keyDown" : "rawKeyDown",
        key,
        code,
        windowsVirtualKeyCode: vk,
        modifiers,
        text,
    });
    await send("Input.dispatchKeyEvent", { type: "keyUp", key, code, windowsVirtualKeyCode: vk, modifiers });
}
const ctrl = process.platform === "darwin" ? "Meta" : "Control";

async function click(x: number, y: number) {
    await send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y });
    for (const type of ["mousePressed", "mouseReleased"])
        await send("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 });
}

// GIF frames are captured at GIF size; saved screenshots stay full resolution.
async function capture(clip?: { x: number; y: number; width: number; height: number }, small = false) {
    const area = clip ?? { x: 0, y: 0, width: W, height: H };
    const m = await send("Page.captureScreenshot", {
        format: "png",
        clip: { ...area, scale: small ? GIF_W / (W * 2) : 1 },
    });
    if (!m.result?.data) fail(`screenshot failed: ${JSON.stringify(m.error ?? m)}`);
    return Buffer.from(m.result.data, "base64");
}

const frames: { png: Buffer; caption: string; hold: number }[] = [];
let shotNo = 0;

try {
    for (const c of flow.cookies ?? []) await send("Network.setCookie", { path: "/", ...c, url: BASE });
    if (flow.as) await signIn(flow.as);
    await send("Page.navigate", { url: BASE + (flow.start ?? "/") });
    await settle(3500);

    for (const [i, raw] of flow.steps.entries()) {
        const n = i + 1;
        const step = fill(raw);
        if (step.as) await signIn(step.as);

        if (step.api) {
            const [method, path] = step.api.split(/\s+/);
            const res =
                await evaluate(`fetch(${JSON.stringify(BASE + path)}, { method: ${JSON.stringify(method)}, credentials: 'include',
              headers: { 'content-type': 'application/json' }, body: ${step.body === undefined ? "undefined" : JSON.stringify(JSON.stringify(step.body))} })
              .then(async (r) => ({ ok: r.ok, status: r.status, text: await r.text() }))`);
            if (!res.ok) fail(`step ${n}: ${step.api} returned ${res.status}: ${String(res.text).slice(0, 300)}`);
            if (step.save) {
                try {
                    saved[step.save] = JSON.parse(res.text);
                } catch {
                    saved[step.save] = res.text;
                }
            }
            console.log(`step ${n}: ${step.api} ${res.status}`);
            if (!step.go) continue;
        }

        if (step.go || (step.as && !step.api)) {
            await send("Page.navigate", {
                url: BASE + (step.go ?? (await evaluate("location.pathname + location.search"))),
            });
            await settle(3500);
        }
        const caption = step.caption ?? "";
        const inGif = step.gif !== false;

        if (step.do === "upload" && typeof step.on === "string" && step.file) {
            // A file picker can't be clicked headless: hand the file to the input, which fires its change event.
            const { root } = (await send("DOM.getDocument", {})).result;
            const { nodeId } = (await send("DOM.querySelector", { nodeId: root.nodeId, selector: step.on })).result;
            if (!nodeId) throw new Error(`shots: no file input matches ${step.on}`);
            await send("DOM.setFileInputFiles", { nodeId, files: [resolve(step.file)] });
        } else if (step.do && step.do !== "wait" && step.on) {
            const r = await rectOf(step.on, true, n, "target");
            const x = r.x + r.width / 2;
            const y = r.y + r.height / 2;
            if (step.do !== "scroll" && inGif) {
                await evaluate(`window.__prs.ripple(${x}, ${y})`);
                frames.push({ png: await capture(undefined, true), caption, hold: 1200 });
                await evaluate("window.__prs.clear()");
            }
            if (step.do === "click") await click(x, y);
            else if (step.do === "hover") await send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y });
            else if (step.do === "type") {
                await click(x, y);
                if (step.clear) {
                    await press(`${ctrl}+a`);
                    await press("Backspace");
                } else if (step.at === "end") await press(`${ctrl}+End`);
                await send("Input.insertText", { text: step.text ?? "" });
            }
        }
        if (step.do === "press" && step.key) await press(step.key);
        await settle(step.ms ?? (step.do ? 1500 : 300));

        for (const t of step.show ?? []) {
            await rectOf(t, false, n, "highlight");
            await evaluate(`window.__prs.box(window.__prs.find(${JSON.stringify(t)}, false))`);
        }
        if (step.shot) {
            shotNo += 1;
            let clip: { x: number; y: number; width: number; height: number } | undefined;
            if (step.crop) {
                const r = await rectOf(step.crop, false, n, "crop");
                const pad = step.pad ?? 24;
                const x = Math.max(0, r.x - pad);
                const y = Math.max(0, r.y - pad);
                clip = { x, y, width: Math.min(W - x, r.width + pad * 2), height: Math.min(H - y, r.height + pad * 2) };
            }
            const file = join(outDir, "shots", `${String(shotNo).padStart(2, "0")}-${step.shot}.png`);
            writeFileSync(file, await capture(clip));
            console.log(`saved ${file}`);
        }
        if (inGif) frames.push({ png: await capture(undefined, true), caption, hold: step.hold ?? 3000 });
        await evaluate("window.__prs.clear()");
    }

    // Caption bar above each frame, rendered by Chrome in its own tab, then encoded with gifenc.
    if (frames.length) {
        const started = Date.now();
        const BAR = 56;
        const frameH = Math.round((GIF_W * H) / W);
        const { targetId } = (await send("Target.createTarget", { url: "about:blank" })).result;
        const comp = await connect(`ws://127.0.0.1:${PORT}/devtools/page/${targetId}`);
        await comp.send("Emulation.setDeviceMetricsOverride", {
            width: GIF_W,
            height: frameH + BAR,
            deviceScaleFactor: 1,
            mobile: false,
        });
        await comp.evaluate(`(() => { document.body.style.cssText = 'margin:0;background:${flow.barColor ?? "#1f2937"}';
          document.body.innerHTML = '<div style="height:${BAR}px;display:flex;align-items:center;padding:0 24px;color:#fff;'
            + 'font:600 22px/1.2 Segoe UI,system-ui,sans-serif;white-space:nowrap;overflow:hidden"></div>'
            + '<img style="display:block;width:${GIF_W}px;height:${frameH}px">'; })()`);
        const gif = GIFEncoder();
        for (const f of frames) {
            await comp.evaluate(`(() => { document.querySelector('div').textContent = ${JSON.stringify(f.caption)};
              const img = document.querySelector('img');
              return new Promise((r) => { img.onload = r; img.src = 'data:image/png;base64,${f.png.toString("base64")}'; }); })()`);
            const m = await comp.send("Page.captureScreenshot", { format: "png" });
            const png = PNG.sync.read(Buffer.from(m.result.data, "base64"));
            const rgba = new Uint8Array(png.data.buffer, png.data.byteOffset, png.data.length);
            const palette = quantize(rgba, 128);
            gif.writeFrame(applyPalette(rgba, palette), png.width, png.height, { palette, delay: f.hold });
        }
        gif.finish();
        const file = join(outDir, "walkthrough.gif");
        writeFileSync(file, gif.bytes());
        console.log(
            `saved ${file} (${frames.length} frames, ${Math.round(gif.bytes().length / 1024)} KB, ${Math.round((Date.now() - started) / 1000)}s)`,
        );
    }
    chrome.kill();
    if (uploadPr) await uploadOut(outDir, Number(uploadPr));
} catch (e) {
    fail((e as Error).message);
}

chrome.kill();
process.exit(0);
