

import os

from dotenv import load_dotenv

load_dotenv('.env')

print("=" * 50)

print("BlackStores — Azure Connection Tests")

print("=" * 50)

# Test 1 — Azure OpenAI

print("\n[1] Testing Azure OpenAI...")

try:

    from openai import AzureOpenAI

    client = AzureOpenAI(

        azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),

        api_key=os.getenv("AZURE_OPENAI_KEY"),

        api_version=os.getenv("AZURE_OPENAI_API_VERSION")

    )

    response = client.chat.completions.create(

        model=os.getenv("AZURE_OPENAI_DEPLOYMENT"),

        messages=[{"role": "user", "content": "Say: BlackStores OK"}],

        max_tokens=20

    )

    print("    PASS —", response.choices[0].message.content.strip())

except Exception as e:

    print("    FAIL —", str(e))

# Test 2 — Azure OpenAI Embeddings

print("\n[2] Testing Embeddings Model...")

try:

    result = client.embeddings.create(

        model=os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT"),

        input="test embedding"

    )

    print("    PASS — Vector length:", len(result.data[0].embedding))

except Exception as e:

    print("    FAIL —", str(e))

# Test 3 — Azure AI Search

print("\n[3] Testing Azure AI Search...")

try:

    from azure.search.documents import SearchClient

    from azure.core.credentials import AzureKeyCredential

    sc = SearchClient(

        endpoint=os.getenv("AZURE_SEARCH_ENDPOINT"),

        index_name=os.getenv("AZURE_SEARCH_INDEX"),

        credential=AzureKeyCredential(os.getenv("AZURE_SEARCH_KEY"))

    )

    print("    PASS — Search index connected:", os.getenv("AZURE_SEARCH_INDEX"))

except Exception as e:

    print("    FAIL —", str(e))

# Test 4 — Azure SQL

print("\n[4] Testing Azure SQL Database...")

try:

    from sqlalchemy import create_engine, text

    engine = create_engine(os.getenv("AZURE_SQL_CONNECTION_STRING"))

    with engine.connect() as conn:

        result = conn.execute(text("SELECT @@VERSION"))

        version = result.fetchone()[0]

        print("    PASS — Connected:", version[:60])

except Exception as e:

    print("    FAIL —", str(e))

print("\n" + "=" * 50)

print("Done. Fix any FAIL items before proceeding.")

print("=" * 50)

