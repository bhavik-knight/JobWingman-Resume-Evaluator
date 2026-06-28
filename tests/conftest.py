import sys
from unittest.mock import MagicMock

# Mock psycopg2 connection before importing any app modules that initialize db
mock_conn = MagicMock()
mock_cur = MagicMock()
mock_conn.cursor.return_value = mock_cur
sys.modules["psycopg2"] = MagicMock()
import psycopg2
psycopg2.connect = MagicMock(return_value=mock_conn)

import pytest
from fastapi.testclient import TestClient
from app.main import app

@pytest.fixture
def client():
    return TestClient(app)

@pytest.fixture
def mock_db():
    return {
        "conn": mock_conn,
        "cur": mock_cur
    }
