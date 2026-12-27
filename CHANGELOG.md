# Changelog

## 1.0.0-preview.1 (not released)

First private Community Preview. Everything below is new, on top of the existing matching engine, which is used unchanged.

### In it

- Investigations kept as one file each, with a history in which a removed or altered entry shows.
- Import of CSV, Excel, JSON and ownership data (BODS 0.4). The original file is kept, and each record points to its row.
- Matching, with every piece of evidence for and against, and a repeat of any run that shows whether the result is the same.
- Review one by one or several together, with a reason for each decision.
- Ownership map, checks, report, and four files to save: report, evidence, decisions, ownership data.
- English and French. A local version, and one that runs inside a private web page with nothing sent anywhere.

### A warning before the browser is full, 26 December 2026

- The app says when the browser that keeps the work is nearly full, or when one investigation gets large for a browser. The first warning comes at 500 MB of work or 70% of what the browser gives, the last at 800 MB or 85%, and one investigation is called large from 250 MB on. The note names the buttons to press. The points were chosen from what was measured in four browsers: see docs/TEST_RESULTS.md.
- Shortly before the browser would refuse, the app adds nothing more, says so, and names what to do. WebKit, the engine of Safari, closes its whole store after one refusal until it is restarted; this keeps it from getting there. Nothing more can be added to one investigation from 400 MB on.
- When the browser does not keep a change, a note names the investigation, says that the change is only in this window, and has the button that saves it as a file. It stays until the change is kept or saved, and the browser asks before the window is closed. Before, the note went away when a smaller investigation was saved after it.
- On a full disk, Chrome and Edge said that another window was using the investigation, and "Save as one file" did not work. Both are corrected.
- The app no longer reads every investigation at the start, only the one that is opened. So the work as a whole may be larger than the computer's memory, and a large one no longer slows the first screen.
- When the browser is slow or fails to hand over the work, the app says that the work is still there and offers to try again. Before, it showed an empty list after eight seconds.
- When the browser runs out of memory, the app says so and can be started again, with everything the browser keeps.
- Work saved by the earlier version opens as it was, and that version still opens what this one saves.

### A complete guide, and a start with one double-click, 26 December 2026

- A guide for people who have never seen the app: 52 steps that walk through every screen on invented data, light up the part they speak of, and explain each of its buttons and fields. It is offered on the first start and can be skipped. It starts again where it was left.
- The guide has its own place in the app. "Guide" in the menu and at the top opens it whole or for one screen, with the meaning of 18 words, and how to start the app and keep what is in it.
- The guide works on an investigation of its own. It can't be changed, and never shows in your list.
- The whole app is also one file, `SIGIL-Due-Diligence.html`. A double-click opens it, with nothing to install and no internet. Its own rules forbid it to reach anything outside itself.
- The start files open that file when the computer has no Python, instead of stopping. On a Mac they no longer make the system ask for developer tools.
- The web page no longer opens the invented example by itself. It offers the guide first, and the example stays the bright button.
- A test fails when a screen, button or field has no explanation in both languages, and another when the one file is not the app as it stands.

### After the walk of the guide in four browsers, 26 December 2026

- In French, on a screen 1366 pixels wide with the guide open, "Modifier" broke in the middle of the word. No button can be narrower than its longest word now.
- "Guide" in the menu of an investigation opens the part for the screen you are on, as "Guide" at the top does.
- Every step of the guide fits its card on a small laptop: on low screens each button's name and what it does stand on one line, and the longest texts are shorter. In a still lower window, and on a phone, the card says when there is more below.

### Found and corrected by the hard test of 25 December 2026

- Identical names in Chinese, Japanese, Korean, Hebrew, Thai and similar scripts were counted as different names. The engine now compares them exactly.
- A quotation mark that is never closed swallowed the rows after it without a word. Such a file is now refused, with the line number.
- Title lines above the header, `sep=` lines, wrapped JSON, month-first dates, hidden characters in names, odd Excel cells.
- The history check did not cover the settings of a run, the estimate of a match or the description of a source.
- A full disk or a damaged file gave a crash. Both now give a plain message, and nothing is changed.
- Two windows of the web page overwrote each other's work.
- A dropped connection stopped the first start of the web page for good.
- The report was missing from the web page, and could fail with very few records.
- Identical companies joined by mistake were drawn as owning themselves without a warning.
- On a phone: the map was cut off, the section tabs were cut off, the import table was too wide, and some text was too small.
- The boxes of the map could not be reached with the keyboard, and Back left the web page.

### The engine's last correction, and a layout for computers, evening of 25 December 2026

- Engine 6.0.0 changed once more. When nobody said whether a source lists each one once, the engine now asks how many shared birthdays chance alone would give before it takes them for repeats. All 188 matches of the invented example stay the same.
- The version number did not change, the code did. So every place that names an engine now adds the start of its code's fingerprint, for example "ddlink 6.0.0, code ad871e46": the matching box, each match, the history, a repeated run and the report.
- The question whether a source lists each one once says plainly what to answer for a register, and what "I don't know" costs.
- On a wide screen the decision stands beside the evidence and stays in view. On any computer the example and your own files stand side by side on the first screen.
- Lists that are loading say "Loading…", no longer "Starting the app…".

### Final version 6 of the matching engine, 25 December 2026

- The app now runs engine 6.0.0. All 188 matches of the invented example come out the same as before, in every figure.
- An investigation made with engine 5 opens as it was. Each run says which engine made it, and the app says when a newer one is in place.
- Names in scripts without spelling rules are compared by the engine itself. The stand-in words of the earlier preview are gone.

### Changed after the first try on a phone, 25 December 2026

- The invented example shows what to do in five steps of one press each: compare, answer, give a reason, record, see the map. The steps can be closed, and never show in a real investigation.
- The map in the last step starts from the two records just decided on, so that there is an owner and an arrow to see.
- On a phone, the three answers stand one under the other, so that no word is cut.
- Curved lines at the top of the map were cut off by its edge.
- With nothing in it yet, the web page prepares the invented example by itself and opens it on a match to decide.
- The example comes first on the first screen, and its button is the bright one until it has been opened. Empty investigations offer it too.
- The language switch shows both languages, marks the current one and is kept between visits.
- The notice about where your work is kept no longer stays fixed on the screen.
- Headings inside boxes were dimmer than the text under them.
- A reload always takes the newest page. The page's version stands at the foot of the first screen.
- When the browser's store does not answer, the page says so after a few seconds instead of loading without end.

### Found by walking through it in Chromium, Edge, Firefox and WebKit, evening of 25 December 2026

- Every screen and every saved file now gives the same number of matches waiting for a decision. The saved report and the list of decisions counted one more than the screens: a match that asks the same question as another one, and is settled with it. It now has its own heading in the report, and names the match it depends on.
- The filters of the list count what each choice would show.
- A decision on a match that a later run no longer finds still counts on the screens, as it did in the report.
- The preview of the report has its look back. It now comes from a file, because the app's security policy lets no style stand in the page itself. The policy has not changed.
- In French, "Rapprochements" and its number stay on one line in the menu.
- On a wide screen, the button that records a decision no longer sits under the bottom bar, and the last step of the guide comes into view.
- An answer given straight away ticks off step 1 of the guide.
- The build of the web page now stops when a file of the engine, or a module that any of its functions imports, is not in the page. Nothing was missing; the check is there so that it stays so.
