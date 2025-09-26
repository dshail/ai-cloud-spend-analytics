#!/bin/bash

# AI-Native Cloud Spend Analytics - Quick Setup Script
# This script helps you get the application running in under 5 minutes

set -e

echo "🚀 AI-Native Cloud Spend Analytics - Quick Setup"
echo "================================================"

# Check prerequisites
echo "📋 Checking prerequisites..."

# Check Python
if command -v python3 &> /dev/null; then
    PYTHON_VERSION=$(python3 --version 2>&1 | cut -d' ' -f2)
    echo "✅ Python $PYTHON_VERSION found"
else
    echo "❌ Python 3.9+ required but not found"
    exit 1
fi

# Check Docker
if command -v docker &> /dev/null; then
    echo "✅ Docker found"
else
    echo "❌ Docker required but not found. Please install Docker."
    exit 1
fi

# Check Docker Compose
if command -v docker-compose &> /dev/null; then
    echo "✅ Docker Compose found"
else
    echo "❌ Docker Compose required but not found. Please install Docker Compose."
    exit 1
fi

# Create directories
echo "📁 Creating directories..."
mkdir -p data logs chroma_db

# Check for .env file
if [ ! -f .env ]; then
    echo "⚙️ Creating .env file from template..."
    cp .env.example .env
    echo "📝 Please edit .env file and add your OpenAI API key:"
    echo "   OPENAI_API_KEY=your-api-key-here"
    echo ""
    read -p "Press Enter after you've added your API key to continue..."
else
    echo "✅ .env file found"
fi

# Check if API key is set
if ! grep -q "OPENAI_API_KEY=.*[^[:space:]]" .env; then
    echo "❌ OpenAI API key not found in .env file"
    echo "Please add your API key to the .env file:"
    echo "   OPENAI_API_KEY=your-api-key-here"
    exit 1
fi

# Generate sample data if database doesn't exist
if [ ! -f data/cloud_spend.db ]; then
    echo "📊 Generating sample data..."
    python3 data_generator.py
else
    echo "✅ Sample data already exists"
fi

# Install Python dependencies for local development
echo "📦 Installing Python dependencies..."
pip3 install -r requirements.txt

echo ""
echo "🎉 Setup completed successfully!"
echo ""
echo "🚀 Choose how to run the application:"
echo ""
echo "Option 1: Docker Compose (Recommended)"
echo "  docker-compose up -d"
echo ""
echo "Option 2: Local Development"
echo "  Terminal 1: python3 main_api.py"
echo "  Terminal 2: streamlit run dashboard_streamlit.py"
echo ""
echo "📱 Access Points:"
echo "  🏠 Dashboard: http://localhost:8501"
echo "  📚 API Docs: http://localhost:8000/docs"
echo "  🔍 Health Check: http://localhost:8000/health"
echo ""
echo "💬 Try these sample questions in the chat:"
echo "  • What are my total costs for August 2025?"
echo "  • Which service is driving the highest costs?"
echo "  • What optimization opportunities do you recommend?"
echo ""
echo "🧪 Run tests:"
echo "  python3 test_comprehensive.py"
echo ""

# Offer to start with Docker Compose
read -p "🐳 Start with Docker Compose now? (y/n): " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    echo "🚀 Starting application with Docker Compose..."
    docker-compose up -d
    
    echo ""
    echo "⏳ Waiting for services to start..."
    sleep 10
    
    # Check if services are running
    if curl -s http://localhost:8000/health > /dev/null; then
        echo "✅ API is running!"
    else
        echo "⚠️ API might still be starting. Check with: docker-compose logs api"
    fi
    
    if curl -s http://localhost:8501/_stcore/health > /dev/null; then
        echo "✅ Dashboard is running!"
    else
        echo "⚠️ Dashboard might still be starting. Check with: docker-compose logs dashboard"
    fi
    
    echo ""
    echo "🎊 Application is ready!"
    echo "🏠 Dashboard: http://localhost:8501"
    echo "📚 API Docs: http://localhost:8000/docs"
    echo ""
    echo "📊 View logs: docker-compose logs -f"
    echo "🛑 Stop application: docker-compose down"
    
else
    echo "✅ Setup complete! Use the commands above to start the application."
fi