# Due-Diligence-Beneficial-Ownership-
SIGIL Due Diligence. It helps an investigator take records from several sources, work out which ones describe the same person or company, map who owns whom, and produce a report where every decision shows its evidence. It reads and writes BODS v0.4, runs entirely in a browser with nothing to install, works offline, and keeps a tamper-evident record
SIGIL Due Diligence

<p align="center">
  <strong>Evidence-driven investigations. Entity resolution. Beneficial ownership analysis.</strong>
</p><p align="center">
  <img src="https://img.shields.io/badge/Status-Community%20Preview-orange" alt="Community Preview">
  <img src="https://img.shields.io/badge/Version-1.0.0--preview.1-blue" alt="Version">
  <img src="https://img.shields.io/badge/License-MPL--2.0-green" alt="MPL 2.0">
  <img src="https://img.shields.io/badge/BODS-0.4-informational" alt="BODS 0.4">
  <img src="https://img.shields.io/badge/Languages-English%20%7C%20French-lightgrey" alt="Languages">
</p><p align="center">
  <strong>Developed by SIGIL SARL</strong><br>
  Sovereign Integrity Governance Infrastructure Labs
</p>---

Overview

SIGIL Due Diligence is an investigative application designed to bring fragmented records together, identify potential relationships between people and companies, support beneficial ownership analysis, and produce evidence-backed investigation reports.

It combines record ingestion, entity resolution, human-reviewed matching, ownership reconstruction, consistency checks, and traceable reporting in a locally operated environment.

The application is designed around a critical distinction:

«A potential match is not proof of identity. An ownership relationship must be supported by source declarations and reviewed decisions.»

SIGIL Due Diligence does not automatically merge records or treat algorithmic estimates as established facts. Investigators retain control over decisions, with supporting evidence and source references available for review.

Investigative workflow

flowchart TD
    A["Create investigation"] --> B["Import source records"]
    B --> C["Normalize and process records"]
    C --> D["Entity resolution"]
    D --> E["Candidate matches"]
    E --> F{"Human review"}
    F -->|"Supported"| G["Confirmed identity links"]
    F -->|"Rejected"| H["Rejected matches"]
    F -->|"Leave open"| I["Unresolved matches"]
    G --> J["Ownership reconstruction"]
    J --> K["Consistency checks"]
    K --> L["Evidence-backed reports"]
    L --> M["Export investigation evidence"]
    M --> N["Review hash-linked history"]

Core capabilities

1. Entity resolution

Compare records from different sources to identify candidate records that may describe the same person or company.

- Compare names and available identifying attributes.
- Generate candidate matches with estimated likelihood.
- Display evidence for and against each candidate.
- Preserve source and row references.
- Allow investigators to support, reject, or leave a match open.

No automatic identity merging: matching results remain subject to human review.

2. Beneficial ownership analysis

Reconstruct ownership relationships using source declarations and identity links that investigators have supported.

- Visualize ownership structures.
- Trace ownership through multiple levels.
- Calculate indirect ownership by multiplying percentages along each path.
- Identify circular ownership structures.
- Display the sources supporting ownership relationships.

A record match establishes a possible identity relationship; it does not independently establish ownership.

3. Evidence-backed investigations

Each investigation can preserve:

- Original imported source files.
- Source record and row references.
- Matching runs and settings.
- Candidate-match evidence.
- Reviewer decisions and reasons.
- Ownership information.
- Investigation reports and exports.

This provides a traceable basis for reviewing how an investigative conclusion was reached.

4. Inconsistency detection

The application identifies issues requiring further examination, including:

- Ownership percentages exceeding 100%.
- Conflicting source declarations.
- Potential circular ownership.
- Decisions that contradict one another.
- Relationships affected by uncertain identity matches.

These checks identify inconsistencies for investigation; they do not independently establish wrongdoing.

5. Hash-linked investigation history

Changes are recorded in a history where each entry carries a fingerprint linked to the preceding entry.

This helps reveal alterations to recorded history.

Limitation: hash-linked history is tamper-evident, not tamper-proof. Someone with control of the complete investigation file may rebuild the history. Independently retained fingerprints are therefore important when stronger verification is required.

6. Investigative reporting and exports

Generate reports that connect decisions to their underlying evidence.

Reports can identify:

- The records involved in a match.
- The original source rows.
- The matching run and settings.
- The reviewer's recorded decision.
- The reason for that decision.

Evidence, decisions, and ownership data can also be saved separately.

Architecture

SIGIL Due Diligence includes a standalone browser application and a Python-based local application for larger investigations.

flowchart TB
    subgraph INPUT["Source data"]
        CSV["CSV"]
        XLSX["Excel / XLSX"]
        JSON["JSON"]
        BODS["BODS 0.4"]
    end

    subgraph APP["SIGIL Due Diligence"]
        READ["Source readers"]
        MATCH["Entity resolution engine"]
        REVIEW["Investigator review"]
        OWNER["Ownership analysis"]
        CHECK["Consistency checks"]
        REPORT["Reporting and exports"]

        READ --> MATCH
        MATCH --> REVIEW
        REVIEW --> OWNER
        OWNER --> CHECK
        CHECK --> REPORT
    end

    subgraph RECORD["Investigation evidence"]
        SOURCES["Original source files"]
        DECISIONS["Review decisions"]
        HISTORY["Hash-linked history"]
        OUTPUT["Reports and exports"]
    end

    INPUT --> READ
    READ --> SOURCES
    REVIEW --> DECISIONS
    REVIEW --> HISTORY
    REPORT --> OUTPUT

Main project components

Component| Responsibility
"engine/"| Matching and name-variant engines
"sigil_dd/"| Application logic, readers, matching, casework, ownership, reporting and local server
"sigil_dd/bods/"| Beneficial Ownership Data Standard integration
"sigil_dd/demo/"| Invented example datasets
"web/"| Application interface
"web/src/guide/"| Interactive guide and its English/French content
"tests/"| Automated tests
"docs/"| Build specification and test results

Data formats

The application supports importing:

- CSV
- Microsoft Excel (".xlsx")
- JSON
- Beneficial Ownership Data Standard (BODS) version 0.4

BODS is published by Open Ownership. SIGIL Due Diligence uses the published standard; Open Ownership has not reviewed or endorsed this application.

Running SIGIL Due Diligence

There are two operating modes.

Option A — Standalone browser mode

The standalone HTML application requires no installation and works offline.

1. Download or obtain the release ZIP.
2. Extract the ZIP.
3. Open "SIGIL-Due-Diligence.html" in a supported desktop browser.
4. Select Show me how it works to follow the interactive guide.

Supported desktop browsers include recent versions of Chrome, Edge, Firefox, and Safari.

Browser capacity: up to 5,000 people and 5,000 companies in one run.

Work is kept in the browser. Use the same browser for the investigation, and select Save as one file to preserve or move an investigation.

Option B — Python local mode

For larger investigations, use the Python application.

Requirements:

- Python 3.10 or newer.
- Approximately 3 GB of memory for investigations at the documented upper capacity.

Start the application using the appropriate file:

Operating system| Start command
Windows| Double-click "start.bat"
macOS| Double-click "start.command"
Linux| Run "./start.sh"
Any supported system| Run "python -m sigil_dd"

Keep the terminal window open while using the application. Closing it stops the local application.

Python mode capacity: up to 20,000 people and 20,000 companies in one run.

Capacity and performance

The following figures are reported in the project's test results dated 26 December 2026.

Records of one kind| Python local mode| Standalone browser
2,000| ~2 seconds| ~6 seconds
5,000| Not timed| ~25–29 seconds
20,000| ~2 min 15 sec–2 min 35 sec| Not supported

The reported 20,000-record local run used approximately 3 GB of memory. Actual performance depends on the computer and its available resources. Phones may be slower.

Security, privacy and limitations

SIGIL Due Diligence is designed for local operation.

In standalone browser mode, the application works without an internet connection and does not send investigation data to an external service. The Python mode is also intended for local operation.

Important limitations of this preview:

- Reviewer identity is entered as text and is not independently authenticated.
- Investigation files are not encrypted by the application.
- Hash-linked history can reveal certain alterations but cannot prevent a file-holder from rebuilding the history.
- The preview does not provide multi-user accounts or role-based access control.
- The application is not presented as a certified investigative or compliance platform.
- Real-world datasets have not been used in the documented tests.

Use invented or appropriately authorized data and apply suitable access controls to the computer and investigation files.

For vulnerability reporting and security information, see "SECURITY.md" (SECURITY.md).

Testing

The project's test report is available in ""docs/TEST_RESULTS.md"" (docs/TEST_RESULTS.md).

The report dated 26 December 2026 records:

- 201 program tests reported as passing.
- English and French guide coverage.
- Browser walkthroughs in Chromium, Edge, Firefox and WebKit.
- Standalone HTML operation with network access disabled.
- Investigation, matching, ownership, reporting and history checks.
- Hostile-file and input-handling tests.
- A manual walkthrough on one Android phone.

The report also identifies areas that were not tested, including real-world datasets, Safari on a Mac, screen-reader use, and additional mobile devices. These results should be read as the project's documented test status, not as independent certification.

Languages

The application interface and interactive guide are available in:

- English
- French

Project status

Community Preview 1.0 — private preview

This release is intended for controlled evaluation and feedback. It should not be interpreted as a certified production deployment or an endorsement by any external institution.

Licence

The project is distributed under the "Mozilla Public License 2.0" (LICENSE).

Copyright © 2026 SIGIL SARL.

Third-party components are documented in ""THIRD_PARTY_NOTICES.md"" (THIRD_PARTY_NOTICES.md). SIGIL and RECOR names are addressed in ""TRADEMARKS.md"" (TRADEMARKS.md).

---

<p align="center">
  <strong>SIGIL SARL</strong><br>
  Sovereign Integrity Governance Infrastructure Labs
</p>
