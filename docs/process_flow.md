# Resume Ingestion Process Flow

This document details the multi-stage parsing and normalization pipeline that transforms unstructured input files into verified, high-fidelity JSON.

## Process Flow Diagram

```mermaid
flowchart TD
    Start([Upload Resume PDF]) --> Ingest[Extract Raw Bytes]
    
    subgraph Conversion_Stage ["Stage 1: Document Conversion"]
        Ingest --> PyMuPDFConvert["Convert PDF to Markdown via PyMuPDF"]
        PyMuPDFConvert --> ExtractLinks["Extract Interactive PDF Links/Hyperlinks"]
    end

    subgraph Segmentation_Stage ["Stage 2: Layout Segmentation"]
        ExtractLinks --> LayoutSegment["Segment Markdown into Core Sections (Regex/Heuristics)"]
        LayoutSegment --> CleanMarkdown["Restore Scrambled Table Boundaries & Headers"]
    end

    subgraph LLM_Extraction_Stage ["Stage 3: Sub-Agent Ingestion"]
        CleanMarkdown --> ExtractSec["Parse Core Sections Sequentially via Local LLMs"]
        ExtractSec --> MapSkills["Map Skills (Languages, Frameworks, etc.)"]
        ExtractSec --> MapExp["Map Professional Experiences"]
        ExtractSec --> MapEdu["Map Education Records"]
        ExtractSec --> MapProj["Map Portfolio Projects"]
    end

    subgraph Arbitration_Stage ["Stage 4: Structural Arbitration"]
        MapSkills & MapExp & MapEdu & MapProj --> GRPOArbitration["GRPO Arbitrator Cross-Reference Pass"]
        GRPOArbitration --> AuditCheck{"Is Hallucination Drift Detected?"}
        AuditCheck -- Yes --> CorrectData["Rewrite/Heal Broken JSON keys & values"]
        AuditCheck -- No --> SchemaValidate["Validate Schema against StructuredResume Pydantic Model"]
    end

    subgraph Normalization_Stage ["Stage 5: Schema Normalization"]
        CorrectData & SchemaValidate --> NormalizationPass["Normalize Emails (mailto) & Social Handles"]
        NormalizationPass --> MatchLinks["Inject Contextual Hyperlinks back into Resume Nodes"]
    end

    MatchLinks --> End([Return Clean JSON Structure])

    classDef stage fill:#f0fdf4,stroke:#16a34a,color:#14532d;
    classDef check fill:#fef3c7,stroke:#d97706,color:#78350f;
    classDef process fill:#eff6ff,stroke:#2563eb,color:#1e3a8a;
    
    class PyMuPDFConvert,ExtractLinks,LayoutSegment,CleanMarkdown,ExtractSec,MapSkills,MapExp,MapEdu,MapProj,GRPOArbitration,CorrectData,NormalizationPass,MatchLinks process;
    class AuditCheck check;
    class Start,End stage;
```

## Detailed Stage Analysis

1. **Document Conversion**: Natively extracts raw visual contents. Employs lightweight regex fallback logic to intercept raw bytes if PyMuPDF metadata links are missing.
2. **Layout Segmentation**: Standardizes headers to segment content cleanly into structural blocks.
3. **Sub-Agent Ingestion**: Divides extraction tasks across separate sub-loops so models maintain a high attention budget, bypassing token limit issues.
4. **Structural Arbitration**: A verification pass auditing the output keys to prevent models from dropping content or hallucinating items.
5. **Schema Normalization**: A deterministic phase mapping fields and injecting links before validation.

## Linked Documents
- [System Architecture](architecture.md)
- [LLM State Machine](state_machine.md)
- [Request Lifecycle Sequence Diagram](sequence_diagram.md)
- [Go back to README](../README.md)
