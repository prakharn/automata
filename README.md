<p align="center">
  <img src="docs/readme/banner.svg" alt="Automata — a local-first AI workspace" width="100%">
</p>

<p align="center">
  <strong>One workspace for conversations, code, research, study, and jobs that run by themselves.</strong><br>
  Run it on your PC. Choose the models. Keep the files and conversations with you.
</p>

<p align="center">
  <a href="#start"><b>Quick start</b></a> &nbsp; ◆ &nbsp;
  <a href="#workspace">Workspace</a> &nbsp; · &nbsp;
  <a href="#code">Code</a> &nbsp; · &nbsp;
  <a href="#research">Research Lab</a> &nbsp; · &nbsp;
  <a href="#learn">Learn</a> &nbsp; · &nbsp;
  <a href="#void">Void</a> &nbsp; ◆ &nbsp;
  <a href="docs/GUIDE.md">Guide</a>
</p>

Automata runs a Python server on your computer and opens in your browser. Connect a local model for offline work, or bring an API key for a hosted model. You can use a different model for each conversation. No Automata account or frontend build required.

<sub>These recordings use the real interface with sample data and scripted model replies. The Code demo runs actual tests in a temporary project. The clips are edited for time.</sub>

<a id="workspace"></a>

## 01 / Workspace

**Pick up where you left off.** Open a conversation on its timeline, then jump to the exchange behind a decision. Keep a notepad beside the chat, dictate a follow-up, or listen to a reply.

![Workspace opens the Automata design timeline and switches to the original conversation.](docs/readme/demos/workspace.gif)

Try asking *“What did we decide about offline access, and what’s still open?”* For context across conversations, review saved memories and explore the knowledge graph under **Settings → Memory**.

- **Goals and to-do lists.** `/goal Find five laptops under 60,000 rupees` keeps the model working until a separate check agrees it’s done. Bigger requests get a to-do list that it ticks off as it goes.
- **Personas and councils.** Give a persona a name, a picture, instructions, and its own model. `/council` puts one question to 2–5 of them and ends with a conclusion.
- **Long chats.** `/compact keep the budget` summarizes older messages and keeps what you name word for word. The transcript never changes.
- **Less typing.** Press Tab to accept a suggested next message, let Automata sort chats into groups, or add `ultrathink` when a question deserves more thought.

Type `/` in any chat to see every command.

<a id="code"></a>

## 02 / Code

**Follow a fix from a failing test to a passing one.** Connect a project folder and set a goal. In this example the first edit returns 8 when the test expects 14. Automata reads the failure, edits the function again, and reruns the same project test.

![Code edits a Python function, runs its unit test, and opens the Changes and checks history.](docs/readme/demos/code.gif)

| Command | What happens |
| --- | --- |
| `/goal Fix the signal gain` | Keep working until a check agrees the goal is reached. |
| `/map` | Explore how files and their dependencies connect. |
| `/plan` | Investigate and draft an editable checklist before changing files. |
| `/build` | Work through the plan and check changes. |
| `/review` | Request a read-only review. |
| `/test` · `/diff` | Run the project check, then inspect changes, output, and screenshots. |

<details>
<summary><b>How Code verifies changes</b></summary>

Automata looks for a project test command and recognizes common Python, JavaScript, Rust, and Go layouts. Set an explicit command in **Settings → Tools & context** for a custom environment or a running backend.

With browser access enabled, Code can exercise static pages in a fresh offline Chromium profile. Put interaction checks in `tests/<page-name>.checks.json`.

The repair loop stops on repeated identical failures, cancellation, or its work limit. A timeout leaves the result unverified. **Project test commands run as your user, independently of shell access.** Connect projects you trust.

</details>

<a id="research"></a>

## 03 / Research Lab

**Compare approaches and check the evidence.** Here the research team asks how to halve sensor noise. Open an agent’s findings, see why its approach advanced, then click the citation to read the passage behind the claim.

![Research Lab moves from a paper comparison table to a swarm recommendation, agent review, and cited excerpt.](docs/readme/demos/research.gif)

- **Papers** keeps a reading table for each project. Add PDF, DOCX, Markdown, or text files. Track reading status, core ideas, novelty, contributions, and relevance. Write your own pointers or ask a trusted local model to draft them. Export the table as CSV.
- **Swarm Research** starts with the active project’s papers. Click **Papers** beside **Edit approaches** to change the selection. Add your own approach, follow the agents through three rounds of peer review, or pause and steer the next round.
- **Citations** open the saved excerpt and, for PDFs, its page number. A run uses up to 12 ranked excerpts. They remain with the run even if you remove the original. Check the passage before relying on a claim.

Research Lab uses trusted local models. For live web sources, use web research in Workspace.

<a id="learn"></a>

## 04 / Learn

<img src="docs/readme/demos/pal.gif" width="100%" alt="The little learning core blinks and scouts ahead while Automata maps the course.">

**Start with a syllabus and end with a question you can answer.** Add lecture notes, tutorials, and past papers. Watch the course map take shape as Void reads your material and files each topic, follow prerequisites to a topic, then test yourself.

![Learn opens a linear algebra concept map, explores eigenvectors, and reveals the answer to a flashcard.](docs/readme/demos/learn.gif)

- **Finds your material.** Type a course name or code, such as “PDE” or “math 343”. Learn searches your connected LMS, Classroom, mail, and Drive folders and imports what matches.
- **Reads scans and handwriting.** Scanned pages are read on your PC. Pictures of handwritten pages go to a local vision model if you have one, never to the cloud.
- **Keeps track of exams.** Dates from handouts, posts, and mail go on a calendar with reminders. Check important dates yourself.
- **Checks its answers.** Practice problems are solved again in code before you see them.

Switch assessments to compare estimated topic relevance. Practise multiple choice, fill-in questions, and written responses. Flag a problem as too easy or confusing, review definitions with FSRS flashcards, and use the stat wheel to spot weak areas.

<a id="void"></a>

## 05 / Void

**Hand over a job and get on with your day.** A void is a background assistant with one task, a schedule, and its own chat. Try *“Every morning, tell me if a new llama.cpp release changes anything for my GPU.”* It writes only when it has something to say, and your replies shape its later runs.

Voids can only read: the web, your exam dates, and the connector tools you tick. They can’t send, buy, run commands, or open your files. They work while Automata is open, or [from a timer on Linux](docs/GUIDE.md#void).

**Void on your screen (Linux, Wayland).** Press a key anywhere on the desktop, ask about what you see, and get the answer beside the cursor. It looks only when you ask and never clicks or types. It’s made for Hyprland. [Set it up →](docs/GUIDE.md#void-on-your-screen)

<img src="docs/readme/divider.svg" width="100%" alt="">

<a id="start"></a>

## Quick start

### Windows

If your download includes **Automata-Setup.exe**, run it and launch Automata. For a source checkout, install Python 3.10 or newer and double-click **Start Automata.cmd**. The script creates a virtual environment and installs dependencies on first launch.

### Linux and macOS

Open a terminal in the extracted `automata` directory with Python 3.10 or newer installed.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python automata.py
```

Open [localhost:8785](http://localhost:8785) if the browser doesn’t open automatically. Subsequent launches can use `python3 automata.py`. The launcher detects the adjacent virtual environment. For graphics glitches, try `python3 automata.py --software`.

### Connect a model

Open **Model routes → Model install manager** to inspect your hardware, compare runtimes, and find a model that fits. If you already run a model server, choose **Add a route**.

| Route | Connection |
| --- | --- |
| Ollama | `http://127.0.0.1:11434` |
| OpenAI-compatible | Your server’s `/v1` URL, including llama.cpp, LM Studio, or vLLM |
| Claude | Anthropic API key |

Select the model in the message box. Try *“Explain why averaging four independent measurements halves the standard deviation.”*

## Make it yours

<details>
<summary><b>Personas, model teams, and memory</b></summary>

Choose settings independently for Workspace, Code, Research Lab, and Learn. In **Teacher review**, a student drafts an answer, a teacher critiques it, and the student revises. In **Council**, independent reviewers answer before a final synthesis. These workflows use extra model calls.

Personas that answer in your chats are separate. Make them under **Settings → Personas**, or choose one with `/persona`.

Review and edit what Automata remembers about you in Settings. Use the skill and add-on managers to customize the tools available to your models. Find and connect MCP programs under **Settings → Add-ons → Connectors**.

</details>

<details>
<summary><b>Search, browser sessions, and files</b></summary>

Web search starts enabled. Try `/search Python asyncio documentation` in Workspace. Without a configured search server, Automata can send queries to DuckDuckGo and Wikipedia. Turn search off under **Settings → Tools & context** or use **Stay local** for offline chats.

To run the bundled SearXNG configuration with Docker, run `cd searxng && docker compose up -d` and set **Search server** to `http://127.0.0.1:8888`. Upstream search engines still receive queries.

The browser can keep signed-in sessions and fill forms. `/use https://example.org …` lets the model work a website step by step in a window you can watch, asking before it sends or changes anything. Attach a picture and ask where it’s from to run a reverse image search. Automata asks before it uploads the picture to Bing. The Library connects to Gmail, Drive, and Classroom. Control file access, shell commands, browser access, and approval prompts in Settings. Tool results can include file contents and go to the selected model.

</details>

<details>
<summary><b>Voice, phone access, and exports</b></summary>

Use the microphone for voice conversations and **Read aloud** for spoken answers. The voices run on your PC, and you can [add Kokoro](docs/GUIDE.md#speaking-voices) for more natural ones.

To use your phone, turn on **Settings → Phone access** and scan the code with its camera. Automata opens in the phone’s browser. The same page sets up Tailscale for use away from home. The source of the Android app is in `android/`. Away mode lets you work while your PC is off and sync later.

Export chats as Markdown, PDF, or JSON. Use JSON for chat backups. A chat export does not replace a backup of the whole data directory.

</details>

<details>
<summary><b>Optional system tools</b></summary>

| Feature | Install |
| --- | --- |
| Web pages and remote PDFs | curl |
| PDF text extraction and PDF tools | Poppler and qpdf |
| Scanned documents | Tesseract OCR with the appropriate language packs |
| Void on your screen (Wayland) | grim, Quickshell, Tesseract, and ImageMagick |
| Browser interaction checks | Chromium, Chrome, or Edge on Windows |
| JavaScript checks | Node.js |
| Sandboxed Python calculations on Linux | bubblewrap |

```bash
# Arch
sudo pacman -S curl poppler qpdf tesseract bubblewrap
# Debian or Ubuntu
sudo apt install curl poppler-utils qpdf tesseract-ocr bubblewrap
# macOS
brew install poppler qpdf tesseract
```

</details>

## Data and development

The default database is `.data/automata.db` beside the app on Linux and macOS, or `%LOCALAPPDATA%\Automata\automata.db` on Windows. Keep the data directory private. It can contain API keys, account credentials, and browser sessions. Use `--data DIR` to choose another location, `--port 8795` to change ports, or `--no-browser` to start only the server.

<details>
<summary><b>Source map and test commands</b></summary>

| Location | Responsibility |
| --- | --- |
| `automata.py`, `core/server.py`, `core/store.py` | Startup, HTTP API, streaming, persistence |
| `core/providers.py`, `core/roles.py`, `core/swarm.py` | Model routes and collaboration |
| `core/workspace.py`, `core/research.py` | Tool calls and web research |
| `core/grouping.py` | Sorting chats into groups |
| `core/compacting.py` | Summaries of long chats, and what must stay in them |
| `core/goals.py`, `core/todo.py` | Goals and to-do lists that keep a reply working |
| `core/personas.py`, `core/council.py` | Personas, and councils where several answer |
| `core/commands.py`, `core/next_message.py` | Slash commands and suggested next messages |
| `core/image_search.py` | Reverse image search |
| `core/voice.py` | Speech recognition and spoken replies |
| `core/phone.py`, `android/` | Phone pairing and the Android app |
| `core/coding.py`, `core/verification.py`, `core/ui_checks.py` | Projects, test commands, browser checks |
| `core/connectors.py` | Tools from connected MCP programs |
| `core/marketplace.py` | Connector search in the MCP Registry |
| `core/voids.py` | Void: scheduled, read-only background assistants |
| `core/pointer.py`, `desktop/` | Void on the desktop: ask about the screen, answers beside the cursor |
| `core/lab.py`, `core/papers.py` | Research rounds, paper selection, citations |
| `core/learn.py` | Course maps, practice, spaced review |
| `core/course_import.py` | Finds and imports course files from connected sources |
| `core/study_plan.py` | Learn's calendar, updates and background checks |
| `core/inbox.py` | Sorts new mail into needs action, good to know and ignored |
| `core/background.py` | The same checks from a timer while Automata is closed (`--check`) |
| `core/exam_dates.py` | Reads exam dates from handouts and posts without a model |
| `core/learn_chat.py` | The assistant beside every Learn page |
| `static/` | Vanilla JavaScript, CSS, bundled fonts |

Run from the project directory with the virtual environment active.

```bash
PYTHONPATH=.:tests python3 -m unittest discover -s tests
python3 -I tests/fake_provider.py 9911
```

The second command starts a test provider for exploring the UI without a model. Use `http://127.0.0.1:9911` and key `test-key`. To benchmark a real model on a running instance, run `python3 bench/run.py --port 8785 --label mine`.

</details>

<p align="center"><a href="docs/GUIDE.md"><b>Read the guide →</b></a></p>

<img src="docs/readme/footer.svg" width="100%" alt="End of transmission">
