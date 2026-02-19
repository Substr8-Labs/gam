# GAM Specification v0.1

## Directory Structure

```
<repo>/
├── MEMORY.md                 # Hot tier - always loaded (curated essentials)
├── memory/
│   ├── daily/
│   │   └── YYYY-MM-DD.md    # Daily event logs
│   ├── topics/
│   │   └── <topic>.md       # Topic-organized memories
│   ├── entities/
│   │   └── <entity>.md      # Entity profiles (people, orgs, projects)
│   └── archive/
│       └── <year>/          # Cold storage
└── .gam/
    ├── config.yaml          # GAM configuration
    ├── index.sqlite         # Temporal index
    ├── access.jsonl         # Access log for reinforcement
    └── embeddings/          # Semantic index (optional)
```

## Memory File Format

Each memory file uses YAML frontmatter + Markdown body:

```markdown
---
gam_version: 1
id: mem_<timestamp>_<random>
created: <ISO-8601>
modified: <ISO-8601>
source: <conversation|observation|user|inferred|import>
confidence: <high|medium|low>
classification: <private|shared|public>
tags: [<tag>, ...]
related: [<path>, ...]
decay_exempt: <bool>  # true for permanent memories
---

# Title

Content in Markdown format.

## Section

More content...
```

## Commit Message Convention

```
memory(<scope>): <brief description>

- Source: <source type and details>
- Confidence: <level with reasoning>
- Classification: <level>
- Related: <comma-separated paths>

<optional body explaining the memory>

Signed-off-by: <name> <email>
```

**Scopes:**
- `core` - MEMORY.md changes
- `daily` - Daily log entries
- `topic/<name>` - Topic file changes
- `entity/<name>` - Entity profile changes
- `config` - GAM configuration changes
- `forget` - Memory deletions

## Memory Operations

### Remember

1. Determine target file based on content type
2. Generate memory ID: `mem_<unix_ms>_<4-char-random>`
3. Create/append entry with frontmatter
4. Stage file
5. Commit with convention message
6. Sign commit (if configured)
7. Update indexes

### Recall

1. Parse query
2. Search semantic index (if available)
3. Fall back to keyword search in files
4. Apply temporal scoring (decay)
5. Filter by classification/access
6. Log access for reinforcement
7. Return with provenance metadata

### Verify

1. Locate memory by ID or content hash
2. Find originating commit
3. Verify commit signature (if signed)
4. Check content integrity (hash match)
5. Build lineage (git log)
6. Return verification result

### Forget

**Soft delete (default):**
1. Remove content from file
2. Leave tombstone: `<!-- FORGOTTEN: <reason> -->`
3. Commit with `memory(forget):` prefix

**Hard delete (PII/legal):**
1. Use git-filter-repo or BFG
2. Expire reflog
3. Force push (if remote)
4. Log deletion externally

## Temporal Scoring

```
score = base_relevance * decay_factor * reinforcement_bonus

decay_factor = e^(-λ * days_since_creation)
    where λ = 0.01 (half-life ~69 days)

reinforcement_bonus = 1 + (0.1 * access_count_last_30_days)
```

Memories marked `decay_exempt: true` skip decay calculation.

## Index Schema (SQLite)

```sql
CREATE TABLE memories (
    id TEXT PRIMARY KEY,
    file_path TEXT NOT NULL,
    commit_sha TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    modified_at INTEGER NOT NULL,
    source TEXT,
    confidence TEXT,
    classification TEXT,
    content_hash TEXT,
    embedding_id INTEGER
);

CREATE TABLE access_log (
    id INTEGER PRIMARY KEY,
    memory_id TEXT NOT NULL,
    accessed_at INTEGER NOT NULL,
    query TEXT,
    FOREIGN KEY (memory_id) REFERENCES memories(id)
);

CREATE INDEX idx_memories_created ON memories(created_at);
CREATE INDEX idx_memories_classification ON memories(classification);
CREATE INDEX idx_access_memory ON access_log(memory_id);
```

## Configuration (.gam/config.yaml)

```yaml
version: 1

repository:
  path: .  # Relative to config location
  remote: null  # Optional git remote

identity:
  name: "Ada"
  email: "ada@substr8labs.com"
  sign_commits: true
  signing_key: null  # Auto-detect if null

tiers:
  hot:
    files: ["MEMORY.md"]
    max_tokens: 4000
  warm:
    dirs: ["memory/daily", "memory/topics", "memory/entities"]
    max_results: 10
  cold:
    dirs: ["memory/archive"]
    max_results: 5

decay:
  enabled: true
  lambda: 0.01  # ~69 day half-life
  exempt_tags: ["permanent", "identity"]

retrieval:
  embedding_model: "all-MiniLM-L6-v2"
  similarity_threshold: 0.5
  
sync:
  auto_push: false
  auto_pull: true
  interval_seconds: 300
```

## FDAA Integration

GAM memories can be wrapped as FDAA artifacts:

```yaml
artifact:
  type: memory
  version: 1
  gam:
    id: mem_1708344000000_a1b2
    file: memory/topics/health.md
    commit: 8a7f3b2c
    signature: <gpg-sig>
  content_hash: sha256:<hash>
  provenance:
    source: conversation
    actor: ada@substr8labs.com
    timestamp: 2026-02-19T08:00:00Z
```
