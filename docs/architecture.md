# System Architecture

This document describes the high-level system architecture of the JobWingman Resume Evaluator microservice.

## System Architecture Diagram

```mermaid
graph TD
    Client[Client / Frontend] -->|HTTP Requests| API[FastAPI Gateway]
    
    subgraph FastAPI_API ["FastAPI Routes"]
        API --> RouteParse["/api/v1/parse (Upload Resume)"]
        API --> RouteExtract["/api/v1/extract-structured"]
        API --> RouteEvaluate["/api/v1/evaluate"]
        API --> RouteCompile["/api/v1/compile-typst"]
        API --> RouteEmail["/api/v1/generate-email"]
    end

    subgraph Service_Logic ["Core Services"]
        RouteParse --> Ingestion["Extraction Orchestrator"]
        RouteExtract --> Ingestion
        RouteEvaluate --> Evaluation["Evaluation Engine"]
        RouteCompile --> TypstComp["Typst Compilation Engine"]
    end

    subgraph Data_Flow ["Ingestion Pipeline"]
        Ingestion --> PyMuPDF["PyMuPDF Document Converter"]
        PyMuPDF --> Segmenter["Layout Segmenter & Heuristics"]
        Segmenter --> SubLoop["Sub-Agent Section Queries"]
        SubLoop --> Arbitrator["GRPO Arbitrator Pass"]
        Arbitrator --> Normalizer["Pydantic Validation & Link Normalizer"]
    end

    subgraph Inference_Providers ["Inference Gatekeepers"]
        SubLoop -->|Ollama/Gemini Client| LLMClient["LLM Inference Gateway"]
        Evaluation -->|Ollama/Gemini Client| LLMClient
        Arbitrator -->|Ollama/Gemini Client| LLMClient
    end

    subgraph External_APIs ["External & Native Integrations"]
        LLMClient -->|Local Route| Ollama["Ollama Host Instance (qwen2.5:7b, llama3.1:8b)"]
        LLMClient -->|Cloud Route| Gemini["Google Gemini API (gemini-1.5-flash)"]
        TypstComp -->|Shell Execution| TypstCLI["Typst CLI Compiler"]
    end

    subgraph Persistence ["Persistence Layer"]
        Ingestion -->|Log Ledger Commit| DB["PostgreSQL Database (psycopg2)"]
    end

    classDef core fill:#4f46e5,stroke:#312e81,color:#ffffff;
    classDef route fill:#0ea5e9,stroke:#0369a1,color:#ffffff;
    classDef ext fill:#10b981,stroke:#047857,color:#ffffff;
    classDef db fill:#f59e0b,stroke:#b45309,color:#ffffff;
    
    class Ingestion,Evaluation,TypstComp,Segmenter,SubLoop,Arbitrator,Normalizer core;
    class RouteParse,RouteExtract,RouteEvaluate,RouteCompile,RouteEmail route;
    class Ollama,Gemini,TypstCLI ext;
    class DB db;
```

## Architectural Component Breakdown

1. **FastAPI Gateway**: Serves as the microservice boundary, orchestrating multi-stage endpoints.
2. **Extraction Orchestrator**: Converts raw documents, schedules section parsing, and logs the process to the ledger.
3. **LLM Inference Gateway**: Abstracted query handler supporting Ollama local processing with fallback paths and cloud-based Gemini requests.
4. **Typst Compilation Engine**: Spawns host-level Typst processes to dynamically generate premium PDF structures.
5. **PostgreSQL Database**: Acts as the system auditor logging runtime metrics, raw outputs, and execution telemetry.

## Linked Documents
- [Process Flow Diagram](process_flow.md)
- [LLM State Machine](state_machine.md)
- [Request Lifecycle Sequence Diagram](sequence_diagram.md)
- [Go back to README](../README.md)
