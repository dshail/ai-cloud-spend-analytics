# Technical Design Document
# AI-Native Cloud Spend Analytics Application

## Architecture Overview

### High-Level System Architecture

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Data Sources  │    │   Ingestion     │    │   Storage       │
│                 │    │                 │    │                 │
│ • CSV Files     │───▶│ • ETL Pipeline  │───▶│ • SQLite        │
│ • JSON APIs     │    │ • Data Quality  │    │ • Vector Store  │
│ • Cloud APIs    │    │ • Validation    │    │   (Chroma)      │
└─────────────────┘    └─────────────────┘    └─────────────────┘
                                                       │
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│  User Interface │    │   API Layer     │    │   AI/ML Layer   │
│                 │    │                 │    │                 │
│ • Streamlit     │◀───│ • FastAPI       │◀───│ • LangChain     │
│ • Dashboard     │    │ • REST API      │    │ • RAG Pipeline  │
│ • Chat UI       │    │ • WebSocket     │    │ • Multi-LLM     │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

### Component Architecture

```
Application Layer
├── FastAPI Backend
│   ├── Authentication & Authorization
│   ├── API Endpoints (/kpi, /ask, /recommend)
│   ├── WebSocket for real-time updates
│   └── Middleware (logging, validation, CORS)
├── Streamlit Frontend
│   ├── Dashboard with KPI visualizations
│   ├── Natural language chat interface
│   ├── Interactive cost analysis charts
│   └── Recommendation management
└── Background Services
    ├── Data ingestion scheduler
    ├── Anomaly detection engine
    └── Report generation service

Data Layer
├── Primary Database (SQLite/PostgreSQL)
│   ├── billing table (cost transactions)
│   ├── resources table (resource metadata)
│   ├── kpis table (computed metrics)
│   └── recommendations table (optimization suggestions)
├── Vector Database (Chroma)
│   ├── Document embeddings
│   ├── Cost trend summaries
│   └── FinOps knowledge base
└── Cache Layer (Redis - optional)
    ├── Query result caching
    ├── Session management
    └── Rate limiting

AI/ML Layer
├── RAG Pipeline
│   ├── Query preprocessing
│   ├── Vector similarity search
│   ├── Context retrieval
│   └── Response generation
├── LLM Integration
│   ├── OpenAI via Samurai API
│   ├── Ollama/Llama 3.1 fallback
│   └── Custom prompt templates
├── Analytics Engine
│   ├── KPI computation
│   ├── Trend analysis
│   ├── Anomaly detection
│   └── Cost forecasting
└── Recommendation Engine
    ├── Rule-based recommendations
    ├── ML-based suggestions
    └── Impact estimation
```

## Data Model

### Core Schema

#### billing table
```sql
CREATE TABLE billing (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_month TEXT NOT NULL,           -- YYYY-MM format
    account_id TEXT NOT NULL,              -- Cloud account identifier
    subscription TEXT,                     -- Subscription/project name
    service TEXT NOT NULL,                 -- Service name (EC2, RDS, etc.)
    resource_group TEXT,                   -- Resource group/namespace
    resource_id TEXT NOT NULL,             -- Unique resource identifier
    region TEXT NOT NULL,                  -- Geographic region
    usage_qty REAL DEFAULT 0,              -- Usage quantity
    unit_cost REAL DEFAULT 0,              -- Cost per unit
    cost REAL NOT NULL,                    -- Total cost
    currency TEXT DEFAULT 'USD',           -- Currency code
    tags_json TEXT,                        -- JSON string of resource tags
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_invoice_month (invoice_month),
    INDEX idx_service (service),
    INDEX idx_resource_id (resource_id),
    INDEX idx_cost (cost DESC)
);
```

#### resources table
```sql
CREATE TABLE resources (
    resource_id TEXT PRIMARY KEY,          -- Unique resource identifier
    owner TEXT,                            -- Resource owner/team
    env TEXT,                              -- Environment (prod, dev, test)
    project TEXT,                          -- Project/application name
    tags_json TEXT,                        -- JSON string of all tags
    status TEXT DEFAULT 'active',          -- Resource status
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_owner (owner),
    INDEX idx_env (env),
    INDEX idx_project (project)
);
```

#### kpis table
```sql
CREATE TABLE kpis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month TEXT NOT NULL,                   -- YYYY-MM format
    metric_name TEXT NOT NULL,             -- KPI name
    metric_value REAL NOT NULL,            -- KPI value
    metric_unit TEXT,                      -- Unit (USD, %, count)
    dimension TEXT,                        -- Dimension (service, region, etc.)
    dimension_value TEXT,                  -- Dimension value
    computed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(month, metric_name, dimension, dimension_value)
);
```

#### recommendations table
```sql
CREATE TABLE recommendations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_name TEXT NOT NULL,               -- Rule identifier
    resource_id TEXT NOT NULL,             -- Affected resource
    service TEXT,                          -- Service name
    recommendation_type TEXT NOT NULL,     -- idle, underutilized, etc.
    description TEXT NOT NULL,             -- Human-readable description
    estimated_monthly_savings REAL,       -- Estimated savings in USD
    confidence_score REAL,                -- Confidence (0-1)
    status TEXT DEFAULT 'open',            -- open, acknowledged, resolved
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    resolved_at TIMESTAMP,
    INDEX idx_status (status),
    INDEX idx_resource_id (resource_id),
    INDEX idx_created_at (created_at DESC)
);
```

### Vector Store Schema (Chroma)

```python
# Document structure for RAG
document_schema = {
    "id": str,                             # Unique document ID
    "content": str,                        # Text content for embedding
    "metadata": {
        "type": str,                       # "cost_summary", "trend", "tip"
        "month": str,                      # YYYY-MM
        "service": str,                    # Service name
        "category": str,                   # finops, optimization, trend
        "source": str,                     # Source of information
        "created_at": datetime
    }
}
```

## API Design

### RESTful Endpoints

#### Cost Analytics
```python
GET /api/v1/kpi?month=YYYY-MM
# Returns: KPI dashboard data
{
    "total_cost": float,
    "cost_change_pct": float,
    "top_services": [{"service": str, "cost": float}],
    "cost_trend": [{"month": str, "cost": float}],
    "recommendations_count": int
}

GET /api/v1/costs/trend?start_month=YYYY-MM&end_month=YYYY-MM&groupby=service
# Returns: Cost trend data for charts
{
    "data": [
        {"month": str, "service": str, "cost": float}
    ],
    "summary": {"total": float, "change_pct": float}
}

GET /api/v1/costs/breakdown?month=YYYY-MM&dimension=service
# Returns: Cost breakdown by dimension
{
    "breakdown": [
        {"dimension_value": str, "cost": float, "percentage": float}
    ]
}
```

#### AI Q&A System
```python
POST /api/v1/ask
# Request body:
{
    "question": str,
    "context": dict,  # Optional: previous conversation context
    "include_charts": bool  # Whether to generate visualizations
}

# Response:
{
    "answer": str,
    "sources": [
        {"content": str, "type": str, "relevance_score": float}
    ],
    "charts": [
        {"type": str, "data": dict, "config": dict}
    ],
    "recommendations": [str],
    "confidence": float,
    "query_id": str,
    "response_time_ms": int
}
```

#### Recommendations
```python
GET /api/v1/recommendations?status=open&limit=10
# Returns: List of optimization recommendations
{
    "recommendations": [
        {
            "id": int,
            "rule_name": str,
            "resource_id": str,
            "description": str,
            "estimated_monthly_savings": float,
            "confidence_score": float,
            "created_at": str
        }
    ],
    "total_potential_savings": float
}

POST /api/v1/recommendations/{id}/acknowledge
# Acknowledge a recommendation
{
    "status": "acknowledged",
    "notes": str
}
```

## AI/RAG Implementation

### LangChain Agent Architecture

```python
# RAG Pipeline Components
class CloudSpendRAGSystem:
    def __init__(self):
        self.vector_store = Chroma()
        self.embeddings = OpenAIEmbeddings()
        self.llm_client = MultiProviderLLM()
        self.agent = create_langchain_agent()
    
    def process_query(self, question: str) -> dict:
        """Main RAG processing pipeline"""
        # 1. Query preprocessing and intent detection
        processed_query = self.preprocess_query(question)
        
        # 2. Vector similarity search
        relevant_docs = self.vector_store.similarity_search(
            processed_query, k=5
        )
        
        # 3. Context assembly and prompt construction
        context = self.assemble_context(relevant_docs)
        prompt = self.construct_prompt(question, context)
        
        # 4. LLM response generation
        response = self.llm_client.generate(prompt)
        
        # 5. Post-processing and chart generation
        result = self.postprocess_response(response, question)
        
        return result
```

### Multi-Provider LLM Client

```python
class MultiProviderLLM:
    def __init__(self):
        self.providers = {
            "samurai_openai": SamuraiOpenAIClient(),
            "openai": OpenAIClient(),
            "ollama": OllamaClient()
        }
        self.primary = "samurai_openai"
        self.fallback = "ollama"
    
    def generate(self, prompt: str) -> str:
        try:
            return self.providers[self.primary].generate(prompt)
        except Exception as e:
            logger.warning(f"Primary LLM failed: {e}, using fallback")
            return self.providers[self.fallback].generate(prompt)
```

### Prompt Engineering

```python
SYSTEM_PROMPT = """
You are a FinOps AI assistant specializing in cloud cost analysis and optimization.
Your role is to help users understand their cloud spending through data-driven insights.

Guidelines:
- Provide specific, actionable recommendations
- Include cost figures and savings estimates when possible
- Reference the provided data sources
- Suggest follow-up analyses when appropriate
- Always prioritize accuracy over speed

Available Data Context:
- Monthly billing data by service and resource
- Resource metadata including tags and ownership
- Historical cost trends and patterns
- Existing optimization recommendations
"""

FEW_SHOT_EXAMPLES = [
    {
        "question": "What drove our compute costs up 25% last month?",
        "context": "Compute costs: $15,000 vs $12,000 previous month...",
        "answer": "Your compute costs increased by $3,000 (25%) primarily due to..."
    }
]
```

## Data Processing Pipeline

### ETL Architecture

```python
class DataPipeline:
    def __init__(self):
        self.extractors = {
            "csv": CSVExtractor(),
            "json": JSONExtractor(),
            "api": CloudAPIExtractor()
        }
        self.transformers = [
            DataValidator(),
            CostNormalizer(),
            TagEnricher(),
            KPIComputer()
        ]
        self.loader = DatabaseLoader()
    
    def process_data(self, source_config: dict):
        # Extract
        raw_data = self.extractors[source_config["type"]].extract(
            source_config["params"]
        )
        
        # Transform
        for transformer in self.transformers:
            raw_data = transformer.transform(raw_data)
        
        # Load
        self.loader.load(raw_data)
        
        # Update vector store
        self.update_vector_store(raw_data)
```

### Data Quality Checks

```python
class DataQualityValidator:
    def __init__(self):
        self.rules = [
            NullValueRule(),
            NegativeCostRule(),
            DuplicateRule(),
            DateFormatRule(),
            ServiceConsistencyRule()
        ]
    
    def validate(self, data: pd.DataFrame) -> dict:
        results = {}
        for rule in self.rules:
            rule_result = rule.check(data)
            results[rule.name] = rule_result
            
            if rule_result.severity == "critical":
                raise DataQualityException(rule_result.message)
        
        return results
```

## Technology Trade-offs

### Database Selection

**SQLite (Chosen for MVP)**
- ✅ Simple deployment, no external dependencies
- ✅ Fast for read-heavy workloads (<100GB)
- ✅ ACID compliance, good for development
- ❌ Limited concurrent writes
- ❌ Not suitable for production scale

**PostgreSQL (Production Alternative)**
- ✅ Excellent for analytical workloads
- ✅ Advanced indexing and query optimization
- ✅ JSON support for tags and metadata
- ❌ Requires additional infrastructure
- ❌ More complex deployment

### Vector Store Selection

**Chroma (Chosen)**
- ✅ Easy local deployment
- ✅ Good Python integration
- ✅ Built-in embedding management
- ✅ Lightweight for moderate scale
- ❌ Limited production features
- ❌ No distributed deployment

**Pinecone (Alternative)**
- ✅ Production-ready, managed service
- ✅ Excellent performance at scale
- ❌ External dependency and cost
- ❌ Vendor lock-in

### LLM Strategy

**Multi-Provider Approach (Chosen)**
- ✅ Flexibility and fallback options
- ✅ Cost optimization through provider switching
- ✅ Reduced vendor lock-in
- ❌ Increased complexity in implementation
- ❌ Prompt engineering for multiple models

**Single Provider (Alternative)**
- ✅ Simpler implementation
- ✅ Consistent response quality
- ❌ Vendor lock-in risk
- ❌ No fallback options

## Deployment Architecture

### Docker Compose Services

```yaml
services:
  # Main application API
  api:
    build: .
    ports: ["8000:8000"]
    environment:
      - DATABASE_URL=sqlite:///data/cloudspend.db
      - CHROMA_HOST=vector-db
    
  # Streamlit dashboard
  dashboard:
    build: ./dashboard
    ports: ["8501:8501"]
    depends_on: [api]
  
  # Vector database
  vector-db:
    image: chromadb/chroma:latest
    ports: ["8000:8000"]
    volumes: ["chroma_data:/chroma/data"]
  
  # Background task processor
  worker:
    build: .
    command: celery worker
    depends_on: [api, redis]
  
  # Redis for caching and task queue
  redis:
    image: redis:alpine
    ports: ["6379:6379"]
```

### Observability Stack

```python
# Structured logging configuration
LOGGING_CONFIG = {
    "version": 1,
    "formatters": {
        "structured": {
            "format": "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            "class": "pythonjsonlogger.jsonlogger.JsonFormatter"
        }
    },
    "handlers": {
        "file": {
            "class": "logging.FileHandler",
            "filename": "logs/app.log",
            "formatter": "structured"
        },
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "structured"
        }
    },
    "loggers": {
        "cloudspend": {"level": "INFO", "handlers": ["file", "console"]}
    }
}

# Metrics collection
class MetricsCollector:
    def __init__(self):
        self.metrics = {
            "api_requests": Counter(),
            "query_latency": Histogram(),
            "llm_tokens": Counter(),
            "cache_hits": Counter()
        }
    
    def track_query(self, query_time: float, tokens: int):
        self.metrics["query_latency"].observe(query_time)
        self.metrics["llm_tokens"].inc(tokens)
```

## Security Considerations

### Input Validation and Sanitization

```python
class SecurityMiddleware:
    def __init__(self):
        self.prompt_injection_detector = PromptInjectionDetector()
        self.rate_limiter = RateLimiter()
    
    def validate_query(self, query: str) -> bool:
        # Check for prompt injection attempts
        if self.prompt_injection_detector.is_malicious(query):
            raise SecurityException("Potential prompt injection detected")
        
        # Apply rate limiting
        if not self.rate_limiter.allow_request():
            raise RateLimitException("Too many requests")
        
        return True
```

### Data Privacy

- **No sensitive data in logs**: Filter PII and credentials
- **Local processing**: Option to run entirely offline
- **Encryption at rest**: SQLite database encryption
- **API authentication**: JWT tokens for production

## Performance Optimization

### Caching Strategy

```python
class CacheManager:
    def __init__(self):
        self.query_cache = TTLCache(maxsize=1000, ttl=300)  # 5 min TTL
        self.kpi_cache = TTLCache(maxsize=100, ttl=900)     # 15 min TTL
        self.vector_cache = LRUCache(maxsize=500)
    
    def get_cached_response(self, query_hash: str) -> Optional[dict]:
        return self.query_cache.get(query_hash)
    
    def cache_response(self, query_hash: str, response: dict):
        self.query_cache[query_hash] = response
```

### Database Optimization

```sql
-- Optimized indexes for common queries
CREATE INDEX idx_billing_month_service ON billing(invoice_month, service);
CREATE INDEX idx_billing_cost_desc ON billing(cost DESC);
CREATE INDEX idx_billing_resource_month ON billing(resource_id, invoice_month);

-- Materialized view for KPI calculations
CREATE VIEW monthly_cost_summary AS
SELECT 
    invoice_month,
    service,
    SUM(cost) as total_cost,
    COUNT(DISTINCT resource_id) as resource_count
FROM billing 
GROUP BY invoice_month, service;
```

## Risk Mitigation

### Technical Risks

1. **LLM Hallucination**
   - Mitigation: Source attribution, confidence scoring
   - Validation: Automated fact-checking against data

2. **Vector Store Performance**
   - Mitigation: Query optimization, result caching
   - Monitoring: Response time alerts

3. **Data Quality Issues**
   - Mitigation: Comprehensive validation pipeline
   - Recovery: Manual correction interface

### Operational Risks

1. **High LLM API Costs**
   - Mitigation: Intelligent caching, query optimization
   - Fallback: Local Ollama deployment

2. **Scalability Bottlenecks**
   - Mitigation: Horizontal scaling design
   - Monitoring: Performance metrics and alerts

3. **Security Vulnerabilities**
   - Mitigation: Regular security audits
   - Controls: Input validation, rate limiting

## Testing Strategy

### Unit Tests (Target: >80% Coverage)
- Data processing and validation logic
- KPI calculation algorithms
- RAG pipeline components
- API endpoint functionality

### Integration Tests
- End-to-end query processing
- Database operations
- LLM provider switching
- Vector store operations

### Performance Tests
- API response time benchmarks
- Concurrent user load testing
- Memory usage profiling
- Database query optimization

### AI/ML Tests
- RAG retrieval quality (Recall@k)
- Response accuracy on test dataset
- Prompt injection resistance
- Multi-provider consistency

## Future Architecture Considerations

### Microservices Evolution
- Separate services for ingestion, analytics, and Q&A
- Event-driven architecture with message queues
- Independent scaling of components

### Multi-tenancy Support
- Tenant isolation in database
- Per-tenant vector stores
- Resource-based access control

### Advanced Analytics
- Real-time streaming analytics
- Custom ML model training
- Advanced forecasting algorithms

---

**Document Version**: 1.0  
**Author**: AI Engineering Team  
**Last Updated**: September 24, 2025  
**Review Date**: October 24, 2025