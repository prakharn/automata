# Automata — the full guide

← [Back to the README](../README.md)

A chat workspace with Clanker, your space-noir companion. Every conversation opens on a
summary and a timeline, with the full transcript one click away. Each chat has a notepad
Clanker reads, related chats are suggested (and only linked when you accept), and a
knowledge graph ties topics and decisions back to the exact messages they came from.

Runs on your PC. Works from your phone over Wi‑Fi or Tailscale, and keeps working on the
phone with the PC switched off ("away mode").

## Start it

On Linux, run `python3 automata.py` in this directory. For Learn voice, flashcards and Claude, create a virtual environment with
`python3 -m venv .venv`, install `.venv/bin/python -m pip install -r requirements.txt`
and start with `.venv/bin/python automata.py`. Other routes use the Python standard library.

If Zen reports repeated `eglSetDamageRegion` errors on Linux, launch with
`python3 automata.py --chromium` to open the same local database in an installed Chromium browser.
Browser preferences and drafts are specific to each browser. To use an already running
server, open <http://localhost:8785/> in Chromium.

If elements flicker or disappear across browsers, stop the server with Ctrl+C and run
`python3 automata.py --software`. This starts Chromium with GPU acceleration disabled in
a dedicated profile under the data folder. Chats and courses use the same database.
Drafts and appearance settings stay in each browser profile. The reactive core stays
animated at a lower canvas resolution. Software rendering can use more CPU.
This workaround cannot resolve GPU memory exhaustion elsewhere on the desktop.

On Windows, double-click **`Start Automata.cmd`**. The first run creates a Python environment in `.venv`
and installs the dependencies. Automata then opens in your browser at
<http://localhost:8785>. Close the window to stop it.

Needs Python 3.10+ (python.org). Options: `Start Automata.cmd --port 8795 --no-browser --data D:\AutomataData`.

## Code

Open **Code** beside **Workspace** on the host PC. Choose **Connect project** and
enter the absolute path to a local folder. This updates the shared Workspace folder
and file access. Select a model route you trust with the project. Tool results,
including file contents, go to that model. Tasks stay associated with their folder.

Type `/` in the composer. Choose a command with the arrow keys and Tab, or type it directly.

- `/goal Fix the checkout bug` saves an objective for future turns. Edit or clear it from Goal.
- `/plan` investigates without file changes or commands. The checklist is editable.
- `/build` works through the plan. The model can mark completed steps, and you can correct them.
- `/review` requests a read-only review. `/test` runs the project check and reports the result.
- `/diff` shows the last 30 recorded file changes and command outputs.
- `/new`, `/project`, `/model`, `/permissions`, `/compact`, `/stop` and `/help` manage the session.

Build supports project search, paged reads and exact text replacements in UTF-8 files
up to 1 MB. Edits apply automatically by default. Enable **Require a diff review**
under **Settings → Tools & context** to inspect each change first. Plan and Review
leave project files alone. Goals, plans and change history stay in the local database.

### Test and repair

With a writable project connected, Code checks saved edits automatically. Give
**Project test command** one direct command such as `python3 -m unittest discover -s tests`,
`.venv/bin/python -m pytest -q`, or `npm test`. Leave it blank to use a recognized
test command from your command list or detect common Python, Node, Rust and Go layouts.
If you have a restricted shell list, automatic selection uses that list. Set the test
command directly for custom runners or projects with multiple suites.

Project commands run as your account from the project folder, with a two-minute
timeout, independently of general shell access. Tests can execute project scripts
and change files. Check the runner when connecting a new project. Stay local blocks
host test commands. On Linux with bubblewrap, Automata can check a standalone Python
file in isolation when there is no applicable project command.

After a failure, Code sends the output back to the model for up to two repairs and
rechecks the saved changes. A passing run only covers the cases executed. Open the
answer activity or **Changes & checks** to inspect failures and reruns. Turn off
**Run checks after edits and repair failures** to disable automatic verification.
You can still request the configured project check with `/test` in Build.

## Learn

Open **Learn** on the host PC, create a course, and choose a source type before uploading
a batch. Select a file name to check its extracted text. PDF extraction needs Poppler
(pdftotext and pdftoppm), and image or scanned-page recognition needs Tesseract.
The bundled English language data is from tessdata_fast under Apache 2.0.
DOCX and PPTX extraction uses paragraph text. Paste any missing formulas or diagrams as notes.

Enter assessment scope and select a model route. Generation sends course text to that route.
Large courses are indexed in sections. Study data and extracted text live in the local SQLite
database, separate from chat JSON exports. Back up the database to preserve courses.

**Let Learn find the material.** With a connector that offers course files (see Connectors below),
type a course name or code on Learn's home page and choose **Find my material**, or tell the assistant
"make a course for Topology". Learn searches your LMS, Classroom, mail and the Drive folders you added
under **Drive folders and checks**, imports what matches, reads the exam dates and builds the map.
Course names, codes and initials ("OOP") all work. Notices, mark lists and files that are already
there are left out.

**Linked sources** in Materials lists what a course is connected to. **Files** shows everything in a
source so you can pick by hand, **Pick a course** and the Drive link box add one, and **Look for more**
searches again.

**Calendar.** Exam dates come from handouts, posts, mail and LMS due dates. Plainly worded dates are
read on this PC without a model. A model reads the rest, and a date counts only if the text it quotes
really says it. Click a date to see that quote, change it or remove it; checks never overwrite a date
you changed. **Download .ics** opens in any calendar app, and **Copy exam dates to Google Calendar**
keeps a calendar named "Automata exams" up to date. Check important dates yourself.

**Updates.** While Automata is open it checks every 6 hours (you can change this) for new posts, mail,
files and moved dates. You get a desktop notification, a count on the Learn button and a list on
Learn's home page, plus a reminder a week and a day before each exam. New files are only listed unless
you turn on **Add new files to my courses by themselves**. Posts and mail go to a cloud model only if
you allowed that for the connector.

**Important mail.** Turn it on at the top of Learn's home page (it needs a connector that reads mail).
Every check then sorts new inbox mail into **needs action**, **good to know** and **ignored**, starting
with the last two weeks. Deadlines of mail that needs action go on the calendar, and only that mail
sends a notification. Automata only reads: it never sends, deletes or marks mail, and it keeps a
summary, not the text. **Done**, **No action needed** and the buttons under the other headings correct
it, and later sorting takes your corrections into account.

Your model for checks does the sorting if it may read mail: a trusted local route always, a cloud
route only when you allowed that for the connector, because the text then goes to its provider.
Otherwise, or when the model fails, simple rules on this PC do it and the model has another go at the
next check. A deadline counts only if the mail's own words say it. Mail that speaks for your college
but was sent from another domain gets a warning and is never listed as needing action. Sorting makes
mistakes, so still look through your inbox.

**Watched folder.** On Learn's home page, open **Watched folder**, enter a folder such as
`~/Downloads/h4u` and choose **Watch folder** (it's made if it doesn't exist). Papers, handouts and notes
you save there join the right course within about a minute. The course comes from its code or name in the
file name (`CSF211_midsem_2024.pdf`), then the subfolder, then a course code near the top of the text. Files
that fit no course, or several, are listed there with a menu to choose one or leave them out; if you make
the missing course later, its waiting files join by themselves. The files themselves are never moved or
changed, a file saved again replaces its older version, and text that's already in the course isn't added
twice. Choosing a file's type (past paper, handout, notes) uses a model only when it runs on this PC;
otherwise it goes by names. After new files arrive, rebuild the course map to include them.

**Checks while Automata is closed (Linux).** `python3 automata.py --check` gives due reminders, runs a
check if one is due, and exits. It does nothing while Automata is open. Start it from an hourly timer;
how often courses are really checked is still the setting above. With systemd, put an
`automata-check.service` and `automata-check.timer` in `~/.config/systemd/user/`, then use:

```bash
systemctl --user list-timers automata-check.timer          # when it runs next
journalctl --user -u automata-check.service -n 20          # what it did
systemctl --user disable --now automata-check.timer        # turn it off
```

If a text needs a model to read its dates and the model isn't running, it is kept for the next check.

**Ask AI** is on every Learn page and knows what you are looking at. Ask it to explain something, or
to change topics, cards, problems, assessments, sources or dates. Each change is listed under its
reply, and **Undo** reverts the latest one without touching reviews or answers you gave since. Very
small local models (around 3B) can answer but often fail at making changes. On a phone the assistant
and calendar work, but searching sources needs the PC.

Learn reads the course's assessments from the evaluation scheme in the handout (for example
Midsem, Finals and a lab exam); without one it uses Quiz, Midsem and Finals. If the plan changes,
describe it under Assessments in Materials ("Quiz 2 is cancelled") and Apply change: the model
updates the assessments, coverage and topic odds without rebuilding the map. Changes saved before
the first build are read with the handout.
The model estimates the chance of each topic appearing at least once for each assessment.
Use the map to open a topic, generate practice, and self-grade against worked solutions.
Practice follows the selected exam’s question mix. For written problems you can type, send
a photo to a vision-capable route, or record an answer. Voice input uses the local English
Vosk small-en-us-0.15 model (Alpha Cephei, Apache 2.0). Check the transcript before submitting.
Spoken feedback uses a local browser voice or espeak-ng. Follow-ups use the course model.
The stat wheel plots solved attempts divided by scored attempts. Both skip reasons are separate.
Flashcards use the FSRS scheduler with its default retention. Install requirements.txt in
the Python environment that starts Automata to enable ratings.

## Tools and attachments

On the host PC, open **Settings → Tools & context**. Guardrails default to **Off**.
Existing saved choices take precedence. Enabled tools run without prompting. Select
**Ask before each action**, **Read only** or **Block tools** to change this behavior.

Choose a folder for files, enable public HTTPS reads, or turn on general shell access.
An empty command list allows any direct command when the shell is enabled. Enter one
exact command per line to restrict it. Commands run as your user and can affect files
outside the project. File contents and tool results go to the selected model. Stay local
disables external web requests and host commands. Web reads use curl and PDF extraction
uses pdftotext.

**Full terminal.** Tick **Full terminal** to let Clanker run any bash command (PowerShell on
Windows) in any folder: pipes, scripts, moving and copying files, installing programs. The
command list doesn't apply to it. It is off until you turn it on. A command can run for up to
ten minutes, and Stop ends it. For `sudo`, a window on this PC shows the command and asks for
your password. The password goes straight to `sudo`; the model never sees it. Cancel the window
to refuse. On Linux this needs zenity, kdialog, rofi or an ssh-askpass program. Variables whose
names look like keys, tokens or passwords are removed before a command runs. With guardrails
**Off**, everything except the sudo password happens without asking, including deleting files.
Choose **Ask before each action** to see each command first. Stay-local chats, **Read only**,
**Block tools** and requests from a phone can't use it.

**Long files.** Clanker sees a whole file or attachment when it fits in the model's context
window. For a longer one it gets as much as there is room for and can:

- search it, with every match shown next to its page or line number;
- open exact pages (`40-45`) or lines (`200-450`);
- read all of it for a question. Automata goes through the file piece by piece with the same
  model, collects notes with page or line numbers, and answers from those. The reply shows
  "Reading the whole file · 3 of 12". This makes one model request per piece, up to 60, so it
  takes longer and uses more of a paid model.

Files on disk can be text, code, PDF, Word or PowerPoint, up to 100 MB.

**Reading PDFs on the web.** The web tool reads PDF links (papers, manuals, reports) as well
as pages, up to 30 MB. The text comes with `[p. N]` page marks and in parts, so Clanker can
jump to a section with `find`. Scanned PDFs have no text layer; download them and attach them
instead, where OCR reads them.

**Making PDFs.** Ask for something "as a PDF" (a report, cheat sheet, letter, study plan) and
Clanker gets a `pdf` tool. It writes the document in Markdown; Automata lays it out on A4 with
headings, lists, task boxes, tables, quotes, code blocks, clickable links, page breaks
(`\newpage`) and page numbers, and the reply links to it. Open it in the browser or use
**Download** in the reply's activity list. Files are saved in the data folder under `files/`,
reachable only from this PC or a paired phone. The PDFs use the standard Helvetica and
Courier fonts, which cover Western European languages; other scripts and emoji show as `?`,
and Clanker is told when that happens. The tool needs no approval: it only writes new files
into Automata's own data folder.

**Connectors (MCP).** Connect a program on this PC that speaks the Model Context Protocol under
**Settings → Add-ons → Connectors**. Enter a name and the command that starts it, such as
`python3 ~/my-connector/server.py`. Its tools appear in PC chats as `name.tool`.
Automata keeps the tool list from when you connected; use **Refresh tools** after updating the
program. The guardrail mode applies: Off runs tools without asking, Ask shows each call first,
Read only offers only tools the program marks as read-only, and Block tools turns them off. Stay
local, Code and phone chats can't use connectors. They work with trusted local models unless you
allow cloud routes for that connector, which sends tool results to that provider. A connector
runs as your user with your file access, so add only programs you trust. It doesn't get
Automata's environment variables; to pass one, start the command with `env NAME=value`.

Connector data such as mail is written by other people and could contain text meant to steer the
model. Once a reply has read any, Automata asks before that reply goes online, runs a command,
changes a file or uses a connector tool that isn't marked read-only, even with guardrails Off. To
turn this off, clear **Ask before risky actions after reading connector data** under **Settings →
Tools & context → Guardrails**.

**Signed-in sites that need an open window.** Some sites, such as PeopleSoft student portals, end
the session when their window closes. Open the site under **Settings → Tools & context → Website
sessions**, sign in, go to the page you want and leave the window open. Then use the bare address,
such as `/session https://portal.example.edu/ list my classes`: Automata reads the page you have
open, including its frames. A longer address opens that page instead.

**Let Automata use a website.** In a PC Workspace chat, type `/use https://example.org` and what you
want, such as `/use https://example.org find the 2025 opening hours`. Automata opens the site in a
Chromium window you can watch, then reads pages, presses links and buttons, searches and scrolls,
up to 25 steps per request (12 with small models). Once a site has been opened, its name is enough:
`/use example …`. A name or bare address carries on from the page that window shows. It needs web and
browser access, a chat that isn't set to Stay local, and page text goes to the selected model.

- **Signing in is yours.** When a site wants a sign-in, Automata stops. Sign in in that window, then
  ask again. Passwords, codes and card fields are never read or filled.
- **It asks first**, even with guardrails Off, before sending a form, filling a field that isn't a
  search box, or pressing something that looks like it changes something, such as Submit, Save, Share,
  Delete or Accept. This goes by the button's label and form, so keep an eye on the window. With
  guardrails on Read only it refuses those steps.
- **It stays on that site.** Links elsewhere come back as addresses for you.
- **PDFs** that open are read, and a copy is linked in the reply, three per request at most.
- **It respects the site's rules.** Automata reads robots.txt first and won't browse sites that turn AI
  tools away. If a bot check appears it stops, and you can carry on yourself in the window.

**Private search.** With no search server set, the search tool asks DuckDuckGo, then
Wikipedia. For your own SearXNG, run `docker compose up -d` in the `searxng/` folder and set
**Search server** to `http://127.0.0.1:8888`. The included settings turn on Brave, Bing and
Yahoo (this SearXNG version enables only engines that usually refuse automated searches),
enable JSON output, prefer English results (change `default_lang`), and listen on this PC only.

Use **+** to attach UTF-8 documents, searchable PDFs, photos or videos. Videos contribute six
frames without sound. Photos and frames need a vision model. Automata saves those JPEGs locally
for retries and sends them on the attached turn. JSON chat exports include only their labels.
Document text becomes part of the transcript.

Use the chip-shaped button beside **+** to inspect estimated context usage. Manual compaction
keeps recent messages and matches words from the latest question against earlier turns.
It only searches the history allowed by your message limit and privacy settings. Oversized
tool results can also contribute a labeled excerpt. Auto-compaction applies this
when the selected percentage of the input budget is reached. Clear manual compaction and turn
off auto-compaction to return to your regular history settings.

## Explore the workspace

- Drag the core to rotate it. Click or press Enter on the core to separate the shell and reassemble it.
- In a chat, the core stays in view as you scroll. It opens when a model streams thinking, then
  pulses with incoming answer text. The activity bars show how much text just arrived.
  Choose Settings → Appearance to switch palettes or reduce motion.
- The core follows the browser refresh rate. On supported browsers a dedicated worker
  draws directly to the canvas. If the worker is unavailable, drawing continues on the main thread.
  Only one frame can be in flight. While generating, Automata gradually reduces particle density
  and updates the inner texture less often, keeping camera and shell motion uncapped.
- Open `/?fps=1` or `/?software=1&fps=1` in the software profile to see completed core
  draws per second. The browser and monitor can present fewer frames than the core draws.
- Open **Settings → Memory → Open knowledge graph**. Move **Depth** to separate chats, topics and decisions in perspective.
  Select any node to trace it to its sources.
- Use Ctrl+K to search chats. Drafts can be written before a route is configured.
- All motion and geometry run locally. Fonts and scripts are bundled for offline use.

Automata runs on port 8785 by default. Set `AUTOMATA_PORT` or `AUTOMATA_DATA` to change the port
or the data folder. Settings → Data imports Automata exports, including ones saved under the app's old
name, Engram.

## Add a model route

**Model routes** (top right) → **Add a route**. A route is where replies come from:

| Type | Use for | Address |
|---|---|---|
| **Ollama** | models on this PC (`ollama pull llama3.1`) | `http://127.0.0.1:11434` (default) |
| **Claude** | Anthropic API, key from console.anthropic.com | default |
| **OpenAI-compatible** | OpenAI, OpenRouter, LM Studio, Groq, vLLM… | the server's `/v1` URL |

Use **List models** and **Test** before saving. For Google AI Studio (Gemini), pick
OpenAI-compatible with the address `https://generativelanguage.googleapis.com/v1beta/openai`.

**Model picker:** click the route/model chip under the message box to switch this chat to any
model from any route (it lists what each server offers; search to filter). The route's own model
stays its default for other chats. Switching is always manual. Automata never falls back to another route on its own.
Claude routes default to `claude-opus-5-5`, and for models that support it Automata turns on
Anthropic's server-side refusal fallback, so a declined request is retried on a model that can
answer instead of stopping.

**Small models** (about 4B parameters or fewer, judged from the model's name such as `qwen3:1.7b`
or, for Ollama, from the server) get a short system prompt instead of the full writing and accuracy
rules, and skip the review pass, the swarm and search planning. They also get at most four tool calls
per reply. Thinking has a budget: if a small model thinks for more than about 3,000 tokens before
answering, or any model starts repeating itself, Automata stops the thinking and asks once more with
thinking turned off, so you get an answer instead of an output-limit error. A model whose name
carries no size (`mistral`, `unbound-1.4`) is treated as a normal model.

## Swarm

On the host PC, select a trusted local model in **Workspace** or **Code** and
click **Swarm** before sending a message or retrying a reply. The chat model
assigns tasks to an analyst and a solver. A critic checks their proposals,
then the chat model writes one answer using its normal tools and answer checks.
Open the activity list under the answer to see the roles, models and any failures.

**Settings → Swarm** controls when the team runs and which models it uses.

- Each role defaults to the current chat model. To delegate to a smaller model,
  start it on a local server, add it under **Model routes**, then select its
  route for the analyst, solver or critic. Two routes can use the same server
  with different model IDs. Use **Test** to check that each model is available.
- Leave parallel execution off for a single GPU. Enable it for two independent
  servers or a server that can process concurrent requests efficiently. Only
  the analyst and solver run concurrently. A Swarm turn adds up to four model
  calls and can take longer. Exact calculations can still finish locally.
- Automatic selection is off by default. Enable it to use the existing difficulty
  checks. With Auto enabled, click the composer button to cycle through forced
  Swarm, a single model, and Auto. The override lasts one reply.
- Workers receive bounded text excerpts from the current task and recent chat,
  including inline file text, Code goals and any automatic web lookups. They
  have no tools or images. The final chat model retains the normal permission
  checks. If a worker fails, the coordinator uses the available results.
- Swarm requires trusted local routes. Deep Research and full-chat regeneration
  use their own workflows. Swarm can still miss errors, especially when all
  roles share one model.

## How it works

- **Summary and timeline.** After each reply, Automata asks the chat's own route for a short
  summary (from both sides of the conversation), a title, a timeline of key moments, topics
  and decisions. Every timeline entry links to its source message; **Back to timeline**
  returns you where you were. Rename a chat to stop automatic titles.
- **Notepad.** Saved as you type. Clanker gets it with every reply in that chat. Notes also
  feed topics in the graph.
- **Related chats.** When two chats overlap, a suggestion appears and stays until you
  **Link timelines** or dismiss it (dismissals can be undone). Nothing from another chat is
  sent to a model until you link it; after that, the linked chat's summary and timeline join the
  context. **Unlink** reverses it; both chats always stay intact.
- **Rename, delete, group.** Every chat in the sidebar has a ⋯ menu (or right-click it): Rename,
  Move to group, Link with…, Select several, Delete. The select button (top of the list) or
  Ctrl+click picks several chats to group, ungroup or delete at once.
- **Groups and merged timelines.** Groups are folders in the sidebar (the folder button makes one).
  Open a group to see every key moment of its chats on one merged timeline, colour-coded by chat, or
  side by side. Grouping is just organisation; **Link all** on the group page makes its chats share
  context with Clanker.
- **Knowledge graph.** Chats, topics and decisions, each connection with its source message
  or note.
- **Live status and thinking.** While a reply is on its way, a pill shows *Waiting for <route>*,
  *Thinking* or *Writing* with a timer, and says so when a busy server is being retried. Models that
  reason before answering (Claude, Gemini, DeepSeek, Qwen, gpt-oss…) show it in a collapsible
  *Thinking* block above the reply ("Thought for 12s"); it is saved with the chat and never sent back
  to the model. Turn it off in Settings → Replies.
- **Busy servers.** When a provider answers 429 or 5xx ("high demand"), Automata retries up to four
  times with growing waits before showing the error.
- **Replies that come back empty.** If a model sends only thinking and no answer, Automata asks once
  more without thinking. Errors say what happened (cut-off stream, safety filter, length limit), and
  the raw response of the last failed reply is saved as `last-failed-reply.log` in the data folder
  (API keys are never written there).
- **Stop / Regenerate / Delete / Copy** on messages; replies keep streaming in the background if
  you switch chats, and every open window (PC or phone) updates live.

## Export and regenerate chats

On the PC, open **Chat options (···)** in a chat or beside its name.

- **Export chat** downloads a Markdown transcript, a PDF of the transcript, or an Automata JSON backup.
  Markdown preserves the message text, code and equations. It omits the notepad,
  separate attachments, thinking and tool activity. Text pasted into a message is included.
- **Select several → Export** downloads one JSON file with the selected chats and
  their shared links. **Settings → Your data** also has Export all chats and Import
  a backup. Imports skip existing chat IDs and accept files up to 100 MiB.
  JSON files can contain sensitive material, including saved thinking, notes,
  extracted document text and JPEG frames. They do not contain model credentials.
- **Regenerate entire chat** creates a separate Workspace chat using the current
  model, group, Stay local setting and saved notepad. Each user prompt and its stored
  attachments are added in order. The new replies supply the conversation history.
  External chat links, previous answers and Code task state are left behind.
  Normal model costs and web permissions apply. Workspace files and shell commands
  are disabled during regeneration. Use **Stop** to keep a partial copy. An error
  stops the remaining turns. The original conversation stays intact.

## Reading replies

Automata adapts explanations to your background. When a result needs justification, it
starts from the relevant definitions, shows the intermediate steps and explains why
each follows. If you lose the thread, try “How did you get from step 2 to step 3?”
Auto recognizes these follow-ups on trusted local models and checks for gaps. There
is no default word target. You can still ask for a brief answer or just a hint.

In chat, use blank lines for paragraphs or two trailing spaces for a deliberate line
break. Formulas in `$...$`, `$$...$$`, `\(...\)` or `\[...\]` render with the same local
math renderer as Learn. Use backticks for literal code. **Copy answer** keeps the source
Markdown, including the original equations.

Long replies that reach the model's output limit continue automatically in the same message,
up to four times (not in Code, research or after a tool ran). If a reply is still cut off, it
is kept rather than marked as failed: choose **Continue** under it, or say “continue”, and the
model picks up where it stopped instead of starting the answer again.

**Stats**, next to Notepad above a chat (and at the bottom of Code's side panel), shows where
replies run, an estimate of how full the context window is for the next request, and the
timings and token counts recorded for this chat's replies: steps, output speed, time to the
first token, model and tool time, cache hits and output tokens. Token counts appear when the
provider reports them; otherwise speed and output are estimated from the text.

## Answer quality

In **Settings → Replies → Answer checks**, choose how much extra checking you want
for chat and Code answers on this PC. Each review uses the same model and route.
The draft streams first. A revised answer replaces it in the same message.

- **Auto** is the default. On trusted local routes, a quick check of the question and recent context
  selects Thorough for tasks like proofs, multi-step calculations and decisions with
  competing constraints. This check uses English wording and math symbols, makes no
  model call, and can misjudge difficulty. For simple definitions and greetings in new
  chats on local Unbound routes, Auto skips additional thinking unless you chose a reasoning
  effort. Simple requests skip review unless the answer contains substantial fenced code,
  a citation or syntax issue, unequal arithmetic expressions or a missed format constraint.
  Checks cover raw JSON, explicit word limits
  and exact bullet counts. An answer gets at most one review.
- **Fast** keeps the local format and syntax checks and skips the second model call.
- **Thorough** asks for a second pass on answers, including on cloud routes. It
  defaults to high effort when thinking is enabled and no effort was selected.
  Allow extra time and token usage. Deep research uses its own source review.

In ordinary chat, Auto and Thorough on trusted local routes also look for specialist
questions and short follow-ups to uncertain claims. The model checks the original inputs,
the method and any conflicts with earlier answers. With web access enabled, Automata can
ask the local model for search keywords and try opening two results from different sites
before drafting. When tools run automatically and enough context is available, the
two pages load in parallel. The model can request further pages within the usual tool limit. This
costs extra time. Expand the activity below a reply to see the queries and pages.

Web searches send keywords to search providers. The usual approval settings apply.
Use **Stay local** to prevent web access. When evidence is missing, Automata asks the
model to identify the gap and avoid unsupported conclusions. The routing uses a
[common English word list](https://github.com/david47k/top-english-wordlists) and
can miss familiar-looking terminology or overestimate the difficulty of a typo.

With tools unlocked, Automata also checks standalone exact numerical equalities in
answers using rational arithmetic. It skips approximations, variables and unsupported
notation. If a calculation still fails after review, the reply includes a warning.

For standalone arithmetic, try “What is 17.5% of 860?” in a fresh chat on the host PC.
Automata can answer supported expressions directly with exact arithmetic. In follow-ups,
ask for just the result to use this shortcut. Requests for explanations still go to the model. In
multi-step math questions the model can request a calculator for fractions, powers,
remainders, combinations and factorials. Calculator requests follow your approval settings.
Locking tools disables both paths. Code tasks and Deep research use their own tools.

Automata checks up to eight fenced examples per answer. It parses Python and JSON,
plus JavaScript on systems with a standard Unix Node installation. It also checks
supported file changes before writing them and asks the model to fix new syntax
errors. Checks skip sources over 64,000 characters. Snippets may require surrounding
code or a different runtime.

For eligible coding requests in local Workspace chats, Auto and Thorough can
also generate assertions for a single Python function block. On Linux with
bubblewrap, the isolated runner tests the final answer and reuses the same cases
for up to two repairs. A replacement must pass those checks. The sandbox has
no project files or network access. Generated tests can miss requirements, so
Automata labels them separately from project suites. Fast skips this extra step.

Model review can miss errors. Automata reports incomplete streams and flags Markdown
links it didn't open in that reply. It checks some long, directly cited quotes against
the retrieved text. Unresolved check failures appear above the draft and are flagged
in subsequent chat context. Opening a page doesn't establish that it supports a claim.
Automatic output length uses the available space in a configured local
window, up to 16,384 tokens. Explicit output limits still take priority.

## Personal memory

Try “My name is Sam. I prefer short answers.” Start a new chat and ask “What do you
remember about me?” Later, “Actually, call me Alex” updates the name. You can also say
“Remember that weekends are for climbing” or add a memory in **Settings → Memory**.

Learning and recall start enabled on the host PC. Automata checks short, new Workspace
messages for common details. Existing summaries can pick up other lasting details by
quoting your typed text. This adds no separate model request. Old messages, file contents,
assistant replies and Code tasks are excluded from automatic learning. Recognition is
best effort, so check important details in Settings. Avoid entering secrets.

- **Settings → Memory** lets you review, edit or forget entries and switch learning and
  recall on or off independently. The local database holds up to 100 entries. Each reply
  uses up to 12, prioritizing your name, answer style and matches to the latest message.
- Deleting a source message or chat removes memories learned from it. Forgetting a memory
  leaves transcripts, previous answers and the manual **Clanker → About you** field intact.
- Saved memories go directly into trusted local reply prompts by default. Sharing them
  with other routes requires turning on the cloud option. Memories learned in **Stay local**
  chats are only recalled in other protected contexts, including the original chat.
  Ordinary chat history and summaries still use their configured routes, so use **Stay
  local** for private conversations. The memory list stays out of chat exports and away mode.

### Your profile
A model reads your chat summaries and saved memories and writes a short profile of you: what you
study and work on, your level, tools and how you like answers. Learn, chats and Code use it as
background so answers fit you. Find it in **Settings → Memory → Your profile**, where you can read,
edit, rebuild or clear it; your edits are kept when it is rebuilt unless newer chats show a change.
- It is written with the summary route (or the default route) and follows the memory rules: off
  when **Use saved memories** is off, and only sent to cloud routes when sharing is turned on.
- **Stay local** chats, and chats that carry their material, are never read for it.
- It refreshes automatically at most once a day, after a chat summary, while **Learn from new
  chats** is on. Like saved memories, it is only used for requests made on this PC.

## Privacy: chats that stay local

Any chat can be set to **Stay local** (chat ⋯ options). A stay-local chat is only ever sent to a
*trusted local* route: routes on this PC (`localhost`, `127.0.0.1`) always are; a route on your own
network, Tailscale or an unknown host only when you tick **Trusted local route** on it; a known cloud
provider never. This holds for every request: replies, automatic and manual summaries (a cloud summary
model in Settings is skipped for these chats; with no trusted route their summary waits), linked
context (a protected chat's title, summary and timeline never go into a cloud prompt, and replies that
drew on it are tracked and left out too), and the phone's away mode (sending pauses until the PC is
back; you can start a fresh cloud chat or explicitly let that chat use the cloud). New chats that start
on a trusted local route stay local by default (Settings → Replies).

## Long chats

Summaries read the whole conversation in sections (about 16,000 characters each; long messages are
split into parts, never clipped). Only sections whose text changed are re-read, results are merged
per section without duplicates, and coverage only counts what was read successfully. If a section
fails, the chat says the summary is incomplete and how much it covers, keeps the previous view, and
the next try fills only the gap. Every timeline item cites a message the model actually saw.

## Settings

- **Appearance** (per device): dark, light or match-system theme; eight ready-made palettes; your
  own background, text, theme and second colours (everything else is mixed from them, and coloured
  text is adjusted so it stays readable); any installed font; interface size (Auto grows it a little
  on very large screens); reduce motion.
- **Banner** (shared by all devices): Clanker's art, your own image (PNG, JPEG, WebP or GIF up to
  12 MB), a colour gradient or nothing; beside the title or full width; compact, regular or tall;
  and a focus point to keep the important part in view.
- **Clanker:** personality, plus *About you*, which Clanker keeps in mind in every chat.
- **Replies:** route for new chats, reasoning effort, temperature, longest reply, how much history is
  sent, Enter or Ctrl+Enter to send, message times and model names. Settings a model doesn't
  support are skipped for that model (current Claude models don't take temperature).
- **Summaries:** turn automatic summaries or automatic chat names off, or write all summaries with
  one cheaper model.
- **Your data:** export a backup and import one (existing chats are left alone).
- **Shortcuts:** Ctrl K search · Ctrl Shift O new chat · Ctrl , settings · Alt S / T / N / G summary,
  transcript, notepad, graph · Esc stops a reply or goes back.

## Phone access

Settings → **Phone access** → turn it on. Automata opens a second port (8786) for your network
and shows pairing links. Open one on your phone once (it sets a private cookie); treat it like a
password. **Make a new link** unpairs every device. Windows may ask to let Python through the
firewall: allow it on private networks.

- **Home Wi‑Fi:** use the `192.168.x.x` link.
- **Anywhere, privately:** install [Tailscale](https://tailscale.com) on the PC and phone and use
  the `100.x.x.x` link. For HTTPS (needed for the next section), run `tailscale serve --bg 8785` on
  the PC and open `https://<pc-name>.<tailnet>.ts.net/pair?code=<code from Settings>` on the phone.

The phone uses the PC's chats, notes and routes (including Ollama), so the PC must be on.

## Away mode (PC off)

On the phone: Settings → **Away mode** → add a cloud route (Claude or an HTTPS
OpenAI-compatible server) with a key that is stored only on that phone. Automata keeps a copy of
your chats on the phone. If the PC can't be reached, the phone keeps working from that copy:
read everything, chat (straight to the cloud provider), edit notes, link or dismiss suggestions,
start new chats. When the PC is back, everything syncs: messages are merged, link decisions
apply, and a note edited on both sides keeps both versions. The PC then updates summaries with
each chat's own route; a chat started while away has no PC route yet, so pick one for it and its
summary catches up.

Opening Automata cold with the PC off needs the app installed from an HTTPS address (the
Tailscale setup above). Then add it to the home screen. Over plain Wi‑Fi, away mode still
works for a tab that's already open.

## Your data

The SQLite file lives at `.data/automata.db` beside the script on Linux and `%LOCALAPPDATA%\Automata\automata.db` on Windows. (Installs from before the rename keep using their existing `engram.db`.) Keep a backup before moving or removing your checkout. API keys stay in that database
and are never sent to the browser or other devices. Settings → **Export all chats** saves a JSON
copy (without keys, with each chat's Stay local setting). Background summaries use each chat's own
route unless you pick a summary model in Settings; chats that stay local only ever use trusted local
routes. Note edits and phone syncs carry ids, so a retried request is applied once, and the phone only
clears changes the PC confirmed; anything the PC couldn't apply is listed under Settings → Away mode.

## Development

```
.venv\Scripts\python -m unittest discover -s tests -v
```

The tests run the real server against `tests/fake_provider.py`, a fake that speaks the
Ollama, OpenAI and Anthropic wire formats (the Claude path goes through the real SDK).
Run it standalone with `python -I tests/fake_provider.py 9911` to try the UI without a model
(route address `http://127.0.0.1:9911`, key `test-key`).

```
automata.py             entry point
core/server.py        HTTP API, streaming, background summaries, pairing, sync
core/providers.py     Ollama / OpenAI-compatible / Claude (anthropic SDK)
core/analysis.py      summaries, timelines, topics, suggestions, graph, prompts
core/swarm.py         task assignment, worker routing and critique
core/verification.py  project tests, generated checks and repair feedback
core/store.py         SQLite storage
core/samples.py       the four sample chats from the prototype
static/               the app (no build step)
```
