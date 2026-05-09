"""
BlackStores — Azure Connection Tester

Run:  source venv/bin/activate && python test_connections.py
"""

import os
import sys

from dotenv import load_dotenv
load_dotenv()


def test_openai():
    print("=" * 50)
    print("1. Testing Azure OpenAI...")
    print("=" * 50)

    endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "")
    key = os.getenv("AZURE_OPENAI_KEY", "")
    deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT", "")
    api_version = os.getenv("AZURE_OPENAI_API_VERSION", "")

    if not key or "placeholder" in key.lower():
        print("⚠️  SKIPPED — AZURE_OPENAI_KEY not set")
        return False

    try:
        from openai import AzureOpenAI
        client = AzureOpenAI(
            azure_endpoint=endpoint,
            api_key=key,
            api_version=api_version,
        )
        response = client.chat.completions.create(
            model=deployment,
            messages=[{"role": "user", "content": "Say hello in one word"}],
            max_tokens=10,
        )
        answer = response.choices[0].message.content.strip()
        print(f"✅ Azure OpenAI connected!")
        print(f"   Model: {deployment}")
        print(f"   Response: {answer}")
        return True
    except Exception as e:
        print(f"❌ Azure OpenAI FAILED: {e}")
        return False


def test_search():
    print()
    print("=" * 50)
    print("2. Testing Azure AI Search...")
    print("=" * 50)

    endpoint = os.getenv("AZURE_SEARCH_ENDPOINT", "")
    key = os.getenv("AZURE_SEARCH_KEY", "")
    index = os.getenv("AZURE_SEARCH_INDEX", "blackstores-knowledge")

    if not key or "placeholder" in key.lower():
        print("⚠️  SKIPPED — AZURE_SEARCH_KEY not set")
        return False

    try:
        from azure.search.documents import SearchClient
        from azure.core.credentials import AzureKeyCredential

        client = SearchClient(
            endpoint=endpoint,
            index_name=index,
            credential=AzureKeyCredential(key),
        )
        count = client.get_document_count()
        print(f"✅ Azure AI Search connected!")
        print(f"   Index: {index}")
        print(f"   Documents: {count}")
        return True
    except Exception as e:
        error_str = str(e)
        if "not found" in error_str.lower():
            print(f"⚠️  Search connected but index '{index}' not found yet (OK — will be created on seed)")
            return True
        print(f"❌ Azure AI Search FAILED: {e}")
        return False


def test_sql():
    print()
    print("=" * 50)
    print("3. Testing Azure SQL Database...")
    print("=" * 50)

    conn_str = os.getenv("AZURE_SQL_CONNECTION_STRING", "")

    if not conn_str or "sqlite" in conn_str:
        print("⚠️  SKIPPED — still using SQLite")
        return False

    try:
        from sqlalchemy import create_engine, text
        engine = create_engine(conn_str)
        with engine.connect() as conn:
            result = conn.execute(text("SELECT 1 AS test"))
            row = result.fetchone()
            print(f"✅ Azure SQL connected!")
            print(f"   Test query: {row}")
        return True
    except Exception as e:
        print(f"❌ Azure SQL FAILED: {e}")
        if "ODBC" in str(e):
            print("   Fix: brew install msodbcsql18")
        elif "firewall" in str(e).lower() or "Cannot open" in str(e):
            print("   Fix: Azure Portal → SQL Server → Networking → Add your IP")
        elif "Login failed" in str(e):
            print("   Fix: Check your password in .env (special chars need URL-encoding)")
        return False


if __name__ == "__main__":
    print()
    print("🏪 BlackStores — Azure Connection Test")
    print("━" * 50)

    r1 = test_openai()
    r2 = test_search()
    r3 = test_sql()

    print()
    print("━" * 50)
    print("📊 RESULTS")
    print("━" * 50)
    print(f"  {'✅' if r1 else '❌'} Azure OpenAI")
    print(f"  {'✅' if r2 else '❌'} Azure AI Search")
    print(f"  {'✅' if r3 else '❌'} Azure SQL Database")

    if all([r1, r2, r3]):
        print()
        print("🎉 All connected! Next: python -m backend.rag.seed_knowledge_base")
    else:
        print()
        print("⚠️  Fix the failures above, then run this script again.")
    print()
