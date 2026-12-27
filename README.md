<!--
SIGIL Due Diligence
Community Edition · Preview 1.0.0-preview.1
-->

<div align="center">

# SIGIL Due Diligence

### Investigative intelligence. Entity resolution. Beneficial ownership.

**A locally operated investigation workspace for connecting records, reviewing identity candidates, analysing ownership structures and producing evidence-backed reports.**

[![Community Edition](https://img.shields.io/badge/Edition-Community%20Edition-25282B?style=for-the-badge)](https://github.com/thuram-nana/Due-Diligence-Beneficial-Ownership-)
[![Preview](https://img.shields.io/badge/Release-Preview-E0623F?style=for-the-badge)](https://github.com/thuram-nana/Due-Diligence-Beneficial-Ownership-/releases)
[![Version](https://img.shields.io/badge/Version-1.0.0--preview.1-64748b?style=for-the-badge)](CHANGELOG.md)
[![MPL-2.0](https://img.shields.io/badge/License-MPL--2.0-2563eb?style=for-the-badge)](LICENSE)
[![BODS](https://img.shields.io/badge/Data%20standard-BODS%200.4-0f766e?style=for-the-badge)](https://standard.openownership.org/)

**Developed by SIGIL SARL**  
*Sovereign Integrity Governance Infrastructure Labs*

</div>

---

## Contents

- [Overview](#overview)
- [Community Edition](#community-edition)
- [Investigation workflow](#investigation-workflow)
- [Core capabilities](#core-capabilities)
- [System architecture](#system-architecture)
- [Supported data formats](#supported-data-formats)
- [Operating modes](#operating-modes)
- [Performance reference](#performance-reference)
- [Privacy, security and limitations](#privacy-security-and-limitations)
- [Testing](#testing)
- [Languages](#languages)
- [Project structure](#project-structure)
- [Community participation](#community-participation)
- [Project status](#project-status)
- [Licence and acknowledgements](#licence-and-acknowledgements)

---

## Overview

SIGIL Due Diligence is an investigative application developed by **SIGIL SARL**. It helps investigators, researchers and organisations analyse fragmented records, identify candidate relationships between people and companies, examine beneficial ownership structures, and prepare reports in which investigative decisions can be traced to their supporting evidence.

The application brings together:

- Source-data ingestion and record processing.
- Entity resolution and candidate matching.
- Human review of potential identity matches.
- Direct and indirect beneficial ownership analysis.
- Investigation and evidence management.
- Inconsistency detection.
- Investigative reporting and exports.
- Hash-linked investigation history.

The system is built around a core investigative rule:

> **A potential match is not proof of identity. An ownership relationship must be supported by evidence.**

Similarity scores and algorithmic candidates are not treated as established facts. Records are not automatically merged. Investigators review candidate matches and decide whether to support, reject or leave them unresolved. Ownership analysis is based on supported identity links and source declarations.

## Community Edition

This repository contains the **SIGIL Due Diligence Community Edition**, preview release **1.0.0-preview.1**.

The Community Edition makes core investigative capabilities available for community evaluation, research, experimentation and feedback. It is intended to support practical use and iterative improvement while the platform continues to develop.

### Community Edition at a glance

| Attribute | Details |
|---|---|
| Product | SIGIL Due Diligence |
| Edition | Community Edition |
| Release channel | Preview |
| Version | 1.0.0-preview.1 |
| Developer | SIGIL SARL |
| Licence | Mozilla Public License 2.0 (MPL-2.0) |
| Data standard | Beneficial Ownership Data Standard (BODS) 0.4 |
| Interfaces | English and French |
| Operating modes | Standalone browser and local Python |

### Included capabilities

- Standalone browser operation.
- Offline investigation capability in standalone mode.
- Local Python operating mode for larger datasets.
- Entity resolution and record matching.
- Beneficial ownership reconstruction and analysis.
- Human-reviewed matching decisions.
- Evidence-linked investigation records.
- BODS 0.4 interoperability.
- Investigation reports and data exports.
- Hash-linked investigation history.
- English and French interfaces.

This is a preview release. It does not represent institutional accreditation, independent security certification, production approval or endorsement by a government or international organisation.

## Investigation workflow

SIGIL Due Diligence follows a structured process from investigation creation and source collection through identity review, ownership analysis and reporting.

The workflow preserves the distinction between original source information, algorithmically generated candidates, investigator decisions and ownership conclusions.

### End-to-end workflow

```mermaid
flowchart TD
    A([Start investigation]) --> B[01 · Create investigation]
    B --> C[Define purpose and legal basis]
    C --> D[02 · Import source records]
    D --> E[CSV · XLSX · JSON · BODS 0.4]
    E --> F[03 · Read and process records]
    F --> G[04 · Entity resolution]
    G --> H[Generate candidate matches]
    H --> I[Compare attributes and source evidence]
    I --> J{05 · Human review}
    J -->|Supported| K[Supported identity link]
    J -->|Rejected| L[Rejected candidate]
    J -->|Unresolved| M[Leave open for further review]
    K --> N[06 · Ownership reconstruction]
    N --> O[Build ownership relationships]
    O --> P[07 · Consistency checks]
    P --> Q[Identify inconsistencies and evidence gaps]
    Q --> R[08 · Investigative reporting]
    R --> S[Export reports and evidence]
    S --> T[09 · Review investigation history]
    T --> U([Investigation output])

    classDef start fill:#172554,stroke:#3b82f6,color:#fff,stroke-width:2px
    classDef process fill:#25282b,stroke:#64748b,color:#fff
    classDef decision fill:#422006,stroke:#e0623f,color:#fff,stroke-width:2px
    classDef output fill:#123524,stroke:#22a06b,color:#fff,stroke-width:2px
    class A start
    class B,C,D,E,F,G,H,I,K,L,M,N,O,P,Q,R,S,T process
    class J decision
    class U output
```

### Workflow stages

| Stage | Activity | Result |
|---|---|---|
| 01 | Create an investigation | Investigation workspace |
| 02 | Import source records | Imported source datasets |
| 03 | Read and process records | Structured records |
| 04 | Entity resolution | Candidate matches |
| 05 | Human review | Supported, rejected or unresolved decisions |
| 06 | Ownership reconstruction | Evidence-supported ownership relationships |
| 07 | Consistency checks | Identified inconsistencies and gaps |
| 08 | Investigative reporting | Reports and evidence exports |
| 09 | History review | Traceable investigation events |

### Human review is central

A matching algorithm can identify similarities between records. Similarity alone cannot establish that two records refer to the same person or company.

Investigators can:

- Support a candidate match.
- Reject a candidate match.
- Leave a candidate unresolved.
- Review the available attributes and source evidence.
- Record the rationale for a decision.

Ownership reconstruction uses supported identity relationships and source declarations. A possible match is not silently converted into an ownership fact.

## Core capabilities

### 1. Entity resolution

Identify candidate relationships across records originating from different sources.

Capabilities include:

- Name comparison and normalization.
- Name-variant processing.
- Attribute comparison.
- Candidate match generation.
- Evidence review.
- Human-supported identity decisions.

### 2. Beneficial ownership analysis

Analyse direct and indirect ownership relationships between legal entities and natural persons.

Capabilities include:

- Ownership relationship reconstruction.
- Multi-level ownership tracing.
- Indirect ownership calculations.
- Ownership structure visualisation.
- Circular ownership detection.
- Source-linked ownership information.

Indirect ownership calculations use ownership percentages along a path. The application does not independently establish ownership when underlying source information is absent or unsupported.

### 3. Investigation management

Organise investigative work into individual cases. An investigation can contain:

- Imported source datasets.
- Candidate matches and review decisions.
- Ownership relationships.
- Investigation notes and evidence references.
- Reports and exports.
- Recorded investigation events.

### 4. Inconsistency detection

Identify information that requires additional examination, including:

- Conflicting ownership declarations.
- Ownership percentages exceeding 100%.
- Potential circular ownership.
- Contradictory identity decisions.
- Unresolved identity relationships.

These findings are investigative indicators. They are not automatic determinations of fraud, misconduct or wrongdoing.

### 5. Evidence and investigation history

The application maintains a hash-linked history of investigation events. This can help identify certain alterations to recorded events.

The history is **tamper-evident, not tamper-proof**. A person who controls the complete investigation file may be able to rebuild the history. Independent retention of verification data is necessary for stronger assurance.

### 6. Investigative reporting

Generate reports that connect investigative conclusions to the records and evidence supporting them. Reporting can include:

- Source references and record-level information.
- Matching decisions and review rationale.
- Ownership relationships.
- Identified inconsistencies.
- Investigation history.

## System architecture

SIGIL Due Diligence combines source readers, matching engines, investigation management, ownership analysis, validation and reporting.

### Logical architecture

```mermaid
flowchart TB
    subgraph INPUT["DATA INPUT"]
        CSV["CSV files"]
        XLSX["Excel files"]
        JSON["JSON files"]
        BODS["BODS 0.4 data"]
    end

    subgraph CORE["SIGIL DUE DILIGENCE CORE"]
        READERS["Source readers"]
        MATCH["Entity resolution engine"]
        CASE["Investigation and casework"]
        OWNERSHIP["Ownership analysis"]
        VALIDATION["Consistency checks"]
        REPORTS["Reporting engine"]

        READERS --> MATCH
        MATCH --> CASE
        CASE --> OWNERSHIP
        OWNERSHIP --> VALIDATION
        VALIDATION --> REPORTS
    end

    subgraph EVIDENCE["INVESTIGATION EVIDENCE"]
        ORIGINAL["Source records"]
        DECISIONS["Human review decisions"]
        EVENTS["Hash-linked event history"]
        OUTPUT["Reports and exports"]
    end

    INPUT --> READERS
    READERS --> ORIGINAL
    CASE --> DECISIONS
    CASE --> EVENTS
    REPORTS --> OUTPUT
```

### Repository components

| Directory | Responsibility |
|---|---|
| `engine/ddlink/` | Record matching engine |
| `engine/namevariants/` | Name-variant processing |
| `sigil_dd/` | Main application and backend |
| `sigil_dd/bods/` | BODS integration |
| `sigil_dd/demo/` | Invented demonstration datasets |
| `web/` | Frontend application |
| `tests/` | Automated tests |
| `docs/` | Documentation and test results |

## Supported data formats

| Format | Support |
|---|---|
| CSV | Supported |
| XLSX | Supported |
| JSON | Supported |
| BODS 0.4 | Supported |

### Beneficial Ownership Data Standard

SIGIL Due Diligence includes support for the **Beneficial Ownership Data Standard (BODS) version 0.4**, published by [Open Ownership](https://standard.openownership.org/).

BODS provides a structured approach to representing beneficial ownership information. The application uses the standard for interoperability. This does not mean that Open Ownership has reviewed, certified or endorsed SIGIL Due Diligence.

## Operating modes

SIGIL Due Diligence provides two operating modes.

### A. Standalone browser mode

The standalone application runs directly from the `SIGIL-Due-Diligence.html` file.

**Characteristics**

- No installation required.
- Works offline.
- No external application dependency for the standalone file.
- Investigation work is stored in the browser.
- Investigations can be saved as a file.

**Documented capacity:** up to 5,000 people and 5,000 companies in one run.

**Supported browsers:** recent desktop versions of Chrome, Edge, Firefox and Safari.

**How to start**

1. Download the project package or standalone HTML file.
2. If you downloaded the ZIP package, extract it.
3. Open `SIGIL-Due-Diligence.html` in a supported browser.
4. Follow the interactive application guide.

### B. Python local mode

Python mode is designed for larger investigations and runs locally.

**Requirements**

- Python 3.10 or newer.
- Approximately 3 GB of memory for the documented upper capacity.

**Documented capacity:** up to 20,000 people and 20,000 companies in one run.

**Launch options**

| Operating system | Launcher |
|---|---|
| Windows | `start.bat` |
| macOS | `start.command` |
| Linux | `start.sh` |
| Manual | `python -m sigil_dd` |

Keep the terminal open while using the application.

## Performance reference

The following figures are reported in the project's test documentation dated 26 December 2026. They are reference results, not performance guarantees.

| Dataset size | Browser mode | Python local mode |
|---|---:|---:|
| 2,000 records | Approximately 6 seconds | Approximately 2 seconds |
| 5,000 records | Approximately 25–29 seconds | Not reported |
| 20,000 records | Not supported | Approximately 2 min 15 sec–2 min 35 sec |

The reported 20,000-record Python run used approximately 3 GB of memory. Actual performance depends on hardware, available memory and dataset characteristics.

## Privacy, security and limitations

SIGIL Due Diligence is designed for local operation and data control.

The standalone browser version operates offline and does not require investigation data to be uploaded to an external service.

### Important limitations

- Investigation files are not encrypted by the application.
- Reviewer identity is entered as text and is not independently authenticated.
- Hash-linked history is not an immutable external ledger.
- Multi-user accounts and role-based access controls are not provided.
- The application has not been independently security-certified.
- The documented tests use invented datasets, not real-world investigation data.

Users are responsible for protecting investigation files and the computers on which they are stored. Do not use the preview release as the sole basis for high-impact decisions without appropriate independent verification and institutional controls.

## Testing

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

These are **project-reported test results**, not independent certification or an external security audit.

See [docs/TEST_RESULTS.md](docs/TEST_RESULTS.md) for the detailed report.

## Languages

The application supports:

- English
- French

## Community participation

The Community Edition is intended to support evaluation, learning, experimentation and constructive feedback.

Community members can contribute by:

- Reporting software defects.
- Identifying usability problems.
- Reviewing documentation.
- Testing supported data formats.
- Suggesting improvements.
- Contributing code in accordance with the project's licence.

Please avoid publishing sensitive personal, investigative or security information in public issues. Use appropriate private channels for sensitive disclosures.

## Project status

**SIGIL Due Diligence — Community Edition**  
Current release: **1.0.0-preview.1**

The Community Edition provides access to the documented investigative functionality while further development, testing and refinement continue.

This is a preview release. It should not be interpreted as a certified production system, regulatory accreditation or institutional endorsement.

## Licence and acknowledgements

SIGIL Due Diligence is distributed under the **Mozilla Public License 2.0 (MPL-2.0)**. See the [LICENSE](LICENSE) file for the complete terms.

Copyright © 2026 SIGIL SARL.

Third-party notices and applicable licence information are provided in:

- [NOTICE](NOTICE)
- [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)
- [LICENSES/](LICENSES/)

BODS is published by [Open Ownership](https://standard.openownership.org/). SIGIL Due Diligence's use of the standard does not imply endorsement by Open Ownership.

---

<div align="center">

**SIGIL SARL**  
*Sovereign Integrity Governance Infrastructure Labs*

Building sovereign infrastructure for integrity, transparency and institutional accountability.

[Repository](https://github.com/thuram-nana/Due-Diligence-Beneficial-Ownership-) · [Changelog](CHANGELOG.md) · [Licence](LICENSE)

</div>
