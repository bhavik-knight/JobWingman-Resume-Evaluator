# Request-Response Lifecycle Sequence Diagram

This sequence diagram illustrates the lifecycle of a resume parsing and scoring request from the client boundary down to core engines and database logging.

## Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    actor Client as Client / Frontend
    participant API as FastAPI Router
    participant Orchestrator as Ingestion Orchestrator
    participant Docling as Docling / PyMuPDF
    participant Gateway as LLM Inference Gateway
    participant Ollama as Ollama Local Host
    participant DB as PostgreSQL DB

    Client->>API: POST /api/v1/parse (Upload PDF)
    activate API
    
    API->>Orchestrator: extract_resume_pipeline(raw_pdf_bytes)
    activate Orchestrator
    
    Orchestrator->>Docling: Convert PDF to Markdown text
    activate Docling
    Docling-->>Orchestrator: Markdown text
    deactivate Docling

    Orchestrator->>Docling: Extract metadata and links
    activate Docling
    Docling-->>Orchestrator: List of links
    deactivate Docling

    Orchestrator->>Orchestrator: Segment sections & clean markdown
    
    loop For each Segmented Section (Experience, Skills, Education, Projects)
        Orchestrator->>Gateway: query_sub_loop(system_prompt, section_text)
        activate Gateway
        Gateway->>Ollama: POST /api/generate (format="json")
        activate Ollama
        Ollama-->>Gateway: Raw JSON Response
        deactivate Ollama
        Gateway-->>Orchestrator: Structured Sub-Section Dictionary
        deactivate Gateway
    end

    Orchestrator->>Gateway: query_sub_loop(Arbitration Prompt)
    activate Gateway
    Gateway->>Ollama: POST /api/generate
    activate Ollama
    Ollama-->>Gateway: Verification JSON
    deactivate Ollama
    Gateway-->>Orchestrator: Verification Results
    deactivate Gateway

    Orchestrator->>Orchestrator: Pydantic Validation & Normalization
    
    Orchestrator->>DB: insert_parsing_log(parsing_metrics)
    activate DB
    DB-->>Orchestrator: Success / Ledger Committed
    deactivate DB

    Orchestrator-->>API: ExtractStructuredResponse Pydantic Model
    deactivate Orchestrator

    API-->>Client: HTTP 200 OK (Structured Resume JSON)
    deactivate API
```

## Step-by-Step Sequence Walkthrough

1. **Client Request**: Initiates the parsing request by providing the raw PDF multipart payload.
2. **Docling Ingestion**: The PDF is parsed natively and converted to standard Markdown. Link lists are extracted concurrently.
3. **Segmentation Pass**: Regex templates segment the parsed content into sections to avoid cross-contamination.
4. **Sub-Agent Processing**: Queries are dispatched to Ollama for each block.
5. **Data Arbitration**: Runs the GRPO verification pass to check for missing items.
6. **Data Normalization**: Resolves fields (e.g. mapping email tags, ordering items).
7. **Database Audit Log**: Persists processing telemetry, raw output sizes, and runtime status to PostgreSQL.
8. **Final Payload Delivery**: Validates structural consistency and returns the JSON document to the caller.

## Linked Documents
- [System Architecture](architecture.md)
- [Process Flow Diagram](process_flow.md)
- [LLM State Machine](state_machine.md)
- [Go back to README](../README.md)
