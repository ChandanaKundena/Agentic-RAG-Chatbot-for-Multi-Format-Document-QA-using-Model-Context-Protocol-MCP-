# Quick Start Guide - Agentic RAG Chatbot

## 5-Minute Setup

### Step 1: Install Dependencies (2 minutes)

```bash
# Navigate to project directory
cd d:\Rag project

# Install all required packages
pip install -r requirements.txt
```

**Expected Output**:
```
Collecting streamlit==1.28.1
Collecting sentence-transformers==2.2.2
Collecting chromadb==0.4.22
...
Successfully installed [packages]
```

### Step 2: Run the Application (30 seconds)

```bash
streamlit run app.py
```

**Expected Output**:
```
  You can now view your Streamlit app in your browser.

  Local URL: http://localhost:8501
  Network URL: http://192.168.x.x:8501
```

### Step 3: Access in Browser (30 seconds)

- Open: http://localhost:8501
- You should see the login screen

## First Usage: Complete Workflow

### 1. Register Account (1 minute)

```
Tab: "📝 Register"
├─ Username: testuser
├─ Password: password123
├─ Confirm: password123
├─ Full Name: Test User
├─ Email: test@example.com
└─ Click: Register
```

**Response**: "Registration successful! Please login!"

### 2. Login (30 seconds)

```
Tab: "🔐 Login"
├─ Username: testuser
├─ Password: password123
└─ Click: Login
```

**After Login**: Redirects to main chat interface

### 3. Upload Sample Document (1 minute)

**Prepare Test File**:

Create `sample.txt` with content:
```
Machine Learning is a subset of Artificial Intelligence that enables 
computer systems to learn from and make decisions based on data.

Key Metrics for ML Projects:
1. Accuracy: 95%
2. Precision: 92%
3. Recall: 88%
4. F1-Score: 90%

These metrics are tracked quarterly.
```

**Upload Process**:
1. Sidebar → "📚 Document Management"
2. Click file uploader
3. Select `sample.txt`
4. Wait for "✓ Selected" message
5. Click "📖 Process"
6. Wait for success message

**Expected Result**:
```
✅ Processed sample.txt
Extracted 3 chunks
```

### 4. Ask Questions (1 minute)

In the chat input, type questions:

**Question 1**: "What are the ML metrics?"
```
Expected Answer: Should include Accuracy, Precision, Recall, F1-Score
Source: sample.txt with high relevance
```

**Question 2**: "What is Machine Learning?"
```
Expected Answer: Definition from the document
Source: sample.txt
```

**Question 3**: "What is Python?"
```
Expected Answer: Wikipedia article (fallback)
Source: Wikipedia (Not in your PDF)
```

### 5. View Sources (30 seconds)

Each response has a "📚 Sources" section:
- Click to expand
- See document name
- See relevance match percentage
- See text excerpt

## Testing Different Document Types

### PDF Test

1. Create simple PDF with text content
2. Upload via UI
3. Ask questions about content
4. Verify answers match PDF content

### PPTX Test

1. Create PowerPoint with 3 slides
2. Each slide with different content
3. Upload via UI
4. Ask questions about slide content

### CSV Test

1. Create CSV file:
```csv
Product,Q1_Sales,Q2_Sales,Q3_Sales
Widget A,1000,1200,1400
Widget B,800,900,950
```

2. Upload and ask: "What were Widget A's Q2 sales?"
3. Should answer: "1200"

### DOCX Test

1. Create Word document with paragraphs
2. Upload and query content
3. Verify answer extraction

## Troubleshooting

### Issue: "ModuleNotFoundError: No module named 'agents'"

**Solution**:
```bash
# Reinstall package dependencies
pip install -e .

# Or ensure you're in correct directory
cd d:\Rag project
python -c "import agents; print('OK')"
```

### Issue: "ChromaDB connection error"

**Solution**:
```bash
# Delete existing ChromaDB
rmdir /s chroma_db

# Restart app (will recreate)
streamlit run app.py
```

### Issue: "SentenceTransformer model not found"

**Solution**:
```bash
# Download model manually
python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

# Or set download directory
set HF_HOME=C:\huggingface
```

### Issue: "Timeout processing document"

**Solution**:
- Try with smaller documents first
- Check internet connection (for embedding model download)
- Increase timeout in app.py (default 30 seconds)

### Issue: "Wikipedia timeout"

**Solution**:
- Try different query wording
- Check internet connection
- Wikipedia may be temporarily unavailable

## Performance Testing

### Measure Speed

1. **Upload Speed**:
   ```
   Upload 5-page PDF → Measure time
   Expected: < 2 seconds
   ```

2. **Query Speed**:
   ```
   Ask simple question → Measure time
   Expected: 1-2 seconds
   ```

3. **Wikipedia Fallback**:
   ```
   Ask unknown question → Measure time
   Expected: 2-3 seconds (API call)
   ```

### Monitor Memory

1. Open Task Manager
2. Python.exe process
3. Note memory usage (expected: 500MB-1GB)

## Testing the MCP System

### Verify Message Flow

Add debug code to `app.py`:

```python
# After st.rerun() in process_query()
print("Message History:")
for msg in message_bus.get_history():
    print(f"  {msg.sender} → {msg.receiver}: {msg.type}")
```

**Expected Output**:
```
Message History:
  UI → IngestionAgent: DOCUMENT_UPLOAD
  IngestionAgent → RetrievalAgent: INGEST_RESPONSE
  UI → RetrievalAgent: RETRIEVAL_REQUEST
  RetrievalAgent → LLMResponseAgent: RETRIEVAL_RESULT
  LLMResponseAgent → UI: LLM_RESPONSE
```

### Verify Agent Communication

1. Upload document → Check console for agent logs
2. Each step should show progress:
   ```
   [IngestionAgent] Processing 1 documents
   [RetrievalAgent] Creating embeddings for 3 chunks
   [LLMResponseAgent] Generating response from context
   ```

## Multi-User Testing

### Test Concurrent Users

1. **User 1**:
   - Register: user1 / pass1
   - Login and upload document
   - Ask questions

2. **User 2** (New browser/incognito):
   - Register: user2 / pass2
   - Login
   - Different document
   - Verify isolation

**Result**: Each user should have separate documents and chat history

## Document Format Testing Matrix

| Format | File | Test Query | Expected Result |
|--------|------|-----------|-----------------|
| PDF | sample.pdf | "What is X?" | Answer from PDF |
| PPTX | slides.pptx | Content from slide | Answer from slide |
| CSV | data.csv | "Column value?" | Answer from row |
| DOCX | doc.docx | "Paragraph content?" | Answer from paragraph |
| TXT | file.txt | Any query | Answer from text |
| MD | file.md | Markdown formatted | Answer preserves format |

## Advanced Testing

### Test Agent Error Handling

1. **Empty File Upload**:
   - Create empty text file
   - Upload and verify error message

2. **Unsupported Format**:
   - Try to upload .exe or image
   - Should be rejected by file uploader

3. **Large Document**:
   - Create 100-page PDF
   - Upload and measure time
   - Check memory usage

### Test Wikipedia Fallback

1. **Ask Unknown Question**:
   - Query: "What is quantum computing?"
   - Should get Wikipedia article
   - Source shows "Wikipedia"

2. **With No Documents**:
   - Upload nothing
   - Ask any question
   - Should go to Wikipedia

3. **Query Cleaning**:
   - Ask: "What is Python?"
   - Ask: "Tell me about Python"
   - Ask: "Explain Python"
   - All should return same Wikipedia article

## Stress Testing

### Test with Multiple Documents

1. Upload 10 different documents
2. Each with different topics
3. Ask questions about each
4. Verify correct source attribution

### Test with Long Conversations

1. Ask 20 sequential questions
2. Check chat history displays correctly
3. Verify no memory leaks
4. Check speed doesn't degrade

## Useful Debugging Commands

```bash
# Check if agents are initialized
python -c "from agents import IngestionAgent; IngestionAgent()"

# Test file parser
python -c "
from agents.mcp.utils.file_parser import FileParser
p = FileParser()
text = p.parse_file(open('sample.txt', 'rb'), 'txt')
print(f'Parsed {len(text)} characters')
"

# Test embeddings
python -c "
from sentence_transformers import SentenceTransformer
model = SentenceTransformer('all-MiniLM-L6-v2')
emb = model.encode('Hello world')
print(f'Embedding dimension: {len(emb)}')
"

# Test ChromaDB
python -c "
import chromadb
client = chromadb.EphemeralClient()
col = client.create_collection('test')
print('ChromaDB OK')
"

# Test message bus
python -c "
from agents.mcp.message_bus import message_bus, create_mcp_message
msg = create_mcp_message('Test', 'Test', 'TEST_TYPE', {})
print(f'Message created: {msg.trace_id}')
"
```

## Expected Demo Workflow (5 minutes)

### Minute 1: Setup & Registration
```
- Open app
- Show login/register screen
- Register new account
- Show successful login
```

### Minute 2: Upload Document
```
- Show file upload interface
- Select sample document
- Show "Processing..." spinner
- Show "✅ Processed" confirmation
- Show document in sidebar
```

### Minute 3: Ask Questions
```
- Type first question
- Show "Processing..." spinner
- Display answer with full text
- Highlight relevance score
- Show sources
```

### Minute 3-4: Source & Fallback
```
- Click "📚 Sources" to expand
- Show source file name
- Show excerpt preview
- Ask unknown question
- Show Wikipedia fallback
```

### Minute 4-5: Architecture Explanation
```
- Show architecture diagram (from PPT)
- Explain 3-agent system
- Show MCP message flow
- Discuss tech stack
- Demo complete
```

---

**Ready to test?**

```bash
streamlit run app.py
```

Visit: http://localhost:8501

**Enjoy the Agentic RAG Chatbot! 🚀**
