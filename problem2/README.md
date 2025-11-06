# HW3 problem 2

**Region:** us-west-2  
**Table:** arxiv-papers  
**EC2 Public IP:** 18.188.204.133

## 1. Schema Design Decisions
- **PK/SK:** `PK` encodes entity (`CATEGORY#name`, `AUTHOR#name`, `KEYWORD#word`, `PAPER#id`); `SK` encodes time or id (`YYYY-MM-DD#arxiv_id`).  
  ➜ Supports recent-in-category (range on `SK`) and direct group lookups.
- **GSIs (3):**  
  1) `AuthorIndex (GSI1PK=AUTHOR#{name})` – query by author.  
  2) `PaperIdIndex (GSI2PK=PAPER#{id})` – get by arXiv id.  
  3) `KeywordIndex (GSI3PK=KEYWORD#{word})` – query by keyword.
- **Denormalization trade-off:** Duplicate items per paper (per category/author/keyword) to get O(1) key-based reads instead of joins.

## 2. Denormalization Analysis
- **Papers loaded:** 500  
- **Total items:** 7,295  
- **Avg items/paper (factor):** ~14.6×  
- **Most duplication:** **Keyword** items (~10 per paper on average).

## 3. Query Limitations
- Not efficient: global counts/aggregations (e.g., “count total papers by author”, “most cited globally”), full‑text search.  
- Reason: DynamoDB optimizes known-partition-key access; scans/aggregations require external compute or streams.

## 4. When to Use DynamoDB
- Prefer DynamoDB for low‑latency key/range reads at scale with predictable access patterns.  
- Prefer PostgreSQL when you need joins, ad‑hoc queries, or complex aggregations.  
- Trade-offs: DynamoDB = denormalization + limited querying; PostgreSQL = richer queries but less auto-scaling.

## 5. EC2 Deployment
- **Public IP:** 18.188.204.133; ports 22/8080 open.  
- **Credentials:** configured via `aws configure` (region us-west-2).  
- **Challenges:** slow upload due to local `venv` (resolved by removing); missing `awscli` on Ubuntu 24.04 (installed AWS CLI v2); initial credential error fixed after configure.

## Endpoints (for grading)
- `GET /papers/recent?category=cs.LG&limit=5`  
- `GET /papers/author/{author_name}`  
- `GET /papers/{arxiv_id}`  
- `GET /papers/search?category={c}&start={d1}&end={d2}`  
- `GET /papers/keyword/{kw}?limit=5`
