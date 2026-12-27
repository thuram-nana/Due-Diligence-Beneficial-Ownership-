# Due-Diligence-Beneficial-Ownership-
SIGIL Due Diligence. It helps an investigator take records from several sources, work out which ones describe the same person or company, map who owns whom, and produce a report where every decision shows its evidence. It reads and writes BODS v0.4, runs entirely in a browser with nothing to install, works offline, and keeps a tamper-evident record


SIGIL Due Diligence

Investigative Intelligence. Entity Resolution. Beneficial Ownership.

""Community Edition" (https://img.shields.io/badge/Edition-Community%20Edition-blue?style=for-the-badge)" (https://github.com/thuram-nana)
""Preview Release" (https://img.shields.io/badge/Release-Preview-orange?style=for-the-badge)" (https://github.com/thuram-nana)
""Version" (https://img.shields.io/badge/Version-1.0.0--preview.1-lightgrey?style=for-the-badge)" (https://github.com/thuram-nana)
""License" (https://img.shields.io/badge/License-MPL--2.0-green?style=for-the-badge)" (LICENSE)
""BODS" (https://img.shields.io/badge/BODS-0.4-informational?style=for-the-badge)" (https://standard.openownership.org/)

Developed by SIGIL SARL

Sovereign Integrity Governance Infrastructure Labs

---

01. Introduction

SIGIL Due Diligence is an investigative application developed by SIGIL SARL to help investigators, researchers and organisations analyse fragmented records, identify relationships between people and companies, investigate beneficial ownership structures, and produce evidence-backed reports.

The application brings together entity resolution, record matching, beneficial ownership analysis, investigation management, evidence tracking, inconsistency detection and investigative reporting in a locally operated environment.

SIGIL Due Diligence is built around a fundamental investigative principle:

«A potential match is not proof of identity. An ownership relationship must be supported by evidence.»

The system does not automatically merge records or turn algorithmic estimates into established facts. Candidate matches are presented for human review, and ownership analysis relies on supported identity links and source declarations.

02. Community Edition

This repository contains the SIGIL Due Diligence Community Edition.

The Community Edition provides access to the core investigative capabilities of the platform for community evaluation, research, experimentation and feedback.

Its purpose is to make evidence-driven due diligence and beneficial ownership analysis more accessible while allowing the SIGIL team to improve the platform through practical use and community participation.

What the Community Edition provides

- Standalone browser operation.
- Offline investigation capability.
- Local Python operating mode.
- Entity resolution and record matching.
- Beneficial ownership reconstruction.
- Human-reviewed matching decisions.
- Evidence-linked investigation records.
- BODS 0.4 interoperability.
- Investigation reports and exports.
- Hash-linked investigation history.
- English and French interfaces.

Release information

Attribute| Details
Product| SIGIL Due Diligence
Edition| Community Edition
Release| Preview
Version| 1.0.0-preview.1
Developer| SIGIL SARL
Licence| Mozilla Public License 2.0
Data standard| BODS 0.4
Languages| English and French

This is a preview release. It is not a representation of institutional accreditation, independent security certification or production approval by a government or international organisation.

03. Investigation Workflow

SIGIL Due Diligence follows a structured investigative process, from initial source collection to evidence-backed reporting.

The workflow is designed to preserve the distinction between source information, algorithmically generated candidates, investigator decisions and ownership conclusions.

End-to-end workflow

flowchart TD
    A(["START INVESTIGATION"])

    A --> B["01 · Create Investigation"]
    B --> C["Define Purpose and Legal Basis"]
    C --> D["02 · Import Source Records"]

    D --> E["CSV · XLSX · JSON · BODS 0.4"]
    E --> F["03 · Read and Process Records"]

    F --> G["04 · Entity Resolution"]
    G --> H["Generate Candidate Matches"]
    H --> I["Compare Attributes and Evidence"]

    I --> J{"05 · Human Review"}

    J -->|"Supported"| K["Supported Identity Link"]
    J -->|"Rejected"| L["Rejected Candidate"]
    J -->|"Unresolved"| M["Leave Open for Further Review"]

    K --> N["06 · Ownership Reconstruction"]
    N --> O["Build Ownership Relationships"]
    O --> P["07 · Consistency Checks"]

    P --> Q["Identify Inconsistencies and Gaps"]
    Q --> R["08 · Investigative Reporting"]

    R --> S["Export Reports and Evidence"]
    S --> T["09 · Review Investigation History"]

    T --> U(["INVESTIGATION OUTPUT"])

    classDef start fill:#172554,stroke:#3b82f6,color:#ffffff,stroke-width:2px
    classDef process fill:#111827,stroke:#64748b,color:#ffffff
    classDef decision fill:#422006,stroke:#f59e0b,color:#ffffff,stroke-width:2px
    classDef output fill:#052e16,stroke:#22c55e,color:#ffffff,stroke-width:2px

    class A,U start
    class B,C,D,E,F,G,H,I,K,L,M,N,O,P,Q,R,S,T process
    class J decision

Workflow stages

Stage| Process| Result
01| Investigation creation| Investigation workspace
02| Source ingestion| Imported source records
03| Record processing| Structured records
04| Entity resolution| Candidate matches
05| Human review| Supported, rejected or unresolved decisions
06| Ownership reconstruction| Ownership relationships
07| Consistency checks| Identified inconsistencies
08| Investigative reporting| Evidence-backed reports
09| History review| Traceable investigation history

Human review is central

A matching algorithm can identify similarities between records, but similarity alone cannot establish that two records refer to the same individual or company.

Investigators can:

- Support a candidate match.
- Reject a candidate match.
- Leave a candidate unresolved.
- Review the available evidence.
- Record the reason for a decision.

Ownership reconstruction uses supported identity relationships and source declarations rather than treating every possible match as established fact.

04. Core Capabilities

4.1 Entity Resolution

Identify candidate relationships across records originating from different sources.

Capabilities include:

- Name comparison and normalization.
- Name-variant processing.
- Attribute comparison.
- Candidate match generation.
- Evidence review.
- Human-supported identity decisions.

4.2 Beneficial Ownership Analysis

Analyse direct and indirect ownership relationships between legal entities and natural persons.

Capabilities include:

- Ownership relationship reconstruction.
- Multi-level ownership tracing.
- Indirect ownership calculations.
- Ownership structure visualization.
- Circular ownership detection.
- Source-linked ownership information.

Indirect ownership calculations use the ownership percentages along a path. The application does not independently establish ownership where the underlying source information is absent or unsupported.

4.3 Investigation Management

Organise investigative work into individual cases.

An investigation can contain:

- Imported source datasets.
- Candidate matches.
- Review decisions.
- Ownership relationships.
- Investigation notes.
- Evidence references.
- Reports and exports.
- Recorded investigation events.

4.4 Inconsistency Detection

Identify information that requires additional examination.

Examples include:

- Conflicting ownership declarations.
- Ownership percentages exceeding 100%.
- Potential circular ownership.
- Contradictory identity decisions.
- Unresolved identity relationships.

These findings are investigative indicators, not automatic determinations of fraud or wrongdoing.

4.5 Evidence and Audit History

The application maintains a hash-linked history of investigation events.

This supports the identification of certain alterations to recorded events.

The history is tamper-evident, not tamper-proof. A person with control over the complete investigation file may be able to rebuild the history. Independent retention of verification data is important for stronger assurance.

4.6 Investigative Reporting

Generate reports that connect investigative conclusions to the records and evidence supporting them.

The reporting process can include:

- Source references.
- Record-level information.
- Matching decisions.
- Ownership relationships.
- Review rationale.
- Identified inconsistencies.
- Investigation history.

05. System Architecture

SIGIL Due Diligence combines source readers, matching engines, investigation management, ownership analysis and reporting.

Logical architecture

flowchart TB

    subgraph INPUT["DATA INPUT"]
        CSV["CSV Files"]
        XLSX["Excel Files"]
        JSON["JSON Files"]
        BODS["BODS 0.4 Data"]
    end

    subgraph CORE["SIGIL DUE DILIGENCE CORE"]
        READERS["Source Readers"]
        MATCH["Entity Resolution Engine"]
        CASE["Investigation and Casework"]
        OWNERSHIP["Ownership Analysis"]
        VALIDATION["Consistency Checks"]
        REPORTS["Reporting Engine"]

        READERS --> MATCH
        MATCH --> CASE
        CASE --> OWNERSHIP
        OWNERSHIP --> VALIDATION
        VALIDATION --> REPORTS
    end

    subgraph EVIDENCE["INVESTIGATION EVIDENCE"]
        ORIGINAL["Original Source Records"]
        DECISIONS["Human Review Decisions"]
        EVENTS["Hash-linked Event History"]
        OUTPUT["Reports and Exports"]
    end

    INPUT --> READERS
    READERS --> ORIGINAL
    CASE --> DECISIONS
    CASE --> EVENTS
    REPORTS --> OUTPUT

Project structure

Directory| Purpose
"engine/ddlink/"| Record matching engine
"engine/namevariants/"| Name-variant processing
"sigil_dd/"| Main application and backend
"sigil_dd/bods/"| BODS integration
"sigil_dd/demo/"| Invented demonstration datasets
"web/"| Frontend application
"tests/"| Automated tests
"docs/"| Documentation and test results

06. Supported Data Standards and Formats

The application supports the following data formats:

Format| Support
CSV| Yes
XLSX| Yes
JSON| Yes
BODS 0.4| Yes

Beneficial Ownership Data Standard

SIGIL Due Diligence includes support for the Beneficial Ownership Data Standard (BODS) version 0.4.

BODS is published by Open Ownership and provides a structured approach to representing beneficial ownership information.

The application uses the standard for interoperability. This does not imply that Open Ownership has reviewed, certified or endorsed SIGIL Due Diligence.

07. Operating Modes

SIGIL Due Diligence provides two operating modes.

A. Standalone Browser Mode

The standalone application runs directly from an HTML file.

Characteristics:

- No installation required.
- Works offline.
- No external application dependency for the standalone file.
- Investigation work is stored in the browser.
- Investigations can be saved as one file.

Documented capacity: Up to 5,000 people and 5,000 companies in one run.

Supported browsers: Recent desktop versions of Chrome, Edge, Firefox and Safari.

How to start

1. Download the release package.
2. Extract the ZIP archive.
3. Open "SIGIL-Due-Diligence.html".
4. Follow the interactive application guide.

B. Python Local Mode

The Python mode is designed for larger investigations.

Requirements:

- Python 3.10 or newer.
- Approximately 3 GB of memory for the documented upper capacity.

Documented capacity: Up to 20,000 people and 20,000 companies in one run.

How to start

Operating system| Launcher
Windows| "start.bat"
macOS| "start.command"
Linux| "start.sh"
Manual| "python -m sigil_dd"

Keep the terminal open while using the application.

08. Performance Reference

The following performance figures are reported in the project's test documentation dated 26 December 2026.

Dataset size| Browser mode| Python local mode
2,000 records| ~6 seconds| ~2 seconds
5,000 records| ~25–29 seconds| Not reported
20,000 records| Not supported| ~2 min 15 sec–2 min 35 sec

The reported 20,000-record Python run used approximately 3 GB of memory.

Actual performance depends on hardware, available memory and dataset characteristics.

09. Privacy and Security

SIGIL Due Diligence is designed for local operation and data control.

The standalone browser version operates offline and does not require uploading investigation data to an external service.

Important limitations

- Investigation files are not encrypted by the application.
- Reviewer identity is entered as text and is not independently authenticated.
- Hash-linked history is not an immutable external ledger.
- Multi-user accounts and role-based access controls are not provided.
- The application has not been independently security-certified.
- Real-world datasets have not been used in the documented tests.

Users should protect investigation files and the computers on which they are stored.

See ""SECURITY.md"" (SECURITY.md) for additional security information.

10. Testing and Validation

The project includes an automated test suite and documented browser walkthroughs.

The project's test report dated 26 December 2026 records:

- 201 Python tests reported as passing.
- Browser walkthroughs across Chromium, Edge, Firefox and WebKit.
- English and French interface checks.
- Matching and ownership analysis checks.
- BODS integration checks.
- Investigation history and input-handling checks.
- A manual walkthrough on one Android phone.

The report also identifies areas not covered by testing, including real-world datasets, actual screen-reader use, Safari on a Mac and additional mobile devices.

These are project-reported results, not independent certification.

Full test documentation: ""docs/TEST_RESULTS.md"" (docs/TEST_RESULTS.md).

11. Language Support

The application supports:

- English
- French

12. Community Participation

The Community Edition is intended to support evaluation, learning, experimentation and constructive feedback.

Community members can contribute by:

- Reporting software defects.
- Identifying usability problems.
- Reviewing documentation.
- Testing supported data formats.
- Suggesting improvements.
- Contributing code in accordance with the project's licence.

Please review the project's security guidance before submitting vulnerability information.

13. Project Status

SIGIL Due Diligence — Community Edition

Current release: "1.0.0-preview.1"

The Community Edition provides access to the documented investigative functionality while further development, testing and refinement continue.

This is a preview release and should not be interpreted as a certified production system or an institutional endorsement.

14. Licence

SIGIL Due Diligence is distributed under the Mozilla Public License 2.0 (MPL-2.0).

See the ""LICENSE"" (LICENSE) file for the complete terms.

Copyright © 2026 SIGIL SARL.

Third-party notices and trademark information are provided in the corresponding repository documentation where applicable.

---

<p align="center">SIGIL SARL

Sovereign Integrity Governance Infrastructure Labs

Building sovereign infrastructure for integrity, transparency and institutional accountability.

</p>
