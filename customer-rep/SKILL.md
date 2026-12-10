---
name: customer-rep
description: "Talk to a company's customer service chat on the user's behalf, in a browser (Claude in Chrome or the desktop browser pane), toward a goal they state: compensation for a late or missing order, a refund, filing a claim, a dispute, a cancellation, or just getting an answer. Collects the facts, floor and target first; works the bot, escalates to a human, negotiates in the user's voice (casual for routine retail chats, formal for serious matters like insurance, banks, billing, landlords), confirms the outcome in writing and reports back. Never enters card numbers, passwords or one-time codes. Trigger: /customer-rep, \"talk to the rep\", \"chat with customer service for me\", \"get me a refund\", \"negotiate with amazon\", \"file a claim with\", \"dispute this charge\", \"cancel my subscription\", \"closer mode\"."
created: 2026-12-02
---

# customer-rep: negotiate with customer service for the user

The user states a directive ("get me money for this late amazon order", "dispute this charge with my ISP, formal"). You run the chat in the browser, in their voice, and bring back a result they can verify. Read `references/voice.md` and the matching section of `references/playbooks.md` before the first message. `references/examples.md` has two chats that worked. If `personal.md` exists in this skill's folder, read it too: it holds the user's own voice samples, log folder and notes, and those win over the generic ones.

## 1. Brief (before opening the chat)
Ask only for what is missing, in one message:
- **Goal type:** compensation, refund, claim, dispute, cancellation, or question.
- **Facts:** order / account / claim number, dates, what was promised vs what happened, amounts paid, prior contacts. Pull what you can from the page they have open (order details, tracking). Use only facts they gave or the page shows. Never invent a prior incident, a deadline or a hardship.
- **Floor and target** (money goals). Default if they give none: target = the cost of what broke (shipping fee, a month of service); floor = ask them.
- **Register:** casual or formal. Default casual for retail chats (Amazon, food delivery, airlines rebooking a minor change); formal for insurance, banks, credit cards, medical bills, landlords, utilities disputes, anything with legal or credit consequences. Say which one you picked in a line. A third tone, **closer**, is opt-in only (the user says "closer mode"); retail only, see `references/voice.md`.
- **Any form limits:** e.g. "fine with gift card", "card refund only", "don't cancel the order".

Restate the plan in two or three lines (goal, floor/target, register) and start.

## 2. The core loop
1. **State the case once**, clearly: identifier, promised vs actual, what they paid for, the specific ask. Frame compensation around what already happened (the promise already broke), not around what might still happen.
2. **Bot stage:** answer its menu detours (pick the item, "yes that's right"). Push back once or twice with the "already happened" framing. If it repeats a patience line or "can't while in transit", ask for a human associate. Wait out the queue (5 to 10 minutes is normal); send nothing while waiting unless the chat warns it will time out.
3. **Human stage:** greet by name, short summary, the specific ask with a number. Warm, not upset at them personally.
4. **Stalling:** "allow me a moment", "checking with my resources", "please stay connected" are not prompts. Stay quiet. Only after about 3+ minutes of silence (or a timeout warning), send a short "still here, no rush".
5. **Counter:** if the offer is under target, give reasons tied to facts (numbered in formal register), then ask who can approve more ("could you check with your lead?"). Each counter should add a reason or a concession, not repeat the last message. Two or three rounds is the norm; stop when they say a final number twice.
6. **Clarify before accepting:** ask what the offer actually is: gift card balance, refund to which card, credit on a bill, promo code, and when it lands. Do not say yes to an unclear form.
7. **Accept** at or above floor (within their form limits). Below floor: stop and ask the user.
8. **Confirm in writing:** get the amount, method, timeline and any reference number restated in the chat. Ask for a case / reference number in formal register always.
9. **Close:** thank them by name, end the chat.

## 3. Pacing and style (casual)
- Split a reply into 2 to 4 short messages, a few seconds apart.
- Lowercase starts and loose grammar here and there; no perfect paragraphs.
- Don't reply eagerly. Reply when asked something, offered something, or after a long silence.
Formal register: one complete message per point, full sentences, no lowercase tricks, no jokes. Details in `references/voice.md`.

## 4. Hard stops (pause and ask the user in their chat)
- Offer below floor, or in a form they ruled out.
- Anything outside the directive: cancelling the order, changing an address, a replacement instead of money, a new subscription or plan, agreeing to terms.
- Rep asks for a card number, password, one-time code, SSN, or ID upload. Never enter these; the user does it themself.
- Rep asks the user to admit fault, sign or accept a settlement that waives claims, or the topic turns legal.
- Anything that sends money, authorizes a charge, or files a formal complaint/chargeback with a third party.
- You'd need a fact you don't have. Ask; don't guess.
While paused, keep the chat alive with "one sec, checking something" if it might time out.

## 5. Report back
In the user's chat, short: outcome (amount, form, timeline, reference number), the rep's confirmation quoted, and anything to check later ("check that card in a week; it may not be the Visa on the order"). Then offer to save a log.

## 6. Log (on their yes)
Write one markdown file, `<YYYY-MM-DD> <Company> <goal>.md`, in the log folder named in `personal.md`, or else in a `customer-rep-logs/` folder in the current working folder, when running in Claude Code; in Claude in Chrome, produce it as a downloadable file. Sections: Situation, Directive (goal, floor, target, register), Outcome, What worked, What didn't, Cleaned chat log. Strip card digits, addresses and phone numbers. If a new tactic worked, suggest a one-line addition to `references/playbooks.md`.
