"""
AI-Native Cloud Spend Analytics - Core RAG System
Implements LangChain agent with Chroma vector store and multi-provider LLM support
"""

import os
import asyncio
import json
import hashlib
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass
import sqlite3
import pandas as pd
import numpy as np
from pathlib import Path

# LangChain imports
from langchain.agents import create_openai_functions_agent, AgentExecutor
from langchain.tools import Tool
from langchain.schema import Document
from langchain.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain.memory import ConversationBufferWindowMemory
from langchain.callbacks import StdOutCallbackHandler

# Vector store
import chromadb
from chromadb.config import Settings

# Embeddings and LLMs
from langchain.embeddings.openai import OpenAIEmbeddings
from langchain.llms.openai import OpenAI
from langchain.chat_models import ChatOpenAI
from langchain.vectorstores import Chroma

# Environment and configuration
from dotenv import load_dotenv
import logging

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class RAGResponse:
    """Structured response from RAG system"""
    answer: str
    sources: List[Dict[str, Any]]
    recommendations: List[str]
    charts: List[Dict[str, Any]]
    confidence: float
    query_id: str
    response_time_ms: int

class MultiProviderLLMClient:
    """Multi-provider LLM client with fallback support"""
    
    def __init__(self):
        self.providers = {}
        self.primary_provider = "samurai_openai"
        self.fallback_provider = "ollama"
        self.setup_providers()
    
    def setup_providers(self):
        """Initialize all available LLM providers"""
        
        # Samurai API (OpenAI-compatible)
        if os.getenv("OPENAI_API_KEY") and os.getenv("OPENAI_BASE_URL"):
            try:
                self.providers["samurai_openai"] = ChatOpenAI(
                    model=os.getenv("OPENAI_MODEL", "xai/grok-4"),
                    openai_api_key=os.getenv("OPENAI_API_KEY"),
                    openai_api_base=os.getenv("OPENAI_BASE_URL"),
                    temperature=0.1,
                    max_tokens=2000
                )
                logger.info("Samurai OpenAI provider initialized")
            except Exception as e:
                logger.error(f"Failed to initialize Samurai OpenAI: {e}")
        
        # Standard OpenAI (fallback)
        if os.getenv("OPENAI_API_KEY") and not os.getenv("OPENAI_BASE_URL"):
            try:
                self.providers["openai"] = ChatOpenAI(
                    model="gpt-4o-mini",
                    temperature=0.1,
                    max_tokens=2000
                )
                logger.info("OpenAI provider initialized")
            except Exception as e:
                logger.error(f"Failed to initialize OpenAI: {e}")
        
        # Ollama (local fallback)
        try:
            from langchain.llms import Ollama
            self.providers["ollama"] = Ollama(
                model="llama3.1",
                temperature=0.1
            )
            logger.info("Ollama provider initialized")
        except Exception as e:
            logger.warning(f"Ollama not available: {e}")
    
    def get_llm(self, provider: str = None) -> Any:
        """Get LLM instance with fallback"""
        provider = provider or self.primary_provider
        
        if provider in self.providers:
            return self.providers[provider]
        
        # Try fallback
        if self.fallback_provider in self.providers:
            logger.warning(f"Provider {provider} not available, using {self.fallback_provider}")
            return self.providers[self.fallback_provider]
        
        # Use any available provider
        if self.providers:
            available = next(iter(self.providers.keys()))
            logger.warning(f"Using available provider: {available}")
            return self.providers[available]
        
        raise Exception("No LLM providers available")

class FinOpsKnowledgeBase:
    """FinOps knowledge base for RAG context"""
    
    def __init__(self):
        self.knowledge_docs = []
        self.load_finops_knowledge()
    
    def load_finops_knowledge(self):
        """Load FinOps best practices and knowledge"""
        
        finops_knowledge = [
            {
                "content": "Cost optimization through rightsizing involves analyzing CPU and memory utilization metrics over 2-4 weeks to identify oversized instances. Typical savings range from 10-30% of compute costs.",
                "category": "optimization",
                "type": "best_practice"
            },
            {
                "content": "Idle resources are those with <5% CPU utilization and <10% memory utilization over 7+ days. Common idle resources include stopped but still-charged instances, unused load balancers, and orphaned storage volumes.",
                "category": "waste_identification",
                "type": "detection_rule"
            },
            {
                "content": "Reserved instances provide 30-70% savings for predictable workloads running >75% of the time. Analyze 3-6 months of usage patterns before purchasing. Start with 1-year terms for flexibility.",
                "category": "cost_optimization",
                "type": "pricing_strategy"
            },
            {
                "content": "Cost anomalies are defined as >20% increase or decrease from baseline. Weekly seasonal patterns should be considered. Alert thresholds: 25% increase (warning), 50% increase (critical).",
                "category": "anomaly_detection",
                "type": "threshold_rule"
            },
            {
                "content": "Effective tagging strategy includes: Environment (prod/dev/test), Owner (team/email), Project (project-code), CostCenter (department), and CreatedBy (automation/manual). Enforce via policies.",
                "category": "governance",
                "type": "tagging_strategy"
            },
            {
                "content": "Unit cost analysis helps identify pricing changes and inefficient resource usage. Monitor cost per transaction, per user, or per GB transferred. Set up alerts for >15% unit cost increases.",
                "category": "analysis",
                "type": "monitoring_practice"
            },
            {
                "content": "Multi-cloud cost management requires normalized cost metrics across providers. Use commitment discounts (AWS Reserved, Azure Reserved, GCP Committed Use) for 20-50% savings on predictable workloads.",
                "category": "multi_cloud",
                "type": "strategy"
            }
        ]
        
        for i, doc in enumerate(finops_knowledge):
            self.knowledge_docs.append(Document(
                page_content=doc["content"],
                metadata={
                    "doc_id": f"finops_{i}",
                    "category": doc["category"],
                    "type": doc["type"],
                    "source": "finops_knowledge_base"
                }
            ))

class CloudSpendVectorStore:
    """Chroma vector store for cloud spend data and knowledge"""
    
    def __init__(self, persist_directory: str = "./chroma_db"):
        self.persist_directory = persist_directory
        self.embeddings = OpenAIEmbeddings() if os.getenv("OPENAI_API_KEY") else None
        self.collection_name = "cloud_spend_knowledge"
        
        # Initialize Chroma client
        self.client = chromadb.PersistentClient(
            path=persist_directory,
            settings=Settings(anonymized_telemetry=False)
        )
        
        # Initialize vector store
        self.vector_store = None
        self.initialize_vector_store()
    
    def initialize_vector_store(self):
        """Initialize Chroma vector store"""
        try:
            if self.embeddings:
                self.vector_store = Chroma(
                    client=self.client,
                    collection_name=self.collection_name,
                    embedding_function=self.embeddings
                )
                logger.info("Chroma vector store initialized")
            else:
                logger.warning("No embeddings provider available")
        except Exception as e:
            logger.error(f"Failed to initialize vector store: {e}")
    
    def add_documents(self, documents: List[Document]):
        """Add documents to vector store"""
        if not self.vector_store:
            return
        
        try:
            self.vector_store.add_documents(documents)
            logger.info(f"Added {len(documents)} documents to vector store")
        except Exception as e:
            logger.error(f"Failed to add documents: {e}")
    
    def similarity_search(self, query: str, k: int = 5) -> List[Document]:
        """Search for similar documents"""
        if not self.vector_store:
            return []
        
        try:
            results = self.vector_store.similarity_search(query, k=k)
            return results
        except Exception as e:
            logger.error(f"Vector search failed: {e}")
            return []

class CostAnalysisTools:
    """Tools for cost analysis and KPI computation"""
    
    def __init__(self, db_path: str = "data/cloud_spend.db"):
        self.db_path = db_path
        self.tools = self._create_tools()
    
    def _create_tools(self) -> List[Tool]:
        """Create LangChain tools for cost analysis"""
        
        tools = [
            Tool(
                name="get_monthly_costs",
                description="Get monthly cost breakdown by service or resource group. Input: month (YYYY-MM), dimension (service/resource_group)",
                func=self.get_monthly_costs
            ),
            Tool(
                name="get_cost_trends",
                description="Get cost trends over time for specific services or resources. Input: months_back (integer), service (optional)",
                func=self.get_cost_trends
            ),
            Tool(
                name="get_top_cost_drivers",
                description="Get top N resources or services by cost. Input: month (YYYY-MM), limit (integer), dimension (service/resource)",
                func=self.get_top_cost_drivers
            ),
            Tool(
                name="detect_cost_anomalies",
                description="Detect cost anomalies and unusual spending patterns. Input: month (YYYY-MM), threshold (percentage)",
                func=self.detect_cost_anomalies
            ),
            Tool(
                name="get_optimization_recommendations",
                description="Get cost optimization recommendations. Input: category (idle/underutilized/all)",
                func=self.get_optimization_recommendations
            )
        ]
        
        return tools
    
    def get_monthly_costs(self, query: str) -> str:
        """Get monthly cost breakdown"""
        try:
            # Parse query parameters
            parts = query.split(",")
            month = parts[0].strip() if parts else datetime.now().strftime("%Y-%m")
            dimension = parts[1].strip() if len(parts) > 1 else "service"
            
            conn = sqlite3.connect(self.db_path)
            
            if dimension == "service":
                df = pd.read_sql_query("""
                    SELECT service, SUM(cost) as total_cost, COUNT(*) as resource_count
                    FROM billing 
                    WHERE invoice_month = ?
                    GROUP BY service
                    ORDER BY total_cost DESC
                    LIMIT 10
                """, conn, params=[month])
            else:
                df = pd.read_sql_query("""
                    SELECT resource_group, SUM(cost) as total_cost, COUNT(*) as resource_count
                    FROM billing 
                    WHERE invoice_month = ?
                    GROUP BY resource_group
                    ORDER BY total_cost DESC
                    LIMIT 10
                """, conn, params=[month])
            
            conn.close()
            
            if df.empty:
                return f"No cost data found for {month}"
            
            total_cost = df['total_cost'].sum()
            result = f"Monthly costs for {month} (Total: ${total_cost:,.2f}):\n"
            
            for _, row in df.iterrows():
                pct = (row['total_cost'] / total_cost) * 100
                result += f"- {row.iloc[0]}: ${row['total_cost']:,.2f} ({pct:.1f}%) - {row['resource_count']} resources\n"
            
            return result
            
        except Exception as e:
            return f"Error retrieving monthly costs: {e}"
    
    def get_cost_trends(self, query: str) -> str:
        """Get cost trends over time"""
        try:
            parts = query.split(",")
            months_back = int(parts[0].strip()) if parts else 6
            service = parts[1].strip() if len(parts) > 1 else None
            
            conn = sqlite3.connect(self.db_path)
            
            if service:
                df = pd.read_sql_query("""
                    SELECT invoice_month, SUM(cost) as total_cost
                    FROM billing 
                    WHERE service = ?
                    GROUP BY invoice_month
                    ORDER BY invoice_month DESC
                    LIMIT ?
                """, conn, params=[service, months_back])
            else:
                df = pd.read_sql_query("""
                    SELECT invoice_month, SUM(cost) as total_cost
                    FROM billing 
                    GROUP BY invoice_month
                    ORDER BY invoice_month DESC
                    LIMIT ?
                """, conn, params=[months_back])
            
            conn.close()
            
            if df.empty:
                return "No trend data available"
            
            # Calculate month-over-month changes
            df = df.sort_values('invoice_month')
            df['cost_change'] = df['total_cost'].pct_change() * 100
            
            result = f"Cost trends over last {months_back} months:\n"
            
            for _, row in df.iterrows():
                change_text = ""
                if not pd.isna(row['cost_change']):
                    change_text = f" ({row['cost_change']:+.1f}%)"
                
                result += f"- {row['invoice_month']}: ${row['total_cost']:,.2f}{change_text}\n"
            
            # Add trend analysis
            if len(df) >= 2:
                recent_change = df.iloc[-1]['cost_change']
                avg_cost = df['total_cost'].mean()
                
                if not pd.isna(recent_change):
                    if recent_change > 20:
                        result += f"\n⚠️ Alert: Recent month shows significant increase ({recent_change:.1f}%)\n"
                    elif recent_change < -20:
                        result += f"\n✅ Recent month shows significant decrease ({recent_change:.1f}%)\n"
                
                result += f"Average monthly cost: ${avg_cost:,.2f}\n"
            
            return result
            
        except Exception as e:
            return f"Error retrieving cost trends: {e}"
    
    def get_top_cost_drivers(self, query: str) -> str:
        """Get top cost drivers"""
        try:
            parts = query.split(",")
            month = parts[0].strip() if parts else datetime.now().strftime("%Y-%m")
            limit = int(parts[1].strip()) if len(parts) > 1 else 10
            dimension = parts[2].strip() if len(parts) > 2 else "resource"
            
            conn = sqlite3.connect(self.db_path)
            
            if dimension == "service":
                df = pd.read_sql_query("""
                    SELECT service as item, SUM(cost) as total_cost, 
                           COUNT(DISTINCT resource_id) as resource_count
                    FROM billing 
                    WHERE invoice_month = ?
                    GROUP BY service
                    ORDER BY total_cost DESC
                    LIMIT ?
                """, conn, params=[month, limit])
            else:
                df = pd.read_sql_query("""
                    SELECT resource_id as item, SUM(cost) as total_cost,
                           service, resource_group
                    FROM billing 
                    WHERE invoice_month = ?
                    GROUP BY resource_id
                    ORDER BY total_cost DESC
                    LIMIT ?
                """, conn, params=[month, limit])
            
            conn.close()
            
            if df.empty:
                return f"No cost drivers found for {month}"
            
            total_cost = df['total_cost'].sum()
            result = f"Top {limit} cost drivers for {month}:\n"
            
            for i, row in df.iterrows():
                pct = (row['total_cost'] / total_cost) * 100
                if dimension == "service":
                    result += f"{i+1}. {row['item']}: ${row['total_cost']:,.2f} ({pct:.1f}%) - {row['resource_count']} resources\n"
                else:
                    result += f"{i+1}. {row['item']}: ${row['total_cost']:,.2f} ({pct:.1f}%) - {row['service']}\n"
            
            return result
            
        except Exception as e:
            return f"Error retrieving top cost drivers: {e}"
    
    def detect_cost_anomalies(self, query: str) -> str:
        """Detect cost anomalies"""
        try:
            parts = query.split(",")
            month = parts[0].strip() if parts else datetime.now().strftime("%Y-%m")
            threshold = float(parts[1].strip()) if len(parts) > 1 else 25.0
            
            conn = sqlite3.connect(self.db_path)
            
            # Get current and previous month costs by service
            df = pd.read_sql_query("""
                SELECT service, invoice_month, SUM(cost) as total_cost
                FROM billing 
                WHERE invoice_month IN (?, 
                    date(? || '-01', '-1 month', 'start of month', '+0 month'))
                GROUP BY service, invoice_month
                ORDER BY service, invoice_month
            """, conn, params=[month, month])
            
            conn.close()
            
            if df.empty:
                return f"Insufficient data for anomaly detection in {month}"
            
            # Calculate month-over-month changes
            anomalies = []
            services = df['service'].unique()
            
            for service in services:
                service_data = df[df['service'] == service].sort_values('invoice_month')
                
                if len(service_data) >= 2:
                    current_cost = service_data.iloc[-1]['total_cost']
                    previous_cost = service_data.iloc[-2]['total_cost']
                    
                    if previous_cost > 0:
                        change_pct = ((current_cost - previous_cost) / previous_cost) * 100
                        
                        if abs(change_pct) >= threshold:
                            anomalies.append({
                                'service': service,
                                'current_cost': current_cost,
                                'previous_cost': previous_cost,
                                'change_pct': change_pct
                            })
            
            if not anomalies:
                return f"No cost anomalies detected above {threshold}% threshold for {month}"
            
            result = f"Cost anomalies detected for {month} (threshold: {threshold}%):\n"
            
            for anomaly in sorted(anomalies, key=lambda x: abs(x['change_pct']), reverse=True):
                direction = "increase" if anomaly['change_pct'] > 0 else "decrease"
                severity = "🔴 CRITICAL" if abs(anomaly['change_pct']) > 50 else "⚠️ WARNING"
                
                result += f"{severity} {anomaly['service']}: {direction} of {anomaly['change_pct']:+.1f}% "
                result += f"(${anomaly['previous_cost']:,.0f} → ${anomaly['current_cost']:,.0f})\n"
            
            return result
            
        except Exception as e:
            return f"Error detecting anomalies: {e}"
    
    def get_optimization_recommendations(self, query: str) -> str:
        """Get optimization recommendations"""
        try:
            category = query.strip().lower() if query else "all"
            
            conn = sqlite3.connect(self.db_path)
            
            recommendations = []
            
            # Idle resources (low cost but still running)
            if category in ["idle", "all"]:
                idle_df = pd.read_sql_query("""
                    SELECT resource_id, service, SUM(cost) as total_cost, 
                           AVG(cost) as avg_daily_cost
                    FROM billing 
                    WHERE invoice_month >= date('now', '-2 months')
                    GROUP BY resource_id, service
                    HAVING AVG(cost) < 5 AND SUM(cost) > 0
                    ORDER BY total_cost DESC
                    LIMIT 10
                """, conn)
                
                for _, row in idle_df.iterrows():
                    recommendations.append({
                        'type': 'idle_resource',
                        'resource': row['resource_id'],
                        'service': row['service'],
                        'monthly_savings': row['total_cost'] * 2,  # Assume 2-month data
                        'description': f"Low utilization resource with avg daily cost ${row['avg_daily_cost']:.2f}"
                    })
            
            # High-cost resources (potential rightsizing)
            if category in ["underutilized", "all"]:
                high_cost_df = pd.read_sql_query("""
                    SELECT resource_id, service, SUM(cost) as total_cost
                    FROM billing 
                    WHERE invoice_month >= date('now', '-1 months')
                    GROUP BY resource_id, service
                    ORDER BY total_cost DESC
                    LIMIT 5
                """, conn)
                
                for _, row in high_cost_df.iterrows():
                    if row['total_cost'] > 100:  # High-cost threshold
                        recommendations.append({
                            'type': 'rightsizing_opportunity',
                            'resource': row['resource_id'],
                            'service': row['service'],
                            'monthly_savings': row['total_cost'] * 0.20,  # Assume 20% savings
                            'description': f"High-cost resource ({row['service']}) - potential rightsizing opportunity"
                        })
            
            # Missing tags (governance)
            missing_tags_df = pd.read_sql_query("""
                SELECT COUNT(*) as untagged_resources,
                       SUM(cost) as untagged_cost
                FROM billing b
                LEFT JOIN resources r ON b.resource_id = r.resource_id
                WHERE r.resource_id IS NULL OR r.tags_json IS NULL
                  AND b.invoice_month >= date('now', '-1 months')
            """, conn)
            
            if not missing_tags_df.empty and missing_tags_df.iloc[0]['untagged_resources'] > 0:
                row = missing_tags_df.iloc[0]
                recommendations.append({
                    'type': 'governance',
                    'resource': f"{row['untagged_resources']} resources",
                    'service': 'Multiple',
                    'monthly_savings': 0,  # Governance improvement
                    'description': f"Missing tags on {row['untagged_resources']} resources (${row['untagged_cost']:,.0f} monthly cost)"
                })
            
            conn.close()
            
            if not recommendations:
                return "No optimization recommendations found"
            
            result = f"Cost optimization recommendations ({category}):\n"
            total_savings = 0
            
            for i, rec in enumerate(recommendations, 1):
                result += f"{i}. {rec['type'].replace('_', ' ').title()}\n"
                result += f"   Resource: {rec['resource']} ({rec['service']})\n"
                result += f"   Description: {rec['description']}\n"
                
                if rec['monthly_savings'] > 0:
                    result += f"   Potential monthly savings: ${rec['monthly_savings']:,.2f}\n"
                    total_savings += rec['monthly_savings']
                
                result += "\n"
            
            if total_savings > 0:
                result += f"💰 Total potential monthly savings: ${total_savings:,.2f}\n"
            
            return result
            
        except Exception as e:
            return f"Error retrieving recommendations: {e}"

class CloudSpendRAGAgent:
    """Main RAG agent for cloud spend analytics"""
    
    def __init__(self, db_path: str = "data/cloud_spend.db", vector_store_path: str = "./chroma_db"):
        self.db_path = db_path
        self.llm_client = MultiProviderLLMClient()
        self.vector_store = CloudSpendVectorStore(vector_store_path)
        self.cost_tools = CostAnalysisTools(db_path)
        self.knowledge_base = FinOpsKnowledgeBase()
        
        # Initialize agent
        self.agent = None
        self.memory = ConversationBufferWindowMemory(
            memory_key="chat_history",
            k=5,
            return_messages=True
        )
        
        self.initialize_agent()
        self.populate_vector_store()
    
    def initialize_agent(self):
        """Initialize LangChain agent"""
        try:
            llm = self.llm_client.get_llm()
            
            # Create prompt template
            prompt = ChatPromptTemplate.from_messages([
                ("system", self.get_system_prompt()),
                MessagesPlaceholder(variable_name="chat_history"),
                ("user", "{input}"),
                MessagesPlaceholder(variable_name="agent_scratchpad"),
            ])
            
            # Create agent
            agent = create_openai_functions_agent(
                llm=llm,
                tools=self.cost_tools.tools,
                prompt=prompt
            )
            
            self.agent = AgentExecutor(
                agent=agent,
                tools=self.cost_tools.tools,
                memory=self.memory,
                verbose=True,
                handle_parsing_errors=True,
                max_iterations=3
            )
            
            logger.info("RAG agent initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize agent: {e}")
    
    def get_system_prompt(self) -> str:
        """Get system prompt for the agent"""
        return """You are a FinOps AI assistant specializing in cloud cost analysis and optimization.

Your role is to help users understand their cloud spending through data-driven insights and actionable recommendations.

Guidelines:
- Use the provided tools to retrieve accurate cost data from the database
- Provide specific, actionable recommendations with cost figures when possible
- Include potential savings estimates for optimization opportunities
- Reference data sources and explain your reasoning
- Suggest follow-up analyses when appropriate
- Always prioritize accuracy over speed
- Format responses clearly with bullet points and sections

Available tools:
- get_monthly_costs: Monthly cost breakdown by service or resource group
- get_cost_trends: Cost trends over time for analysis
- get_top_cost_drivers: Identify highest cost resources or services
- detect_cost_anomalies: Find unusual spending patterns
- get_optimization_recommendations: Get cost optimization suggestions

When providing recommendations:
1. Quantify potential savings when possible
2. Include implementation difficulty (Easy/Medium/Hard)
3. Suggest monitoring metrics to track improvement
4. Provide next steps for implementation

Always end responses with 2-3 relevant follow-up questions the user might want to explore."""
    
    def populate_vector_store(self):
        """Populate vector store with knowledge base"""
        try:
            # Add FinOps knowledge documents
            self.vector_store.add_documents(self.knowledge_base.knowledge_docs)
            
            # Add cost summary documents (simplified for demo)
            self.add_cost_summaries_to_vector_store()
            
            logger.info("Vector store populated with knowledge documents")
            
        except Exception as e:
            logger.error(f"Failed to populate vector store: {e}")
    
    def add_cost_summaries_to_vector_store(self):
        """Add cost summaries to vector store for better context"""
        try:
            conn = sqlite3.connect(self.db_path)
            
            # Monthly summaries by service
            monthly_summaries = pd.read_sql_query("""
                SELECT invoice_month, service, 
                       SUM(cost) as total_cost,
                       COUNT(DISTINCT resource_id) as resource_count
                FROM billing 
                GROUP BY invoice_month, service
                HAVING SUM(cost) > 50
                ORDER BY invoice_month DESC, total_cost DESC
            """, conn)
            
            conn.close()
            
            summary_docs = []
            
            for _, row in monthly_summaries.iterrows():
                content = f"In {row['invoice_month']}, {row['service']} service incurred ${row['total_cost']:,.2f} in costs across {row['resource_count']} resources."
                
                doc = Document(
                    page_content=content,
                    metadata={
                        "doc_id": f"cost_summary_{row['invoice_month']}_{row['service']}",
                        "month": row['invoice_month'],
                        "service": row['service'],
                        "cost": row['total_cost'],
                        "type": "cost_summary",
                        "source": "billing_data"
                    }
                )
                summary_docs.append(doc)
            
            if summary_docs:
                self.vector_store.add_documents(summary_docs[:50])  # Limit for demo
                logger.info(f"Added {len(summary_docs[:50])} cost summaries to vector store")
        
        except Exception as e:
            logger.error(f"Failed to add cost summaries: {e}")
    
    def process_query(self, question: str) -> RAGResponse:
        """Process user query and return structured response"""
        start_time = datetime.now()
        query_id = hashlib.md5(f"{question}{start_time}".encode()).hexdigest()[:8]
        
        try:
            # Get relevant context from vector store
            relevant_docs = self.vector_store.similarity_search(question, k=5)
            
            # Add context to the query
            context_info = "\n".join([doc.page_content for doc in relevant_docs])
            enhanced_query = f"{question}\n\nRelevant context:\n{context_info}"
            
            # Process with agent
            if self.agent:
                response = self.agent.invoke({"input": enhanced_query})
                answer = response["output"]
            else:
                answer = "Agent not available. Please check configuration."
            
            # Extract sources
            sources = [
                {
                    "content": doc.page_content,
                    "type": doc.metadata.get("type", "unknown"),
                    "source": doc.metadata.get("source", "unknown"),
                    "relevance_score": 0.8  # Simplified for demo
                }
                for doc in relevant_docs
            ]
            
            # Generate recommendations
            recommendations = self.extract_recommendations(answer)
            
            # Generate charts (placeholder)
            charts = self.suggest_charts(question, answer)
            
            response_time = (datetime.now() - start_time).total_seconds() * 1000
            
            return RAGResponse(
                answer=answer,
                sources=sources,
                recommendations=recommendations,
                charts=charts,
                confidence=0.85,  # Simplified confidence score
                query_id=query_id,
                response_time_ms=int(response_time)
            )
            
        except Exception as e:
            logger.error(f"Error processing query: {e}")
            
            return RAGResponse(
                answer=f"I encountered an error processing your question: {str(e)}. Please try rephrasing your question or contact support.",
                sources=[],
                recommendations=["Check system logs for more details", "Try a simpler question"],
                charts=[],
                confidence=0.0,
                query_id=query_id,
                response_time_ms=int((datetime.now() - start_time).total_seconds() * 1000)
            )
    
    def extract_recommendations(self, answer: str) -> List[str]:
        """Extract action recommendations from answer"""
        recommendations = []
        
        # Simple keyword-based recommendation extraction
        if "optimization" in answer.lower() or "saving" in answer.lower():
            recommendations.append("Review identified optimization opportunities")
        
        if "anomaly" in answer.lower() or "spike" in answer.lower():
            recommendations.append("Investigate cost anomalies immediately")
        
        if "tag" in answer.lower():
            recommendations.append("Improve resource tagging for better governance")
        
        if "trend" in answer.lower():
            recommendations.append("Set up monitoring for cost trends")
        
        # Default recommendations
        if not recommendations:
            recommendations = [
                "Set up cost alerts for budget monitoring",
                "Review monthly cost reports regularly",
                "Consider implementing cost optimization recommendations"
            ]
        
        return recommendations[:3]  # Limit to top 3
    
    def suggest_charts(self, question: str, answer: str) -> List[Dict[str, Any]]:
        """Suggest relevant charts based on question and answer"""
        charts = []
        
        if "trend" in question.lower() or "over time" in question.lower():
            charts.append({
                "type": "line_chart",
                "title": "Cost Trend Analysis",
                "description": "Monthly cost trends showing patterns over time"
            })
        
        if "breakdown" in question.lower() or "by service" in question.lower():
            charts.append({
                "type": "pie_chart", 
                "title": "Cost Breakdown by Service",
                "description": "Distribution of costs across different services"
            })
        
        if "top" in question.lower() or "highest" in question.lower():
            charts.append({
                "type": "bar_chart",
                "title": "Top Cost Drivers",
                "description": "Highest cost resources or services"
            })
        
        return charts

# Test Q&A dataset for evaluation
QA_TEST_SET = [
    {
        "question": "What are my total costs for August 2025?",
        "expected_topics": ["total_cost", "august_2025"],
        "category": "basic_query"
    },
    {
        "question": "Which service is driving the highest costs this month?",
        "expected_topics": ["service_breakdown", "cost_drivers"],
        "category": "analysis"
    },
    {
        "question": "Show me cost trends for compute services over the last 6 months",
        "expected_topics": ["compute", "trends", "6_months"],
        "category": "trends"
    },
    {
        "question": "Are there any cost anomalies I should be concerned about?",
        "expected_topics": ["anomalies", "alerts"],
        "category": "anomaly_detection"
    },
    {
        "question": "What optimization opportunities do you recommend?",
        "expected_topics": ["optimization", "recommendations", "savings"],
        "category": "recommendations"
    },
    {
        "question": "How much am I spending on idle resources?",
        "expected_topics": ["idle_resources", "waste"],
        "category": "optimization"
    },
    {
        "question": "Compare my costs between production and development environments",
        "expected_topics": ["environment_comparison", "prod_vs_dev"],
        "category": "comparison"
    },
    {
        "question": "What's causing the 30% increase in my storage costs?",
        "expected_topics": ["storage", "cost_increase", "root_cause"],
        "category": "investigation"
    },
    {
        "question": "Which resources are missing proper tags?",
        "expected_topics": ["tagging", "governance"],
        "category": "governance"
    },
    {
        "question": "Forecast my costs for the next quarter based on current trends",
        "expected_topics": ["forecasting", "predictions"],
        "category": "forecasting"
    }
]

# Initialize global RAG system
rag_system = None

def initialize_rag_system(db_path: str = "data/cloud_spend.db") -> CloudSpendRAGAgent:
    """Initialize and return RAG system"""
    global rag_system
    
    if rag_system is None:
        rag_system = CloudSpendRAGAgent(db_path)
    
    return rag_system

def ask_question(question: str) -> RAGResponse:
    """Ask a question to the RAG system"""
    if rag_system is None:
        initialize_rag_system()
    
    return rag_system.process_query(question)

# Example usage
if __name__ == "__main__":
    # Initialize system
    print("🚀 Initializing Cloud Spend RAG System...")
    rag = initialize_rag_system()
    
    # Test query
    test_question = "What are my total costs for August 2025 and what's driving them?"
    print(f"\n❓ Question: {test_question}")
    
    response = rag.process_query(test_question)
    
    print(f"\n💬 Answer: {response.answer}")
    print(f"\n📊 Sources: {len(response.sources)} documents")
    print(f"\n💡 Recommendations: {response.recommendations}")
    print(f"\n📈 Suggested Charts: {[c['type'] for c in response.charts]}")
    print(f"\n⏱️ Response Time: {response.response_time_ms}ms")
    print(f"\n🎯 Confidence: {response.confidence:.2f}")