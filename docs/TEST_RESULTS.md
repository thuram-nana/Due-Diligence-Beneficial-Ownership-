# Test results, 26 December 2026

Version 1.0.0-preview.1, with version 6.0.0 of the matching engine, code ad871e46. All data in the tests is invented. The app was walked through in four real computer browsers, and up to a recorded decision on one Android phone. The five faults of the first walk were corrected, and a second walk in the same browsers found them gone. The pictures were drawn from the app's code (WeasyPrint). The guide and the app as one file came after those walks, and had a walk of their own on 26 December; the three small points it found were corrected after it, and a second walk of 16 found them gone.

## Passed

| What | How | Result |
|---|---|---|
| What the browser keeps | The store with models of the four browsers as they were measured: full, refusing without a word, closed after one refusal; slow, broken, one investigation unreadable, two windows, 30 investigations, work of the two earlier versions of the store | 87 checks hold. No change is lost without being named, no list is short or empty without saying so |
| Work of the version before | An example with a decision and two investigations made in the one file of 26 December, 01:47, then opened in this one, and in the old one again | The same list, every history unchanged |
| The notes on the browser's room | On the real screens in the simulated browser, both languages: at 499, 500 and 800 MB, nearly full, full, one large investigation, out of memory; closed, come back, saved as a file | Each says what it should and names the buttons as they are written; no accessibility problem found by axe |
| Program tests | 201 tests: reading, matching, decisions, counts, history, map, checks, report, saved files, hostile files, engine change, files of the web page, the guide, the start files, the one file | All pass |
| The guide is complete | Every button and field of the app looked for in the guide's plan, and every explanation looked for on the screens, in both languages | 137 buttons and fields, each explained once; a new one without a text fails the test |
| The guide on the real screens | All 52 steps walked in the simulated page, English and French at 1536 pixels, French at 390; skipped, left and taken up again, read for one screen, with the keyboard, with the Back button | Each step finds the part it speaks of, about 12,000 checks |
| The guide and the one file in real computer browsers | Chromium 158, Edge 159, Firefox 155 and WebKit 26.6, 1366 and 1920 pixels wide, English and French, 16 walks: the one file opened from disk with the network off, all 52 steps, the Guide section, the path to four saved files, work kept after closing the browser and after moving the file. Also the version started with Python, in four of them | All passed. The file started in 3 to 4 seconds and asked for nothing |
| Every step fits its card | The height of each text worked out from the widths of its letters, for windows 768 and 650 pixels high | None stands below the edge, in either language |
| The guide and accessibility | axe on the welcome, the 13 parts of the Guide section and the 52 steps, in both languages | No problem found |
| The app as one file, opened as a double-click opens it | In a simulated browser that refuses every request: the whole guide, then an investigation of one's own with two files, a run, a decision, the map, the report and two saved files; closed and opened again | Works in both languages, asks for nothing outside itself, and the investigation is still there the next time |
| The one file on a poorer browser | No background worker, a worker that never answers, no store, a browser that is too old | It works without the worker, says when it cannot keep the work, and names newer browsers when it cannot start |
| The start file for Mac and Linux | With Python, with an old Python, with none, with no way to open a browser, from a ZIP that was not unpacked | It starts, passes over the old one, opens the one file, or says in words what to do |
| The web page carries the whole engine | Each of its 26 files taken out in turn; every import followed, also those inside functions; and a register nobody described, 2,200 invented people sharing 700 birth dates, matched inside the page | Every gap is noticed, the page has none, and the page and the local version give the same result |
| Real computer browsers | Chromium 158, Edge 159, Firefox 155 and WebKit 26.6, 1366 and 1920 pixels wide, English and French: 16 walks from the example to four saved files | The whole path worked in all 16, twice. The five faults of the first round, listed below, were gone in the second |
| One number for the matches that wait | The first screen, menu, list, filters, checks, report, list of decisions and evidence file asked after no decision, one, many, all, and a second run, in both languages | The same number in every place |
| On a real phone, from the start to a recorded decision | One Android phone, by hand, on the invented example | Done without help beyond a list of what to press |
| The guided steps in the example | Walked through in both languages, closed half way, left by the menu, and looked for in a real investigation | One step at a time, each names its button as written, none in a real investigation |
| Final version 6 engine | The 188 matches of the example with engine 5, the first copy of 6.0.0 and the last one, in both languages | The same in every figure |
| Two copies of engine 6.0.0 | A run made with the earlier copy, opened, repeated and run again | The matching box, the match, the history and the report name each copy by its code |
| A register nobody described | 700 invented people listed once each, two of them with close names and one birthday, against a list of 60 | 60 right and 10 wrong pairs before the correction, 60 right and 1 wrong after it |
| Computer screens | 1366, 1536 and 1920 pixels wide, in the simulated page | The whole path works at each width |
| Investigations made with engine 5 | Opened, checked, repeated and run again with engine 6 | The history holds, the old run names its engine, the decisions carry over |
| The whole path, English and French | Example opened, 176 matches settled, map, checks, report, four files saved, history checked | 17 screens in each language, no error, no accessibility problem found by axe |
| The same run twice | Run R1 repeated | Exactly the same result |
| Every match can be traced | Each of the decisions looked up in the report | Records, source rows, run, reviewer and reason are there |
| Requests from other sites | Wrong key, wrong host name, other origin | Refused |
| The start link | Without its key | Nothing is served |
| Code and formulas inside names | Report, list of decisions | Shown as text, never run |
| Changes to the history file | 8 kinds of quiet change, 120 files with random damage | Each one is found or the file is refused |
| Reading | 32 pairs of text and background, light and dark | All reach the usual accessibility limit (WCAG AA) |
| Large text | 360 pixels wide, text 30% larger | Nothing is cut off |
| Ownership data (BODS 0.4) | Files saved from the example, checked against the published schema | No error of the app's own |

## Broke, corrected and passed again

| What | Now |
|---|---|
| Same names in Chinese, Japanese, Korean, Hebrew, Thai were counted as different | Counted as the same |
| A quotation mark that never closes swallowed rows | The file is refused, with the line number |
| Title lines, `sep=` lines, wrapped JSON, month-first dates, hidden characters, odd Excel cells | Read correctly or refused in plain words |
| Changed run settings, match estimates and source descriptions were not covered by the history check | Covered |
| Full disk, full browser storage, damaged file | A plain message, and nothing is lost or changed |
| Two windows overwrote each other | One is kept, the other is told |
| A dropped connection stopped the first start | Three tries, then a Try again button |
| The report was missing on the web page | It is there |
| A company joined by mistake owned itself without a warning | Pointed out in the checks, and drawn as a loop |
| On a phone: the map and the section tabs were cut off, the import table was too wide, some text was too small | The map fits the width, the sections are a menu, the table is stacked, and the smallest text is about 11 pixels |
| On a computer: the last column of the first records ran past the edge | It fits |
| The map's boxes could not be reached with the keyboard | They can, each with a name |
| Back left the web page | Back goes to the screen before |
| The first person to try the page on a phone did not find the example: the page was in French, and "New investigation" was the brighter button | The example comes first and opens by itself when there is nothing else |
| Headings inside boxes were too dim in dark mode | They have the full text colour |
| A browser store that does not answer left the page loading | A plain message after a few seconds, and the page can still be tried |
| After one decision the screens said 174 matches wait, and the saved report and list said 175 | 174 everywhere. The other one asks the same question as a match that waits, is settled with it, and now says so |
| The preview of the report had lost its look: the app's security policy refuses a style written in the page | The preview takes its look from a file of the app. The policy is as strict as before |
| In French, "Rapprochements" and its number broke over two lines in the menu | The menu is wider, and neither can break |
| On a wide screen, the button that records a decision was partly under the bottom bar | The decision box ends above the bar |
| "Step 1 of 5" stayed open when someone answered straight away | An answer ticks it off |
| In French, "Modifier" broke in the middle of the word while the guide was open on a screen 1366 pixels wide | A button is never narrower than its longest word |
| "Guide" in the menu opened the first part, "Guide" at the top the part for the screen | Both open the part for the screen |
| Five steps of the guide in English and eight in French were longer than their card on a small laptop | All fit. A card that is longer than a very low window says so |

The opening of the page was tested from eight starting points, in a simulated page: nothing saved, an empty investigation and an example saved by the first version, a store that hangs, a second window, no store at all, an old copy of the page, and the Back button.

## Speed and size

| Records of one kind | Local version, 4 processors | Web page, 1 processor |
|---|---|---|
| 2,000 | 2 seconds | 6 seconds |
| 5,000 | not timed | 25 to 29 seconds, 0.5 GB of memory |
| 20,000 | 2 minutes 15 to 35 seconds, 3 GB of memory | refused: the web page stops at 5,000 |

The times come from a computer. A phone will be slower.

## How much a browser holds

Measured on 26 December 2026 in Chromium 158, Edge 159, Firefox 155 and WebKit 26.6 on a Linux computer with 4 processors, 15 GB of memory and 53 GB of free disk, with the version before this one. An investigation of 5,000 people and 2,000 matches takes about 4.6 MB.

| | Chromium and Edge | Firefox | WebKit |
|---|---|---|---|
| What the browser says it gives | 10.7 GB, and more as it fills | 10.7 GB; 0.3 GB on a disk of 3 GB | 1.05 GB on any disk |
| Where it refused a save | when the disk was full | when the work and the new copy passed that figure | the same |
| After a refusal | earlier work is whole | earlier work is whole | earlier work is whole, but the store stays closed until the browser is restarted |
| Largest single investigation kept | 1 GB | 1 GB | 500 MB; 1 GB was refused |
| Saving 250 MB once, as each decision does | 0.7 seconds | 1.3 seconds | 1.6 seconds |

What follows from it in this version:

| Point | Chosen | Why |
|---|---|---|
| First warning, all work together | 500 MB, or 70% of what the browser gives | Half of what WebKit takes |
| Last warning | 800 MB, or 85% | WebKit is full at 1.05 GB. A save writes the new copy beside the old one, so the largest investigation is counted twice |
| Nothing more is added | 95% of what the browser gives | Before the browser itself refuses |
| One investigation is large | 250 MB | Each decision then takes a second or more, and saving it as a file takes about 2 GB of memory |
| Nothing more is added to it | 400 MB | The new copy has to fit beside it in WebKit, and a file of more than 500 MB can't be opened again |

The version before read every investigation at the start and gave up after 8 seconds. Somewhere above 1.3 GB in Firefox and 2.6 GB in Edge it then showed an empty list, with the work still there. This version reads only the investigation that is opened.

## Not tested

- Safari on a Mac, a touch screen on a computer, dark mode in a real browser, and any phone other than one Android phone.
- Repeating a run made with engine 5 on names in Chinese, Hebrew and similar scripts: the app says that it can't, and offers a new run.
- A screen reader in use. Only the labels and the order were checked.
- How long a phone takes near the limit of 5,000 records.
- This version in a real browser: the warnings, a full browser, and more than 1 GB of work with the new way of reading. The limits above were measured with the version before.
- Real Safari, which may give more or less room than its engine on Linux, and computers with little memory.
- A double-click on a real Windows or Mac computer, for the one file and for the start files. The warnings that these systems show for unsigned start files are described in README.md from Apple's support page and an answer on Microsoft's forum, not from a test.
- The Windows start file at all: its lines were only checked by reading them.
- Real data of any kind.
