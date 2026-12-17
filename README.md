# Nightshift

A space-themed study app for your terminal. Practice 82 multiple-choice questions and 9 free responses, or import a set made from your own notes.

**[Download for Windows x64](https://github.com/Strixapk/Nightshift/releases/latest/download/Nightshift.exe)** · [Release history](https://github.com/Strixapk/Nightshift/releases) · [Mac setup](#mac-terminal) · [Chromebook setup](#chromebook-or-browser)

![Nightshift terminal preview](docs/previews/Spaceflight.gif)

## Windows 10 or 11 · x64

Double-click **Nightshift.exe**. Python and the starter decks are included. No administrator access is needed. The Windows executable is unsigned. Windows may show a publisher warning.

The consumer app checks GitHub at launch and automatically applies newer, verified app releases. If the check fails, Nightshift opens offline. Quizzes, imported decks, drafts and feedback stay under %LOCALAPPDATA%\Nightshift. The Mac tester and static browser edition skip update checks.

### Pixel view on Windows

The v3 build opens a window with a moving ASCII sky. Use **← →** or **Tab** to switch worlds, **F** to inspect, **↑ ↓** to reveal decks, **Enter** to open and **-** to hide the library. Use **?** for help, **F1** while typing, **Ctrl+V** to paste and **F5** to replay the Big Bang. For the original console, set the environment variable `NIGHTSHIFT_TERMINAL=1` before launch.

When upgrading from v2, the signed app verifies a small companion renderer from the same release and caches it for offline use. If the renderer cannot load, the console stays available. A fresh download needs only **Nightshift.exe**.

### Connect your ChatGPT account on Windows

1. Press **Tab** to open the FRQ library, then **G** for **Grader**. Press **Enter** to set up. The first connection downloads and verifies Codex (170 MB). Allow about 700 MB of free space.
2. Sign in to your own ChatGPT account in the browser and approve Codex. If the browser does not open, press **D** for a device code. Use the address shown in Nightshift and keep the code private. Some accounts disable device codes. Press **B** to return to browser sign-in.
3. When you see **ChatGPT connected**, press **Enter** to go back. Open a question, write your answer and press **Ctrl+G** to grade it. If you started setup from a draft, press **Ctrl+G** again after connecting. Setup alone never sends a draft.

Grading sends the question, rubric and response to Codex and uses your own account allowance. You need internet and [ChatGPT access to Codex](https://developers.openai.com/codex/auth/). Never enter a password or API key in Nightshift. **Esc** returns to your draft if you cancel setup.

To switch accounts, open **G** from the FRQ library, press **S** and confirm with **Y**. This signs Nightshift out. Drafts and grades stay on the PC. On a shared PC, sign out in your browser as well.

See [release instructions](RELEASE.md) for building and publishing.

## Chromebook or browser

Copy **Nightshift.html** by itself to the device and open the downloaded file in Chrome. All three quizzes, artwork and the quiz prompt are included. No server, install or network connection is needed. If local HTML opens with JavaScript disabled, expand a quiz and use **Reveal answer** for self-checks.

The browser and Terminal keep separate progress. Use **••• → Save backup** to keep a copy of your browser progress and imports, especially before signing out on a shared device. Use **Load backup** in the same menu to restore it.

## Mac pixel tester

Double-click **Nightshift.app** inside this project folder. It shares decks and saves with Terminal. Use the pixel view controls above. Use the View menu to change text size. Press Tab to collapse one world into the next. Keep the app beside the Python files. Avoid editing the same round in both launchers simultaneously.

The artwork uses a finer character grid than the questions. In either library, **⌘R** replays the Big Bang. **⌘T** toggles draw timing in the title bar. **View → Reduce Motion** skips the flight and slides, and macOS Reduce Motion takes priority. Space pauses only the sky.

Click an inactive tab, deck or FRQ question to open it. Click a multiple-choice answer to focus it and press Enter to confirm. The letter and number shortcuts still answer immediately. Press **?** for shortcuts or **⌘/** when typing. **Ctrl+G** submits an answer for grading.

This local build uses macOS 14+ and the Python framework in the Mac Command Line Tools. Run `sh mac/build.sh` to rebuild the native window. Restart the app to load Python edits.

To compare drawing performance, run `sh mac/benchmark.sh` on the Mac. It uses a temporary copy of the five starter decks, starts with empty progress and disables grading. It reports app drawing costs for four window sizes, excluding the final display compositor.

## Mac Terminal

Double-click **Nightshift.command** in Finder, or run `./Nightshift.command` from this folder. Keep the folder together. Multiple choice, writing drafts and reading saved feedback work offline. Submitting an FRQ for grading needs internet. A window of at least 80 columns and 24 rows works best.

Nightshift uses your current terminal size on both Mac and Windows. Resize the window whenever you like. The layout adapts as you resize.

The shuttle's three-second flight leaves a trail that forms the library planet. Press **F** or **Tab** to travel between the ringed planet for multiple choice and the black hole for free response. A comet orbits the black hole while grading is in progress. Each tab remembers its selection during the session. Nightshift discards keys pressed during the flight and tab changes. Release held keys before continuing.

The opening and transitions target 60 frames per second. The starfield and orbit animations target 30 throughout the app. The terminal's font size controls how many characters fit on screen. For finer detail, try a window at least 110 columns wide and 36 rows tall.

Moving between multiple-choice answers is instant. The outline follows your selection. Submitting an answer, moving through the library, flagging and typing still have short animations. Repeating a key speeds up the current animation. Repeating **F** or **Tab** during a library switch finishes the transition faster without switching back. [Watch the terminal preview](docs/previews/Spaceflight.mp4).

## Free response · Terminal only

1. Press **F** in the library to switch between multiple choice and free response. Choose a set, then a question with **↑ / ↓** and **Enter**. The starter sets have four AP Government Unit 5 questions and five AP Calculus practice midterm questions.
2. Type or paste your response with **⌘V**. **Enter** adds a line, the arrows move the cursor and **Tab** opens the full question. Press **Tab** again to continue writing. **Esc** saves a draft and returns to the question list.
3. Press **Control + G** to send this question, its rubric and your answer to Codex for a practice grade. Each submission uses your signed-in Codex allowance. It runs separately from this chat. **Esc** stops waiting and returns to your draft. Canceling cannot recall a request already sent.
4. Scroll the report with **↑ / ↓**. It shows each point, corrections, a suggested revision, your submission and the prompt. **R** edits your answer. **Control + R** recalls the previous score while revising. **Control + G** submits a new version. **Enter** on the score screen moves on.

Nightshift keeps drafts and the latest graded submission per question in `.frq-progress.json` locally. A new successful grade replaces the previous one. Failed grading leaves your draft and any previous score available. **Enter** retries from an error screen. On Mac, run `codex login` in Terminal if sign-in expires. AI feedback can make mistakes. Compare it with your teacher’s rubric.

### Make your own FRQ set

From the FRQ library, press **P** then **C** to copy `FRQ Prompt.txt`. Give it to ChatGPT with your notes or a scoring guide. Use **I** to import the resulting UTF-8 text file, or save it inside `frqs/`. Import works from either library.

Use one **Title** per file. Start each question with **FRQ**, add optional **Part** lines, then write one **Point** line per available mark. Include the answer or grading criterion on the Point lines. These stay hidden until the score screen. For example, this question is worth two points.

```text
Title: Voting models
FRQ: A voter supports a governor because tuition fell last year.
Part: A. Identify the voting model.
Part: B. Explain how the example illustrates it.
Point: A. Identifies retrospective voting.
Point: B. Explains that the voter judges a past outcome during the governor’s term.
```

Repeat the FRQ block for more questions. Keep each field on one line and put multiple-choice questions in a separate file.

## Study

- Press **Space** in the library to pause or resume the sky across all screens. Stars move through open space and stay clear of study text and writing areas.
- **↑ / ↓** selects a quiz. **Enter** opens it where you left off. **S** starts a shuffled round.
- **A–F** or **1–6** answers immediately. You can also move with **↑ / ↓** and choose with **Enter**.
- Read the explanation, then press **Enter** to continue. **Space** flags a question for review, even after you answer.
- **Esc** returns to the library. **Q** quits from the library or quiz. The app saves progress after each answer in `.progress.json` in your local study folder. Changing a quiz’s contents starts fresh.
- On the results screen, **R** drills missed and flagged questions. **Enter** starts the whole quiz again.
- For long questions, scroll with **Page Up / Page Down** (on a MacBook, **fn + ↑ / ↓**). After answering, the arrow keys also scroll.

## Add a quiz

1. In the library, press **P**, then **C** to copy the prompt. Paste it into a chat and add your notes or questions with their key. Ask for a specific number of questions if you like.
2. Save the resulting plain-text file. Check the answers before studying.
3. Return to the library, press **I**, paste the full path or drag the file into the terminal, then press **Enter**. The app validates the file and copies it to `quizzes/`. An existing file with different content keeps its name and the new copy gets a number.

You can also put UTF-8 `.txt` files directly in `quizzes/`. Reopen the library to refresh. To write your own, use this format with one field per line. Repeat the block starting at **Q** for each question. Use two to six consecutive choices from A onward. **Why** is optional.

```text
Title: Quick calculus review

Q: What is the derivative of x² at x = 3?
A: 3
B: 6
C: 9
D: 12
Answer: B
Why: The derivative is 2x. At x = 3, that gives 6.
```

## Included quizzes

The starter library includes a 12-question AP Government review, a 50-question AP Government Unit 5 quiz and 20 calculus midterm questions. Equations use terminal-friendly notation, such as `e^(2x)`. Questions 5, 6 and 20 describe the graphs or table in words. Angles are in radians.
