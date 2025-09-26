"""
AI-Native Cloud Spend Analytics - Streamlit Dashboard
Interactive frontend with Plotly visualizations and chat interface
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import sqlite3
import requests
import json
from datetime import datetime, timedelta
import time
import os
from typing import Dict, List, Any

# Page configuration
st.set_page_config(
    page_title="AI-Native Cloud Spend Analytics",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Configuration
API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")
DB_PATH = "data/cloud_spend.db"

# Custom CSS
st.markdown("""
<style>
.main {
    padding-top: 1rem;
}
.stAlert {
    padding: 0.5rem;
    margin: 0.5rem 0;
}
.metric-card {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    padding: 1rem;
    border-radius: 0.5rem;
    color: white;
    margin: 0.5rem 0;
}
.chat-message {
    padding: 1rem;
    margin: 0.5rem 0;
    border-radius: 0.5rem;
    border-left: 4px solid #667eea;
    background-color: #f8f9fa;
}
.recommendation-card {
    background: #e8f5e8;
    padding: 1rem;
    border-radius: 0.5rem;
    border-left: 4px solid #28a745;
    margin: 0.5rem 0;
}
</style>
""", unsafe_allow_html=True)

# Helper functions
@st.cache_data(ttl=300)  # Cache for 5 minutes
def get_kpi_data(month: str) -> Dict:
    """Get KPI data from API"""
    try:
        response = requests.get(f"{API_BASE_URL}/api/v1/kpi?month={month}", timeout=10)
        if response.status_code == 200:
            return response.json()
        else:
            st.error(f"API Error: {response.status_code}")
            return {}
    except Exception as e:
        st.error(f"Failed to fetch KPI data: {e}")
        return {}

@st.cache_data(ttl=600)  # Cache for 10 minutes
def get_cost_trend_data(start_month: str, end_month: str, groupby: str = "service") -> Dict:
    """Get cost trend data from API"""
    try:
        response = requests.get(
            f"{API_BASE_URL}/api/v1/costs/trend?start_month={start_month}&end_month={end_month}&groupby={groupby}",
            timeout=10
        )
        if response.status_code == 200:
            return response.json()
        else:
            return {"data": [], "summary": {"total": 0, "change_pct": 0}}
    except Exception as e:
        st.error(f"Failed to fetch trend data: {e}")
        return {"data": [], "summary": {"total": 0, "change_pct": 0}}

@st.cache_data(ttl=600)  # Cache for 10 minutes
def get_cost_breakdown_data(month: str, dimension: str = "service") -> Dict:
    """Get cost breakdown data from API"""
    try:
        response = requests.get(
            f"{API_BASE_URL}/api/v1/costs/breakdown?month={month}&dimension={dimension}",
            timeout=10
        )
        if response.status_code == 200:
            return response.json()
        else:
            return {"breakdown": []}
    except Exception as e:
        st.error(f"Failed to fetch breakdown data: {e}")
        return {"breakdown": []}

@st.cache_data(ttl=600)  # Cache for 10 minutes  
def get_recommendations_data(category: str = None) -> Dict:
    """Get recommendations data from API"""
    try:
        url = f"{API_BASE_URL}/api/v1/recommendations"
        if category:
            url += f"?category={category}"
        
        response = requests.get(url, timeout=10)
        if response.status_code == 200:
            return response.json()
        else:
            return {"recommendations": [], "total_potential_savings": 0}
    except Exception as e:
        st.error(f"Failed to fetch recommendations: {e}")
        return {"recommendations": [], "total_potential_savings": 0}

def ask_question_api(question: str, include_charts: bool = True) -> Dict:
    """Ask question to RAG system via API"""
    try:
        payload = {
            "question": question,
            "include_charts": include_charts
        }
        response = requests.post(
            f"{API_BASE_URL}/api/v1/ask", 
            json=payload, 
            timeout=30
        )
        
        if response.status_code == 200:
            return response.json()
        else:
            return {
                "answer": f"API Error: {response.status_code} - {response.text}",
                "sources": [],
                "recommendations": [],
                "charts": [],
                "confidence": 0.0
            }
    except Exception as e:
        return {
            "answer": f"Failed to get response: {str(e)}",
            "sources": [],
            "recommendations": [],
            "charts": [],
            "confidence": 0.0
        }

def check_api_health() -> bool:
    """Check if API is healthy"""
    try:
        response = requests.get(f"{API_BASE_URL}/health", timeout=5)
        return response.status_code == 200
    except:
        return False

def format_currency(amount: float) -> str:
    """Format amount as currency"""
    return f"${amount:,.2f}"

def format_percentage(pct: float) -> str:
    """Format percentage with color"""
    if pct > 0:
        return f"📈 +{pct:.1f}%"
    elif pct < 0:
        return f"📉 {pct:.1f}%"
    else:
        return f"➡️ {pct:.1f}%"

# Initialize session state
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

if "api_healthy" not in st.session_state:
    st.session_state.api_healthy = check_api_health()

# Sidebar
st.sidebar.title("🏗️ Navigation")

# API Health Check
if st.session_state.api_healthy:
    st.sidebar.success("✅ API Connected")
else:
    st.sidebar.error("❌ API Disconnected")
    if st.sidebar.button("🔄 Retry Connection"):
        st.session_state.api_healthy = check_api_health()
        st.rerun()

# Month selector
current_month = datetime.now().strftime("%Y-%m")
selected_month = st.sidebar.selectbox(
    "📅 Select Month",
    options=[
        "2025-08", "2025-07", "2025-06", 
        "2025-05", "2025-04", "2025-03"
    ],
    index=0
)

# Page selector
page = st.sidebar.radio(
    "📊 Select View",
    options=[
        "🏠 Dashboard Overview",
        "💬 AI Chat Assistant", 
        "📈 Cost Analysis",
        "💡 Recommendations",
        "⚙️ System Health"
    ]
)

# Refresh button
if st.sidebar.button("🔄 Refresh Data"):
    st.cache_data.clear()
    st.rerun()

# Main content
st.title("🏗️ AI-Native Cloud Spend Analytics")

if not st.session_state.api_healthy:
    st.error("⚠️ API is not available. Please ensure the backend service is running.")
    st.code("python main_api.py")
    st.stop()

# Dashboard Overview Page
if page == "🏠 Dashboard Overview":
    st.header(f"📊 Dashboard Overview - {selected_month}")
    
    # Get KPI data
    kpi_data = get_kpi_data(selected_month)
    
    if kpi_data:
        # Top metrics row
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            total_cost = kpi_data.get("total_cost", 0)
            st.metric(
                label="💰 Total Cost",
                value=format_currency(total_cost),
                delta=f"{kpi_data.get('cost_change_pct', 0):.1f}%"
            )
        
        with col2:
            resource_count = kpi_data.get("resource_count", 0)
            st.metric(
                label="🖥️ Resources",
                value=f"{resource_count:,}",
                delta=None
            )
        
        with col3:
            avg_cost = kpi_data.get("avg_cost_per_resource", 0)
            st.metric(
                label="📊 Avg Cost/Resource",
                value=format_currency(avg_cost),
                delta=None
            )
        
        with col4:
            anomalies = kpi_data.get("anomalies_count", 0)
            recommendations = kpi_data.get("recommendations_count", 0)
            st.metric(
                label="⚠️ Alerts",
                value=f"{anomalies} anomalies",
                delta=f"{recommendations} recommendations"
            )
        
        st.divider()
        
        # Charts row
        col1, col2 = st.columns(2)
        
        with col1:
            st.subheader("🏆 Top Services by Cost")
            
            top_services = kpi_data.get("top_services", [])
            if top_services:
                services_df = pd.DataFrame(top_services)
                
                fig = px.bar(
                    services_df,
                    x="cost",
                    y="service",
                    orientation="h",
                    title="Service Cost Distribution",
                    labels={"cost": "Cost ($)", "service": "Service"}
                )
                fig.update_layout(height=400, showlegend=False)
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info("No service data available")
        
        with col2:
            st.subheader("📈 6-Month Cost Trend")
            
            cost_trend = kpi_data.get("cost_trend", [])
            if cost_trend:
                trend_df = pd.DataFrame(cost_trend)
                
                fig = px.line(
                    trend_df,
                    x="month",
                    y="cost",
                    title="Monthly Cost Trend",
                    labels={"cost": "Cost ($)", "month": "Month"}
                )
                fig.update_traces(line_color="#667eea", line_width=3)
                fig.update_layout(height=400)
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info("No trend data available")
        
        # Cost breakdown section
        st.subheader("💸 Cost Breakdown Analysis")
        
        breakdown_type = st.selectbox(
            "Group by:",
            options=["service", "resource_group", "region"],
            index=0
        )
        
        breakdown_data = get_cost_breakdown_data(selected_month, breakdown_type)
        breakdown = breakdown_data.get("breakdown", [])
        
        if breakdown:
            breakdown_df = pd.DataFrame(breakdown)
            
            col1, col2 = st.columns(2)
            
            with col1:
                # Pie chart
                fig = px.pie(
                    breakdown_df,
                    values="cost",
                    names="dimension_value",
                    title=f"Cost Distribution by {breakdown_type.title()}"
                )
                fig.update_traces(textposition='inside', textinfo='percent+label')
                st.plotly_chart(fig, use_container_width=True)
            
            with col2:
                # Data table
                st.subheader("📋 Detailed Breakdown")
                
                for item in breakdown[:10]:
                    st.markdown(f"""
                    <div class="metric-card">
                        <strong>{item['dimension_value']}</strong><br>
                        💰 {format_currency(item['cost'])} ({item['percentage']:.1f}%)
                    </div>
                    """, unsafe_allow_html=True)
        
    else:
        st.warning("No KPI data available for the selected month")

# AI Chat Assistant Page
elif page == "💬 AI Chat Assistant":
    st.header("🤖 AI Chat Assistant")
    st.write("Ask natural language questions about your cloud costs and get AI-powered insights!")
    
    # Sample questions
    with st.expander("💡 Sample Questions"):
        sample_questions = [
            "What are my total costs for August 2025?",
            "Which service is driving the highest costs this month?",
            "Show me cost trends for compute services over the last 6 months",
            "Are there any cost anomalies I should be concerned about?",
            "What optimization opportunities do you recommend?",
            "How much am I spending on idle resources?"
        ]
        
        for i, question in enumerate(sample_questions):
            if st.button(f"💬 {question}", key=f"sample_{i}"):
                st.session_state.current_question = question
    
    # Chat interface
    question = st.text_input(
        "💭 Ask your question:",
        value=st.session_state.get("current_question", ""),
        placeholder="e.g., What drove the cost increase last month?",
        key="chat_input"
    )
    
    col1, col2 = st.columns([1, 4])
    with col1:
        ask_button = st.button("🚀 Ask", type="primary")
    with col2:
        include_charts = st.checkbox("📊 Include charts", value=True)
    
    if ask_button and question:
        with st.spinner("🤔 AI is thinking..."):
            start_time = time.time()
            response = ask_question_api(question, include_charts)
            response_time = time.time() - start_time
            
            # Add to chat history
            st.session_state.chat_history.append({
                "question": question,
                "response": response,
                "timestamp": datetime.now(),
                "response_time": response_time
            })
    
    # Display chat history (most recent first)
    if st.session_state.chat_history:
        st.subheader("💬 Chat History")
        
        for i, chat in enumerate(reversed(st.session_state.chat_history[-5:])):  # Show last 5
            with st.container():
                st.markdown(f"""
                <div class="chat-message">
                    <strong>❓ Question:</strong> {chat['question']}<br>
                    <small>🕒 {chat['timestamp'].strftime('%H:%M:%S')} | ⏱️ {chat['response_time']:.1f}s | 🎯 {chat['response'].get('confidence', 0):.2f}</small>
                </div>
                """, unsafe_allow_html=True)
                
                # Answer
                answer = chat['response'].get('answer', 'No answer available')
                st.markdown(f"**🤖 Answer:**")
                st.write(answer)
                
                # Sources
                sources = chat['response'].get('sources', [])
                if sources:
                    with st.expander(f"📚 Sources ({len(sources)})"):
                        for j, source in enumerate(sources[:3]):  # Show top 3 sources
                            st.markdown(f"""
                            **Source {j+1}** ({source.get('type', 'unknown')})  
                            {source.get('content', 'No content')[:200]}...
                            """)
                
                # Recommendations
                recommendations = chat['response'].get('recommendations', [])
                if recommendations:
                    st.markdown("**💡 Recommendations:**")
                    for rec in recommendations:
                        st.markdown(f"• {rec}")
                
                # Charts (placeholder)
                charts = chat['response'].get('charts', [])
                if charts:
                    st.markdown(f"**📊 Suggested visualizations:** {', '.join([c.get('type', '') for c in charts])}")
                
                st.divider()

# Cost Analysis Page
elif page == "📈 Cost Analysis":
    st.header("📈 Advanced Cost Analysis")
    
    # Time range selector
    col1, col2, col3 = st.columns(3)
    with col1:
        start_month = st.selectbox(
            "Start Month",
            options=["2025-03", "2025-04", "2025-05", "2025-06", "2025-07", "2025-08"],
            index=0
        )
    with col2:
        end_month = st.selectbox(
            "End Month", 
            options=["2025-04", "2025-05", "2025-06", "2025-07", "2025-08"],
            index=4
        )
    with col3:
        groupby = st.selectbox(
            "Group By",
            options=["service", "resource_group", "region"],
            index=0
        )
    
    # Get trend data
    trend_data = get_cost_trend_data(start_month, end_month, groupby)
    
    if trend_data.get("data"):
        df = pd.DataFrame(trend_data["data"])
        
        # Summary metrics
        summary = trend_data.get("summary", {})
        col1, col2, col3 = st.columns(3)
        
        with col1:
            st.metric(
                "💰 Total Cost",
                format_currency(summary.get("total", 0))
            )
        with col2:
            st.metric(
                "📊 Period Change", 
                format_percentage(summary.get("change_pct", 0))
            )
        with col3:
            st.metric(
                "📅 Months",
                f"{summary.get('months', 0)} months"
            )
        
        # Multi-line chart
        st.subheader(f"📈 Cost Trends by {groupby.title()}")
        
        # Get top dimensions for better visibility
        top_dimensions = df.groupby('dimension')['cost'].sum().nlargest(10).index
        filtered_df = df[df['dimension'].isin(top_dimensions)]
        
        fig = px.line(
            filtered_df,
            x="invoice_month",
            y="cost", 
            color="dimension",
            title=f"Cost Trends by {groupby.title()}",
            labels={"cost": "Cost ($)", "invoice_month": "Month", "dimension": groupby.title()}
        )
        fig.update_layout(height=500)
        st.plotly_chart(fig, use_container_width=True)
        
        # Stacked area chart
        st.subheader(f"📊 Stacked Cost Analysis")
        
        fig_area = px.area(
            filtered_df,
            x="invoice_month",
            y="cost",
            color="dimension",
            title=f"Cumulative Cost Distribution by {groupby.title()}",
            labels={"cost": "Cost ($)", "invoice_month": "Month", "dimension": groupby.title()}
        )
        fig_area.update_layout(height=500)
        st.plotly_chart(fig_area, use_container_width=True)
        
        # Data table
        st.subheader("📋 Detailed Data")
        
        # Pivot table for better presentation
        pivot_df = df.pivot_table(
            values='cost',
            index='invoice_month', 
            columns='dimension',
            aggfunc='sum',
            fill_value=0
        )
        
        # Format as currency
        formatted_df = pivot_df.applymap(lambda x: f"${x:,.2f}")
        st.dataframe(formatted_df, use_container_width=True)
        
    else:
        st.warning("No cost trend data available for the selected period")

# Recommendations Page  
elif page == "💡 Recommendations":
    st.header("💡 Cost Optimization Recommendations")
    
    # Category filter
    category = st.selectbox(
        "🏷️ Filter by Category",
        options=["All", "Idle", "Underutilized", "Governance"],
        index=0
    )
    
    category_param = category.lower() if category != "All" else None
    
    # Get recommendations
    rec_data = get_recommendations_data(category_param)
    recommendations = rec_data.get("recommendations", [])
    total_savings = rec_data.get("total_potential_savings", 0)
    
    if total_savings > 0:
        st.success(f"💰 **Total Potential Monthly Savings: {format_currency(total_savings)}**")
    
    if recommendations:
        st.write(f"Found **{len(recommendations)}** optimization opportunities:")
        
        # Group by category for better organization
        categories = {}
        for rec in recommendations:
            cat = rec.get("category", "other")
            if cat not in categories:
                categories[cat] = []
            categories[cat].append(rec)
        
        for cat, cat_recs in categories.items():
            st.subheader(f"🏷️ {cat.title()} Recommendations")
            
            for i, rec in enumerate(cat_recs):
                with st.container():
                    # Recommendation card
                    savings_text = ""
                    if rec.get("monthly_savings", 0) > 0:
                        savings_text = f"💰 **Monthly Savings:** {format_currency(rec['monthly_savings'])}"
                    
                    st.markdown(f"""
                    <div class="recommendation-card">
                        <h4>🎯 {rec.get('type', '').replace('_', ' ').title()}</h4>
                        <p><strong>Resource:</strong> {rec.get('resource_id', 'Unknown')}</p>
                        <p><strong>Service:</strong> {rec.get('service', 'Unknown')}</p>
                        <p><strong>Description:</strong> {rec.get('description', 'No description')}</p>
                    </div>
                    """, unsafe_allow_html=True)
                    
                    col1, col2, col3, col4 = st.columns(4)
                    
                    with col1:
                        if rec.get("monthly_savings", 0) > 0:
                            st.metric("💰 Monthly Savings", format_currency(rec["monthly_savings"]))
                    
                    with col2:
                        confidence = rec.get("confidence", 0)
                        st.metric("🎯 Confidence", f"{confidence:.0%}")
                    
                    with col3:
                        effort = rec.get("implementation_effort", "Unknown")
                        effort_color = {"Easy": "🟢", "Medium": "🟡", "Hard": "🔴"}.get(effort, "⚪")
                        st.metric("⚙️ Effort", f"{effort_color} {effort}")
                    
                    with col4:
                        risk = rec.get("risk_level", "Unknown")
                        risk_color = {"Low": "🟢", "Medium": "🟡", "High": "🔴"}.get(risk, "⚪")
                        st.metric("⚠️ Risk", f"{risk_color} {risk}")
                    
                    st.divider()
    
    else:
        st.info("🎉 No optimization recommendations found. Your cloud costs are well-optimized!")

# System Health Page
elif page == "⚙️ System Health":
    st.header("⚙️ System Health & Metrics")
    
    # API Health
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("🔌 API Health")
        
        try:
            health_response = requests.get(f"{API_BASE_URL}/health", timeout=5)
            if health_response.status_code == 200:
                health_data = health_response.json()
                st.success("✅ API is healthy")
                
                st.json(health_data)
            else:
                st.error(f"❌ API health check failed: {health_response.status_code}")
        except Exception as e:
            st.error(f"❌ Cannot reach API: {e}")
    
    with col2:
        st.subheader("📊 API Metrics")
        
        try:
            metrics_response = requests.get(f"{API_BASE_URL}/metrics", timeout=5)
            if metrics_response.status_code == 200:
                metrics_data = metrics_response.json()
                
                st.metric("📈 API Requests", metrics_data.get("api_requests_total", 0))
                st.metric("⚡ Avg Response Time", f"{metrics_data.get('average_response_time_seconds', 0):.2f}s")
                st.metric("🎯 Cache Hits", metrics_data.get("cache_hits_total", 0))
                st.metric("🔤 LLM Tokens", metrics_data.get("llm_tokens_total", 0))
                
            else:
                st.error("Failed to fetch metrics")
        except Exception as e:
            st.error(f"Cannot fetch metrics: {e}")
    
    # Database info
    st.subheader("🗄️ Database Information")
    
    if os.path.exists(DB_PATH):
        try:
            conn = sqlite3.connect(DB_PATH)
            
            # Table info
            tables_df = pd.read_sql_query("""
                SELECT name, 
                       (SELECT COUNT(*) FROM sqlite_master WHERE type='table') as table_count
                FROM sqlite_master 
                WHERE type='table'
            """, conn)
            
            st.success(f"✅ Database connected ({len(tables_df)} tables)")
            
            # Record counts
            col1, col2 = st.columns(2)
            
            with col1:
                try:
                    billing_count = pd.read_sql_query("SELECT COUNT(*) as count FROM billing", conn)
                    st.metric("📊 Billing Records", f"{billing_count.iloc[0]['count']:,}")
                    
                    resources_count = pd.read_sql_query("SELECT COUNT(*) as count FROM resources", conn)  
                    st.metric("🖥️ Resources", f"{resources_count.iloc[0]['count']:,}")
                except:
                    st.warning("Could not fetch record counts")
            
            with col2:
                try:
                    date_range = pd.read_sql_query("""
                        SELECT MIN(invoice_month) as min_date, MAX(invoice_month) as max_date 
                        FROM billing
                    """, conn)
                    
                    if not date_range.empty:
                        st.metric("📅 Date Range", f"{date_range.iloc[0]['min_date']} to {date_range.iloc[0]['max_date']}")
                    
                    total_cost = pd.read_sql_query("SELECT SUM(cost) as total FROM billing", conn)
                    if not total_cost.empty:
                        st.metric("💰 Total Historical Cost", format_currency(total_cost.iloc[0]['total'] or 0))
                except:
                    st.warning("Could not fetch date/cost info")
            
            conn.close()
            
        except Exception as e:
            st.error(f"❌ Database error: {e}")
    else:
        st.error("❌ Database file not found")
    
    # Environment info
    st.subheader("🌍 Environment")
    
    env_info = {
        "API Base URL": API_BASE_URL,
        "Database Path": DB_PATH,
        "Streamlit Version": st.__version__,
        "Current Time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    
    for key, value in env_info.items():
        st.text(f"{key}: {value}")

# Footer
st.markdown("---")
st.markdown("""
<div style='text-align: center; color: gray; padding: 1rem;'>
    🏗️ <strong>AI-Native Cloud Spend Analytics</strong> | 
    Built with FastAPI, Streamlit, LangChain & Chroma | 
    <a href="/docs" target="_blank">API Documentation</a>
</div>
""", unsafe_allow_html=True)

# Auto-refresh option in sidebar
if st.sidebar.checkbox("🔄 Auto Refresh (30s)"):
    time.sleep(30)
    st.rerun()