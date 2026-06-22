#!/usr/bin/env bash
set -e

# Make sure we are in the script directory
CWD="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$CWD"

echo "=========================================================="
echo "   JobWingman Resume Evaluator - Automated Setup & Run"
echo "=========================================================="

# 1. Install / Verify Ollama
if ! command -v ollama &> /dev/null; then
    echo "[+] Ollama is not installed. Installing Ollama..."
    curl -fsSL https://ollama.com/install.sh | sh
else
    echo "[✓] Ollama is already installed."
fi

# Start Ollama service if not running
if ! pgrep ollama &> /dev/null; then
    echo "[+] Starting Ollama server in the background..."
    ollama serve > /dev/null 2>&1 &
    sleep 5
fi

# Pull target model
echo "[+] Pulling Ollama target model qwen2.5:7b..."
ollama pull qwen2.5:7b

# 2. Install / Verify UV
if ! command -v uv &> /dev/null; then
    echo "[+] uv is not installed. Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
else
    echo "[✓] uv is already installed."
fi

# Sync local environment
echo "[+] Syncing local Python environment..."
uv sync

# 3. Verify / Run PostgreSQL Docker Container
if ! command -v docker &> /dev/null; then
    echo "[!] Error: Docker is not installed or not in PATH."
    echo "Please install Docker to run the database and container."
    exit 1
fi

echo "[+] Verifying PostgreSQL database container..."
if [ "$(docker ps -q -f name=jobwingman-postgres)" ]; then
    echo "[✓] Postgres container is already running."
else
    if [ "$(docker ps -aq -f name=jobwingman-postgres)" ]; then
        echo "[+] Starting existing stopped Postgres container..."
        docker start jobwingman-postgres
    else
        echo "[+] Starting a new Postgres container (jobwingman-postgres)..."
        docker run -d \
            --name jobwingman-postgres \
            -p 5432:5432 \
            -e POSTGRES_USER=postgres \
            -e POSTGRES_PASSWORD=postgres \
            -e POSTGRES_DB=jobwingman \
            postgres:15-alpine
    fi
    # Wait for postgres to be ready
    echo "Waiting for PostgreSQL database to start up..."
    sleep 3
fi

# 4. Generate .env file if missing
if [ ! -f .env ]; then
    echo "[+] Generating .env file from .env.example..."
    cp .env.example .env
    # Default to host database address for postgres connectivity
    echo "DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:5432/jobwingman" >> .env
fi

# 5. Build and Run JobWingman-Resume-Evaluator Docker
echo "[+] Building JobWingman-Resume-Evaluator docker image..."
docker build -t jobwingman-resume-evaluator .

echo "[+] Running JobWingman-Resume-Evaluator docker container..."
# Using --network host on Linux allows seamless connection to host's Ollama and Postgres
docker run --rm -it --network host --env-file .env jobwingman-resume-evaluator
