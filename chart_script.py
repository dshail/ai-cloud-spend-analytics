# Create a comprehensive system component and data flow diagram
diagram_code = """
flowchart TD
    %% Data Sources
    A[Data Sources<br/>CSV Files, JSON APIs,<br/>Cloud Provider APIs] 
    
    %% Ingestion Layer
    B[Ingestion Layer<br/>ETL Pipeline,<br/>Data Quality Checks,<br/>Validation]
    
    %% Storage Layer
    C[SQLite Database<br/>Tables: billing,<br/>resources, kpis,<br/>recommendations]
    D[Chroma Vector Store<br/>Embeddings]
    
    %% Processing Layer
    E[Processing Layer<br/>KPI Engine,<br/>Anomaly Detection,<br/>Recommendation Engine]
    
    %% AI/ML Layer
    F[AI/ML Layer<br/>LangChain Agent,<br/>RAG Pipeline,<br/>Multi-LLM Client]
    G[LLM APIs<br/>OpenAI/Samurai API<br/>Ollama fallback]
    
    %% API Layer
    H[FastAPI<br/>Endpoints: /kpi,<br/>/ask, /recommend]
    
    %% Frontend Layer
    I[Streamlit Dashboard<br/>Chat Interface,<br/>Visualization Charts]
    
    %% Background Services
    J[Background Services<br/>Data Ingestion Scheduler,<br/>Alert Engine]
    
    %% Data flow connections with colors
    A -->|Raw Data| B
    B -->|Processed Data| C
    B -->|Embeddings| D
    C -->|Data| E
    E -->|KPIs| H
    E -->|Recommendations| H
    D -->|Embeddings| F
    F -->|Queries| G
    G -->|Responses| F
    F -->|AI Results| H
    H -->|API Responses| I
    I -->|User Queries| H
    J -->|Scheduled Tasks| B
    J -->|Alerts| I
    E -->|Anomalies| J
    
    %% Styling for different data flow types
    linkStyle 0 stroke:#4285f4,stroke-width:3px
    linkStyle 1 stroke:#4285f4,stroke-width:3px
    linkStyle 2 stroke:#4285f4,stroke-width:3px
    linkStyle 3 stroke:#4285f4,stroke-width:3px
    linkStyle 4 stroke:#34a853,stroke-width:3px
    linkStyle 5 stroke:#34a853,stroke-width:3px
    linkStyle 6 stroke:#34a853,stroke-width:3px
    linkStyle 7 stroke:#34a853,stroke-width:3px
    linkStyle 8 stroke:#34a853,stroke-width:3px
    linkStyle 9 stroke:#34a853,stroke-width:3px
    linkStyle 10 stroke:#ff9800,stroke-width:3px
    linkStyle 11 stroke:#ff9800,stroke-width:3px
    linkStyle 12 stroke:#9c27b0,stroke-width:3px
    linkStyle 13 stroke:#9c27b0,stroke-width:3px
    linkStyle 14 stroke:#9c27b0,stroke-width:3px
"""

# Create the diagram and save as both PNG and SVG
png_path, svg_path = create_mermaid_diagram(diagram_code, 'system_architecture.png', 'system_architecture.svg', width=1400, height=1000)

print(f"System architecture diagram saved as:")
print(f"PNG: {png_path}")
print(f"SVG: {svg_path}")