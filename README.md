# EE547 HW3 – Applied and Cloud Computing for Electrical Engineers

**Name:** Yue Xu   
**Email:** xuyue010515@163.com  
**USC ID:** 5445769826  
**AWS Region (Problem 2):** us-west-2


---

## Problem 1 (Relational Database – PostgreSQL)

- Build a normalized relational schema and run SQL queries in **PostgreSQL**.  
- The database is launched via **Docker Compose** in `problem1/`.

**Run:**
```bash
cd problem1
docker compose up -d                    # start Postgres (and Adminer if provided)
# connect (pick one)
docker exec -it <postgres-container> psql -U <user> -d <db>
# or use psql from host with the mapped port in docker-compose.yaml
# or open Adminer in browser if enabled (see compose file for port)
```
> Use the credentials/ports defined in `problem1/docker-compose.yaml`.  
> Then execute the provided SQL files (e.g., schema + sample data + queries).

---

## Problem 2 (NoSQL – DynamoDB + API on EC2)

- Load `papers.json` to DynamoDB with denormalized items and 3 GSIs.  
- Provide five query patterns via CLI and HTTP API.  
- Deployed to EC2 and publicly accessible.

**Run (local/EC2):**
```bash
cd problem2
python load_data.py papers.json arxiv-papers --region us-west-2
python query_papers.py recent cs.LG --limit 5 --table arxiv-papers --region us-west-2
python api_server.py 8080 --table arxiv-papers --region us-west-2
```

**Example endpoint:**  
`http://<EC2_PUBLIC_IP>:8080/papers/recent?category=cs.LG&limit=5`

---

## Design Notes / Trade-offs (brief)
- Keys: `PK` encodes entity; `SK` encodes date/id.  
- GSIs (3): Author / PaperId / Keyword.  
- Denormalization: ~14.6× items per paper to achieve fast lookups.  
- DynamoDB vs PostgreSQL: choose DynamoDB for low-latency key/range reads at scale; PostgreSQL for joins/aggregations.

