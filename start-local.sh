#!/usr/bin/env bash
set -e

# Make sure we are in the script directory
CWD="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$CWD"

echo "=========================================================="
echo "   JobWingman Resume Evaluator - Local Start Orchestrator"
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

# 3. Generate .env file if missing
if [ ! -f .env ]; then
    echo "[+] Generating .env file from .env.example..."
    cp .env.example .env
fi

# Load variables from .env file
echo "[+] Loading configuration from .env..."
# Filter out commented lines and export non-empty configurations
export $(grep -v '^#' .env | grep -v '^[[:space:]]*$' | xargs)

# Set defaults if not defined in .env
DB_USER=${DB_USER:-postgres}
DB_PASSWORD=${DB_PASSWORD:-postgres}
DB_NAME=${DB_NAME:-jobwingman}
DB_PORT=${DB_PORT:-5432}
BASE_MODEL=${BASE_MODEL:-qwen2.5:7b}

# Pull target model
echo "[+] Pulling Ollama target model $BASE_MODEL..."
ollama pull $BASE_MODEL

# Pull fallback model if it is the default llama3.1:8b
echo "[+] Pulling fallback model llama3.1:8b..."
ollama pull llama3.1:8b

# 4. Verify / Run PostgreSQL Docker Container
if ! command -v docker &> /dev/null; then
    echo "[!] Warning: Docker is not installed. Running PostgreSQL in Docker is skipped."
    echo "If you have a local PostgreSQL instance running, please verify its connection."
else
    echo "[+] Verifying PostgreSQL database container..."
    if [ "$(docker ps -q -f name=jobwingman-postgres)" ]; then
        echo "[✓] Postgres container is already running."
    else
        if [ "$(docker ps -aq -f name=jobwingman-postgres)" ]; then
            echo "[+] Starting existing stopped Postgres container..."
            docker start jobwingman-postgres
        else
            echo "[+] Starting a new Postgres container (jobwingman-postgres) on port $DB_PORT..."
            docker run -d \
                --name jobwingman-postgres \
                -p ${DB_PORT}:5432 \
                -e POSTGRES_USER=${DB_USER} \
                -e POSTGRES_PASSWORD=${DB_PASSWORD} \
                -e POSTGRES_DB=${DB_NAME} \
                postgres:15-alpine
        fi
        # Wait for postgres to be ready
        echo "Waiting for PostgreSQL database to start up..."
        sleep 3
    fi

    # 5. Build and Run JobWingman-Resume-Evaluator Docker
    echo "[+] Building JobWingman-Resume-Evaluator docker image..."
    docker build -t jobwingman-resume-evaluator .

    echo "[+] Running JobWingman-Resume-Evaluator docker container..."
    # Using --network host on Linux allows seamless connection to host's Ollama and Postgres
    docker run --rm -it --network host --env-file .env jobwingman-resume-evaluator
fi
