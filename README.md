# JobWingman-Resume-Evaluator

JobWingman-Resume-Evaluator is a high-fidelity, deterministic resume ingestion and parsing microservice designed to convert unstructured PDF resumes into validated structured JSON structures, and align them with Job Descriptions.

## Core Architecture
The service utilizes a multi-stage sequential chunk execution loop that operates on a case-insensitive segmented markdown parsing strategy:
1. **Document Conversion**: Natively processes and converts input PDFs into structured Markdown using Docling.
2. **Scrambled Layout Preprocessing**: Automatically identifies table fragments (e.g. education details) that bleed across sections, restoring them to their correct context.
3. **Targeted Sub-Loop Ingestion**: Sequentially queries local LLM sub-agents using **qwen2.5:7b** for each main resume section (Education, Projects, Skills, and Experience).
4. **GRPO Arbitrator Pass**: Runs a structural data auditor to align the parsed sections against raw Markdown, ensuring zero hallucination drift.
5. **Pydantic Validation & Normalization**: Normalizes social links, cleans email addresses into mailto links, extracts links from projects into a dedicated array, and enforces strict type alignment.

---

## Setup & Installation

### Automated Quick Start
For a fully automated setup that installs system dependencies (`uv`, `ollama`), pulls target models (`qwen2.5:7b`), starts PostgreSQL in Docker, builds the microservice image, and runs the container with the environment loaded:
```bash
chmod +x setup-and-run.sh
./setup-and-run.sh
```

### Local Development Setup
1. **Install Dependencies**:
   Use `uv` to synchronize the environment:
   ```bash
   uv sync
   ```

2. **Environment Variables**:
   Create a `.env` file (copied from `.env.example`):
   ```ini
   LLM_API_URL=http://localhost:11434
   BASE_MODEL=qwen2.5:7b
   ```

3. **Start the Service**:
   Run Uvicorn with exactly `--workers 1` to prevent VRAM allocation conflicts and orchestrate sequential agent execution safely:
   ```bash
   uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
   ```

---

## Docker Deployment
Build and run the containerized service:
```bash
# Build the Docker image
docker build -t jobwingman-resume-evaluator .

# Run the container
docker run -p 8000:8000 --env-file .env jobwingman-resume-evaluator
```

---

## Primary Endpoints

### `POST /api/v1/parse`
Parses a resume PDF file and returns a structured JSON payload matching our strict Pydantic definitions.

**Request**:
- Content-Type: `multipart/form-data`
- Body: `file` (the resume PDF)

**Response Schema**:
```json
{
  "name": "Candidate Name",
  "email": "[email@example.com](mailto:email@example.com)",
  "phone": "+1(234)-567-8910",
  "linkedin": "[linkedin.com/in/username](https://linkedin.com/in/username)",
  "github": "[github.com/username](https://github.com/username)",
  "portfolio": "[portfolio.com](https://portfolio.com)",
  "summary": [
    "Accomplishment statement 1.",
    "Accomplishment statement 2."
  ],
  "education": [
    {
      "school": "University Name",
      "degree": "Degree Program",
      "year": "Chronological timeline"
    }
  ],
  "experience": [
    {
      "company": "Company Name",
      "role": "Job Title",
      "duration": "Start Date - End Date",
      "project_focus": "Project Name or null",
      "description": [
        "Responsibility bullet 1."
      ]
    }
  ],
  "volunteer": [
    {
      "company": "Organization Name",
      "role": "Volunteer Role",
      "duration": "Start Date - End Date",
      "project_focus": null,
      "description": [
        "Volunteer bullet 1."
      ]
    }
  ],
  "projects": [
    {
      "title": "Project Name",
      "context": "Context tags or null",
      "accomplishment_statements": [
        "Detail bullet 1.",
        "Detail bullet 2."
      ],
      "links": [
        "[Dashboard](https://url-to-dashboard)"
      ]
    }
  ],
  "skills": [
    {
      "category": "Languages",
      "items": [
        "Python",
        "SQL"
      ]
    }
  ]
}
```

---

## Documentation Deep Dives

To understand the internal workings, pipelines, and life cycle of the parsing microservice, refer to the following visual guides:

*   **[System Architecture](docs/architecture.md)**: Details structural component layouts, route boundaries, and external integration layers.
*   **[Resume Ingestion Process Flow](docs/process_flow.md)**: Visualizes the multi-stage document conversion, targeted sub-loops, and normalization pipelines.
*   **[LLM Routing & Fallback State Machine](docs/state_machine.md)**: Governs provider selection, API validations, and Ollama model retry states.
*   **[Request-Response Sequence Lifecycle](docs/sequence_diagram.md)**: Tracks complete end-to-end client-to-inference transaction paths.
