// Uploads images to GitHub's attachment store through a PR's comment box and returns the
// https://github.com/user-attachments/... links. Nothing is posted: the box is cleared after.
// gh has no upload command, and these links are the same ones a drag-and-drop gives.
// Uses its own Chrome profile (~/.pr-shots/github). The first run, or an expired sign-in or SSO session,
// opens a window to sign in once; after that it runs headless.
import { type ChildProcess, spawn, spawnSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import { homedir } from "node:os";
import { basename, join, resolve } from "node:path";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const LINK = /https:\/\/github\.com\/user-attachments\/assets\/[\w-]+/g;

function repoSlug(): string {
    const url = spawnSync("git", ["remote", "get-url", "origin"]).stdout?.toString().trim() ?? "";
    const m = url.match(/github\.com[/:]([^/]+\/[^/.]+)/);
    if (!m) throw new Error("can't tell the GitHub repo from `git remote get-url origin`");
    return m[1];
}

async function open(chromePath: string, url: string, headless: boolean) {
    const port = 9400 + Math.floor(Math.random() * 40);
    const profile = join(homedir(), ".pr-shots", "github");
    mkdirSync(profile, { recursive: true });
    const proc = spawn(chromePath, [
        ...(headless ? ["--headless=new"] : ["--new-window"]),
        `--remote-debugging-port=${port}`,
        `--user-data-dir=${profile}`,
        "--no-first-run",
        "--window-size=1280,900",
        url,
    ]);
    let wsUrl = "";
    for (let i = 0; i < 75 && !wsUrl; i++) {
        try {
            const list = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()) as any[];
            wsUrl = list.find((t) => t.type === "page")?.webSocketDebuggerUrl ?? "";
        } catch {}
        if (!wsUrl) await sleep(200);
    }
    if (!wsUrl) throw new Error("Chrome did not start (is another upload window still open?)");
    const ws = new WebSocket(wsUrl);
    await new Promise((r) => ws.addEventListener("open", r, { once: true }));
    let next = 1;
    const pending = new Map<number, (m: any) => void>();
    let chooser: { backendNodeId: number } | null = null;
    ws.addEventListener("message", (e) => {
        const m = JSON.parse(String(e.data));
        if (m.method === "Page.fileChooserOpened") chooser = m.params;
        if (m.id && pending.has(m.id)) {
            pending.get(m.id)?.(m);
            pending.delete(m.id);
        }
    });
    const send = (method: string, params: object = {}) =>
        new Promise<any>((res, rej) => {
            const id = next++;
            const timer = setTimeout(() => rej(new Error(`${method} timed out`)), 30_000);
            pending.set(id, (m) => {
                clearTimeout(timer);
                res(m);
            });
            ws.send(JSON.stringify({ id, method, params }));
        });
    const evaluate = async (expression: string) =>
        (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true })).result?.result?.value;
    await send("Page.enable");
    const takeChooser = () => {
        const c = chooser;
        chooser = null;
        return c;
    };
    return { proc, send, evaluate, takeChooser };
}

// The composer's "Paste, drop, or click to add files" control; its center, scrolled into view.
const ADD_FILES = `(() => { const b = [...document.querySelectorAll('button,label,[role=button]')]
  .find((b) => /click to add files/i.test(b.textContent || '')); if (!b) return null;
  b.scrollIntoView({ block: 'center' }); const r = b.getBoundingClientRect();
  return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; })()`;
const BOX_TEXT = `[...document.querySelectorAll('textarea')].map((t) => t.value).join('\\n')`;
const CLEAR_BOX = `(() => { const set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
  for (const t of document.querySelectorAll('textarea')) if (t.value) {
    set.call(t, ''); t.dispatchEvent(new Event('input', { bubbles: true })); } })()`;

export async function uploadImages(chromePath: string, pr: number, files: string[]): Promise<string[]> {
    const url = `https://github.com/${repoSlug()}/pull/${pr}`;
    let page = await open(chromePath, url, true);
    let ready = false;
    for (let i = 0; i < 40 && !ready; i++) {
        ready = !!(await page.evaluate(ADD_FILES).catch(() => null));
        if (!ready) await sleep(500);
    }
    if (!ready) {
        page.proc.kill();
        await sleep(1000);
        console.log(
            "shots: sign in to GitHub (and your organisation's SSO if asked) in the Chrome window. Waiting up to 10 min...",
        );
        page = await open(chromePath, url, false);
        for (let i = 0; i < 400 && !ready; i++) {
            await sleep(1500);
            const where = String((await page.evaluate("location.href").catch(() => "")) ?? "");
            // After sign-in GitHub often lands on the home page; go back to the PR.
            if (/^https:\/\/github\.com\/?(\?|$)/.test(where)) await page.send("Page.navigate", { url });
            ready = !!(await page.evaluate(ADD_FILES).catch(() => null));
        }
        if (!ready) {
            page.proc.kill();
            throw new Error(`no comment box on ${url} after 10 min (signed in, with access to the repo?)`);
        }
    }

    const links: string[] = [];
    try {
        // The button shows before GitHub's scripts wire it up; give them a moment.
        await sleep(3000);
        for (const file of files) {
            const before = new Set(String((await page.evaluate(BOX_TEXT)) ?? "").match(LINK) ?? []);
            await page.send("Page.setInterceptFileChooserDialog", { enabled: true });
            let chooser = null;
            for (let attempt = 0; attempt < 3 && !chooser; attempt++) {
                const at = await page.evaluate(ADD_FILES);
                await sleep(500);
                for (const type of ["mouseMoved", "mousePressed", "mouseReleased"])
                    await page.send("Input.dispatchMouseEvent", {
                        type,
                        x: at.x,
                        y: at.y,
                        button: "left",
                        clickCount: 1,
                    });
                for (let i = 0; i < 20 && !chooser; i++) {
                    chooser = page.takeChooser();
                    if (!chooser) await sleep(250);
                }
            }
            if (!chooser) throw new Error("GitHub's file picker didn't open");
            await page.send("DOM.setFileInputFiles", { files: [resolve(file)], backendNodeId: chooser.backendNodeId });
            await page.send("Page.setInterceptFileChooserDialog", { enabled: false });
            let link: string | undefined;
            for (let i = 0; i < 120 && !link; i++) {
                await sleep(500);
                link = (String((await page.evaluate(BOX_TEXT)) ?? "").match(LINK) ?? []).find((l) => !before.has(l));
            }
            if (!link) throw new Error(`GitHub didn't return a link for ${basename(file)}`);
            links.push(link);
            console.log(`uploaded ${basename(file)}`);
        }
    } finally {
        await page.evaluate(CLEAR_BOX).catch(() => {});
        await sleep(500);
        (page.proc as ChildProcess).kill();
    }
    return links;
}
