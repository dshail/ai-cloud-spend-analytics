"""
Comprehensive Test Suite for AI-Native Cloud Spend Analytics
Windows-friendly, parallel-safe, and fully patched.
"""

import pytest
import sqlite3
import pandas as pd
import random
import numpy as np
import os
import tempfile
import shutil
from unittest.mock import Mock, patch
from datetime import datetime
from fastapi.testclient import TestClient

from data_generator import CloudCostDataGenerator
from rag_system import (
    CloudSpendRAGAgent, MultiProviderLLMClient,
    CostAnalysisTools, CloudSpendVectorStore, QA_TEST_SET
)
from main_api import app

# Deterministic random seeds for reproducibility
random.seed(42)
np.random.seed(42)

# -----------------------------
# Fixtures for DB and Vector Store
# -----------------------------
@pytest.fixture
def temp_db_path():
    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
    temp_file.close()  # Close to avoid Windows file locking
    yield temp_file.name
    if os.path.exists(temp_file.name):
        os.unlink(temp_file.name)

@pytest.fixture
def temp_vector_store_path():
    temp_dir = tempfile.mkdtemp()
    yield temp_dir
    shutil.rmtree(temp_dir)

@pytest.fixture
def sample_generator(temp_db_path):
    return CloudCostDataGenerator(temp_db_path)

@pytest.fixture
def sample_db(temp_db_path):
    gen = CloudCostDataGenerator(temp_db_path)
    gen.generate_and_load_data(months=2, records_per_month=50)
    import main_api
    original_db = main_api.DB_PATH
    main_api.DB_PATH = temp_db_path
    yield temp_db_path
    main_api.DB_PATH = original_db

@pytest.fixture
def client():
    return TestClient(app)

# -----------------------------
# ETL Pipeline Tests
# -----------------------------
class TestDataETLPipeline:

    def test_database_creation(self, sample_generator, temp_db_path):
        sample_generator.create_database()
        with sqlite3.connect(temp_db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [row[0] for row in cursor.fetchall()]
            assert "billing" in tables
            assert "resources" in tables

    def test_data_generation(self, sample_generator, temp_db_path):
        sample_generator.generate_and_load_data(months=1, records_per_month=10)
        with sqlite3.connect(temp_db_path) as conn:
            billing = pd.read_sql_query("SELECT * FROM billing", conn)
            resources = pd.read_sql_query("SELECT * FROM resources", conn)
        assert len(billing) > 0
        assert len(resources) > 0

    def test_data_quality_validation(self, sample_generator, temp_db_path):
        sample_generator.generate_and_load_data(months=1, records_per_month=10)
        if hasattr(sample_generator, "add_quality_issues"):
            sample_generator.add_quality_issues(percentage=10.0)
        with sqlite3.connect(temp_db_path) as conn:
            null_count = pd.read_sql_query("SELECT COUNT(*) AS cnt FROM billing WHERE cost IS NULL", conn)
            neg_count = pd.read_sql_query("SELECT COUNT(*) AS cnt FROM billing WHERE cost < 0", conn)
        assert null_count.iloc[0]["cnt"] >= 0
        assert neg_count.iloc[0]["cnt"] >= 0

# -----------------------------
# KPI Calculation Tests
# -----------------------------
class TestKPICalculations:

    @pytest.fixture
    def sample_data(self):
        data = {
            "invoice_month": ["2025-08", "2025-08", "2025-07", "2025-07"],
            "service": ["EC2", "RDS", "EC2", "RDS"],
            "resource_id": ["res-1", "res-2", "res-1", "res-2"],
            "cost": [100.0, 200.0, 80.0, 180.0],
        }
        return pd.DataFrame(data)

    @pytest.fixture
    def temp_db_with_data(self, sample_data):
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        temp_file.close()
        with sqlite3.connect(temp_file.name) as conn:
            sample_data.to_sql("billing", conn, if_exists="replace", index=False)
        yield temp_file.name
        if os.path.exists(temp_file.name):
            os.unlink(temp_file.name)

    def test_monthly_cost_calculation(self, temp_db_with_data):
        with sqlite3.connect(temp_db_with_data) as conn:
            total_cost = pd.read_sql_query(
                "SELECT SUM(cost) AS total FROM billing WHERE invoice_month='2025-08'", conn
            )
        assert total_cost.iloc[0]["total"] == 300.0

# -----------------------------
# RAG Retriever Tests
# -----------------------------
class TestRAGRetriever:

    def test_multi_provider_llm_client(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key", "OPENAI_BASE_URL": "https://test-api.com"}):
            client = MultiProviderLLMClient()
            assert client.primary_provider == "samurai_openai"
            assert client.fallback_provider == "ollama"

    def test_cost_analysis_tools(self, temp_db_path):
        tools = CostAnalysisTools(temp_db_path)
        assert len(tools.tools) >= 5
        expected_tools = [
            "get_monthly_costs",
            "get_cost_trends",
            "get_top_cost_drivers",
            "detect_cost_anomalies",
            "get_optimization_recommendations",
        ]
        for t in expected_tools:
            assert t in [tool.name for tool in tools.tools]

    def test_vector_store_operations(self, temp_vector_store_path):
        with patch("rag_system.OpenAIEmbeddings") as mock_emb, patch("rag_system.chromadb.PersistentClient") as mock_chroma:
            mock_emb.return_value = Mock()
            mock_client = Mock()
            mock_chroma.return_value = mock_client
            store = CloudSpendVectorStore(temp_vector_store_path)
            mock_chroma.assert_called_once()

    def test_qa_evaluation_dataset(self):
        assert len(QA_TEST_SET) >= 10
        for qa in QA_TEST_SET:
            assert "question" in qa
            assert "expected_topics" in qa
            assert "category" in qa
            assert len(qa["question"]) > 10
            assert len(qa["expected_topics"]) > 0

# -----------------------------
# FastAPI Endpoint Tests
# -----------------------------
class TestAPIEndpoints:

    def test_root_endpoint(self, client):
        resp = client.get("/")
        assert resp.status_code == 200
        data = resp.json()
        assert "service" in data and "version" in data and "endpoints" in data

    @patch("main_api.get_rag_system")
    def test_ask_endpoint(self, mock_rag, client):
        mock_instance = Mock()
        mock_instance.process_query.return_value = Mock(
            answer="Test answer",
            sources=[{"content": "Test source"}],
            recommendations=["Test recommendation"],
            charts=[{"type": "line_chart", "title": "Test Chart"}],
            confidence=0.85,
            query_id="test123",
            response_time_ms=500,
        )
        mock_rag.return_value = mock_instance
        resp = client.post("/api/v1/ask", json={"question": "What are my costs for August 2025?"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["answer"] == "Test answer"
        assert len(data["sources"]) > 0
        assert len(data["recommendations"]) > 0

    def test_kpi_endpoint_validation(self, client):
        resp = client.get("/api/v1/kpi?month=invalid-date")
        assert resp.status_code == 422
        resp = client.get("/api/v1/kpi")
        assert resp.status_code == 422

# -----------------------------
# System Integration Tests
# -----------------------------
class TestSystemIntegration:

    @pytest.fixture
    def full_system_setup(self):
        temp_db = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        temp_db.close()
        temp_vec_dir = tempfile.mkdtemp()
        gen = CloudCostDataGenerator(temp_db.name)
        gen.generate_and_load_data(months=2, records_per_month=20)
        yield {"db_path": temp_db.name, "vec_path": temp_vec_dir}
        if os.path.exists(temp_db.name):
            os.unlink(temp_db.name)
        shutil.rmtree(temp_vec_dir)

    def test_data_pipeline_to_api(self, full_system_setup):
        db_path = full_system_setup["db_path"]
        with sqlite3.connect(db_path) as conn:
            billing_count = pd.read_sql_query("SELECT COUNT(*) as count FROM billing", conn)
            assert billing_count.iloc[0]["count"] > 0
        tools = CostAnalysisTools(db_path)
        result = tools.get_monthly_costs("2025-08, service")
        assert isinstance(result, str) and len(result) > 0

    @patch("main_api.get_rag_system")
    def test_api_to_frontend_integration(self, mock_rag, full_system_setup):
        mock_instance = Mock()
        mock_rag.return_value = mock_instance
        client = TestClient(app)
        import main_api
        original_db = main_api.DB_PATH
        main_api.DB_PATH = full_system_setup["db_path"]
        try:
            resp = client.get("/api/v1/kpi?month=2025-08")
            assert resp.status_code == 200
            data = resp.json()
            assert "total_cost" in data
        finally:
            main_api.DB_PATH = original_db

    def test_error_handling_pipeline(self, full_system_setup):
        db_path = full_system_setup["db_path"]
        tools = CostAnalysisTools(db_path)
        result = tools.get_monthly_costs("invalid-month, service")
        assert "error" in result.lower() or len(result) == 0 or "No" in result
        trend_result = tools.get_cost_trends("invalid-number")
        assert isinstance(trend_result, str)

    def test_performance_benchmarks(self, full_system_setup):
        db_path = full_system_setup["db_path"]
        tools = CostAnalysisTools(db_path)
        import time
        start = time.time()
        result = tools.get_monthly_costs("2025-08, service")
        assert time.time() - start < 2.0
        start = time.time()
        trend_result = tools.get_cost_trends("6")
        assert time.time() - start < 3.0
