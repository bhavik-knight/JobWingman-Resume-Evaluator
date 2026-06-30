# LLM Routing and Fallback State Machine

This document details the state machine governing LLM routing, Gemini API execution, and the local Ollama fallback loop used to process resume scoring and evaluations robustly.

## State Machine Diagram

```mermaid
stateDiagram-v2
    [*] --> EvaluatingRequest : Incoming Request
    
    state EvaluatingRequest {
        [*] --> CheckModelProvider
        CheckModelProvider --> GoogleGeminiState : provider == "gemini" && google_key present
        CheckModelProvider --> LocalOllamaLoop : provider == "ollama" || key missing
        
        state GoogleGeminiState {
            [*] --> QueryGemini
            QueryGemini --> ValidateGeminiResponse : HTTP 200 OK
            ValidateGeminiResponse --> GeminiSuccess : Valid JSON Schema
            ValidateGeminiResponse --> GeminiFail : Schema/Network Fail
            GeminiSuccess --> [*]
            GeminiFail --> [*]
        }
        
        state LocalOllamaLoop {
            [*] --> LoadLocalRubric
            LoadLocalRubric --> QueryModel1 : Try qwen3-coder:latest
            
            QueryModel1 --> ValidateModel1 : Response Received
            ValidateModel1 --> OllamaSuccess : Valid JSON Schema
            ValidateModel1 --> QueryModel2 : Missing Keys / Timeout (Try llama3.1:8b)
            
            QueryModel2 --> ValidateModel2 : Response Received
            ValidateModel2 --> OllamaSuccess : Valid JSON Schema
            ValidateModel2 --> QueryModel3 : Missing Keys / Timeout (Try qwen2.5:7b)
            
            QueryModel3 --> ValidateModel3 : Response Received
            ValidateModel3 --> OllamaSuccess : Valid JSON Schema
            ValidateModel3 --> HardFailure : All Fallbacks Exhausted
            
            OllamaSuccess --> [*]
            HardFailure --> [*]
        }
    }
    
    GoogleGeminiState --> SuccessState : GeminiSuccess
    GoogleGeminiState --> LocalOllamaLoop : GeminiFail (Automatic Cloud-to-Local Fallback)
    LocalOllamaLoop --> SuccessState : OllamaSuccess
    LocalOllamaLoop --> FailureState : HardFailure
    
    SuccessState --> [*] : Return Scores and Recommendations
    FailureState --> [*] : Throw HTTP 500 error
```

## Detailed Transitions

1. **CheckModelProvider**: Inspects the client-specified provider parameter and verifies the presence of the `GOOGLE_API_KEY` system environment variable.
2. **Google Gemini Route**: Attempts execution against `gemini-1.5-flash`. If schema constraints (e.g. required JSON keys) are not met or a request limit occurs, it falls back immediately to local execution.
3. **Local Ollama Loop**: Iteratively attempts inference over local models.
   - **`qwen3-coder:latest`**: First preference, high schema accuracy.
   - **`llama3.1:8b`**: Second preference, strong logical formatting.
   - **`qwen2.5:7b`**: Last fallback, robust generic generation.
4. **Hard Failure**: Initiates FastAPI error handler blocks if no model generates valid schema outputs.

## Linked Documents
- [System Architecture](architecture.md)
- [Process Flow Diagram](process_flow.md)
- [Request Lifecycle Sequence Diagram](sequence_diagram.md)
- [Go back to README](../README.md)
