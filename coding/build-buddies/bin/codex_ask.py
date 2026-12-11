"""Ask Codex for a second opinion and record what it cost.

Codex is reviewer #2: Claude (Opus) stays the main judge; Codex is asked when
Claude is unsure or wants a check. Every call is followed by a usage check
(the same numbers Codex's /status shows) and a line in personal-codex-usage.tsv.

  python codex_ask.py ask --brief brief.md --repo <dir> --out answer.md --why "arena judge issue 12"
        [--write]   (workspace-write sandbox, for an interrogate attacker in its own worktree)
  python codex_ask.py status        (latest usage, no call)
"""
import argparse
import datetime
import glob
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(os.path.dirname(HERE), 'personal-codex-usage.tsv')
SESSIONS = os.path.expanduser('~/.codex/sessions')


def last_token_count(path):
    last = None
    with open(path, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            if '"token_count"' not in line:
                continue
            try:
                o = json.loads(line)
            except ValueError:
                continue
            p = o.get('payload', {})
            if p.get('type') == 'token_count' and p.get('rate_limits'):
                last = p
    return last


def newest_rollouts(since=0.0):
    files = glob.glob(os.path.join(SESSIONS, '*', '*', '*', '*.jsonl'))
    files = [f for f in files if os.path.getmtime(f) >= since]
    return sorted(files, key=os.path.getmtime, reverse=True)


def window(rl, key):
    w = (rl or {}).get(key) or {}
    if w.get('used_percent') is None:
        return 'n/a', ''
    left = 100 - float(w['used_percent'])
    reset = w.get('resets_at')
    if reset and reset < time.time():
        return '100% left (window reset since)', ''
    when = datetime.datetime.fromtimestamp(reset).strftime('%m-%d %H:%M') if reset else ''
    return f'{left:.0f}% left', when


def summary(tc):
    rl = tc.get('rate_limits')
    five, five_reset = window(rl, 'primary')
    week, week_reset = window(rl, 'secondary')
    used = ((tc.get('info') or {}).get('total_token_usage') or {}).get('total_tokens', 0)
    return used, five, five_reset, week, week_reset


def record(why, used, five, five_reset, week, week_reset, status):
    new = not os.path.exists(LOG)
    with open(LOG, 'a', encoding='utf-8', newline='\n') as fh:
        if new:
            fh.write('time\twhy\ttokens_this_call\t5h_window\t5h_resets\tweek\tweek_resets\tstatus\n')
        now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
        fh.write(f'{now}\t{why}\t{used}\t{five}\t{five_reset}\t{week}\t{week_reset}\t{status}\n')


def line(used, five, five_reset, week, week_reset):
    return (f'Codex usage: this call {used:,} tokens; 5-hour window {five} (resets {five_reset}); '
            f'week {week} (resets {week_reset}). Logged to {LOG}')


def cmd_status():
    for f in newest_rollouts():
        tc = last_token_count(f)
        if tc:
            _, five, fr, week, wr = summary(tc)
            print(f'Codex usage as of its last call: 5-hour window {five} (resets {fr}); week {week} (resets {wr}).')
            return 0
    print('No Codex usage recorded yet.')
    return 1


def cmd_ask(a):
    start = time.time() - 1
    with open(a.brief, encoding='utf-8') as fh:
        brief = fh.read()
    exe = shutil.which('codex') or 'codex'
    args = [exe, 'exec', '-s', 'workspace-write' if a.write else 'read-only', '-C', a.repo,
            '--skip-git-repo-check', '-o', a.out, '-']
    r = subprocess.run(args, input=brief, text=True, encoding='utf-8', capture_output=True)  # noqa: S603 - fixed argv, brief goes in on stdin
    status = 'ok' if r.returncode == 0 else f'exit {r.returncode}'
    tc = None
    for f in newest_rollouts(start):
        tc = last_token_count(f)
        if tc:
            break
    if tc:
        vals = summary(tc)
        record(a.why, *vals, status)
        print(line(*vals))
    else:
        record(a.why, 0, 'unknown', '', 'unknown', '', status)
        print(f'Codex usage: not found in its session log; logged as unknown to {LOG}')
    if r.returncode != 0:
        print(r.stderr[-1500:], file=sys.stderr)
        print(f'Codex failed ({status}); continue with Claude alone and say so.')
    return r.returncode


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='cmd', required=True)
    ask = sub.add_parser('ask')
    ask.add_argument('--brief', required=True)
    ask.add_argument('--repo', required=True)
    ask.add_argument('--out', required=True)
    ask.add_argument('--why', required=True)
    ask.add_argument('--write', action='store_true')
    sub.add_parser('status')
    a = p.parse_args()
    sys.exit(cmd_status() if a.cmd == 'status' else cmd_ask(a))


if __name__ == '__main__':
    main()
