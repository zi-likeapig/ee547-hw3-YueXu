import argparse, json, os, re, time, collections, sys
import boto3
from botocore.exceptions import ClientError

STOPWORDS = {
    'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for',
    'of', 'with', 'by', 'from', 'up', 'about', 'into', 'through', 'during',
    'is', 'are', 'was', 'were', 'be', 'been', 'being', 'have', 'has', 'had',
    'do', 'does', 'did', 'will', 'would', 'could', 'should', 'may', 'might',
    'can', 'this', 'that', 'these', 'those', 'we', 'our', 'use', 'using',
    'based', 'approach', 'method', 'paper', 'propose', 'proposed', 'show'
}


def ensure_table(dynamodb, table_name):
    """Create table if not exists. PK, SK + 3 GSIs: AuthorIndex, PaperIdIndex, KeywordIndex."""
    client = dynamodb.meta.client
    try:
        desc = client.describe_table(TableName=table_name)
        status = desc['Table']['TableStatus']
        print(f"Table '{table_name}' already exists (status={status}). Using it.")
        existing_gsis = {g['IndexName'] for g in desc['Table'].get('GlobalSecondaryIndexes', [])}
        needed = {'AuthorIndex', 'PaperIdIndex', 'KeywordIndex'}
        missing = needed - existing_gsis
        if missing:
            print(f"[WARNING] Table exists but missing GSIs: {sorted(missing)}. ")
        return dynamodb.Table(table_name)
    except client.exceptions.ResourceNotFoundException:
        pass

    print(f"Creating DynamoDB table: {table_name}")
    params = {
        "TableName": table_name,
        "AttributeDefinitions": [
            {"AttributeName": "PK", "AttributeType": "S"},
            {"AttributeName": "SK", "AttributeType": "S"},
            {"AttributeName": "GSI1PK", "AttributeType": "S"},  # AuthorIndex
            {"AttributeName": "GSI1SK", "AttributeType": "S"},
            {"AttributeName": "GSI2PK", "AttributeType": "S"},  # PaperIdIndex
            {"AttributeName": "GSI3PK", "AttributeType": "S"},  # KeywordIndex
            {"AttributeName": "GSI3SK", "AttributeType": "S"},
        ],
        "KeySchema": [
            {"AttributeName": "PK", "KeyType": "HASH"},
            {"AttributeName": "SK", "KeyType": "RANGE"},
        ],
        "BillingMode": "PAY_PER_REQUEST",
        "GlobalSecondaryIndexes": [
            {
                "IndexName": "AuthorIndex",
                "KeySchema": [
                    {"AttributeName": "GSI1PK", "KeyType": "HASH"},
                    {"AttributeName": "GSI1SK", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            },
            {
                "IndexName": "PaperIdIndex",
                "KeySchema": [
                    {"AttributeName": "GSI2PK", "KeyType": "HASH"}
                ],
                "Projection": {"ProjectionType": "ALL"},
            },
            {
                "IndexName": "KeywordIndex",
                "KeySchema": [
                    {"AttributeName": "GSI3PK", "KeyType": "HASH"},
                    {"AttributeName": "GSI3SK", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            },
        ],
    }
    table = dynamodb.create_table(**params)
    table.wait_until_exists()
    print("Table created and ACTIVE.")
    return table

def load_papers(papers_json_path):
    with open(papers_json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict) and "papers" in data:
        return data["papers"]
    return data

def extract_keywords(abstract, topk=10):
    if not abstract:
        return []
    text = abstract.lower()
    text = re.sub(r"[^a-z\s-]", " ", text)
    tokens = [t for t in re.split(r"\s+", text) if t and t not in STOPWORDS and len(t) > 1]
    counter = collections.Counter(tokens)
    return [w for w, _ in counter.most_common(topk)]

def base_public_fields(p):
    return {
        "arxiv_id": p["arxiv_id"],
        "title": p.get("title"),
        "authors": p.get("authors", []),
        "categories": p.get("categories", []),
        "published": p.get("published"),
        "updated": p.get("updated"),
    }

# get YYYY-MM-DD from ISO datetime
def ymd(date_iso):
    if not date_iso:
        return "0000-00-00"
    return date_iso.split("T")[0]

def make_items_for_paper(p):
    items = []
    pub_day = ymd(p.get("published"))
    aid = p["arxiv_id"]
    cats = p.get("categories", []) or []
    authors = p.get("authors", []) or []
    abstract = p.get("abstract", "")
    keywords = extract_keywords(abstract, topk=10)

    public = base_public_fields(p)

    # main table
    for c in cats:
        items.append({
            "PK": f"CATEGORY#{c}",
            "SK": f"{pub_day}#{aid}",
            "entity": "CATEGORY_ITEM",
            **public
        })

    # GSI1：authors
    for a in authors:
        items.append({
            "PK": f"A#{aid}",
            "SK": f"A#{pub_day}#{aid}",
            "GSI1PK": f"AUTHOR#{a}",
            "GSI1SK": f"{pub_day}#{aid}",
            "entity": "AUTHOR_ITEM",
            **public
        })

    # GSI3：keywords
    for kw in keywords:
        items.append({
            "PK": f"K#{aid}",
            "SK": f"K#{pub_day}#{aid}",
            "GSI3PK": f"KEYWORD#{kw}",
            "GSI3SK": f"{pub_day}#{aid}",
            "entity": "KEYWORD_ITEM",
            **public
        })

    # GSI2：arxiv_id
    items.append({
        "PK": f"PAPER#{aid}",
        "SK": f"PAPER#{aid}",
        "GSI2PK": f"PAPER#{aid}",
        "entity": "PAPER_ITEM",
        **public,
        "abstract": p.get("abstract")
    })

    return items, {
        "category": len(cats),
        "author": len(authors),
        "keyword": len(keywords),
        "paperid": 1
    }


def batch_put_items(table, items):
    with table.batch_writer(overwrite_by_pkeys=['PK', 'SK']) as batch:
        for it in items:
            batch.put_item(Item=it)


def main():
    parser = argparse.ArgumentParser(description="Load HW1 Q2 papers.json into DynamoDB with GSIs and denormalization.")
    parser.add_argument("papers_json_path", type=str)
    parser.add_argument("table_name", type=str)
    parser.add_argument("--region", type=str, default=None)
    args = parser.parse_args()

    session = boto3.Session(region_name=args.region) if args.region else boto3.Session()
    dynamodb = session.resource("dynamodb")

    table = ensure_table(dynamodb, args.table_name)

    print(f"Loading papers from {args.papers_json_path} ...")
    papers = load_papers(args.papers_json_path)
    if not isinstance(papers, list):
        print("[ERROR] papers.json 格式不正确：应为列表。", file=sys.stderr)
        sys.exit(1)

    print("Extracting keywords from abstracts...")
    total_items = 0
    brk = {"category":0, "author":0, "keyword":0, "paperid":0}

    start = time.time()
    per_batch = 0
    buffer = []

    for p in papers:
        if "arxiv_id" not in p:
            continue
        items, cnt = make_items_for_paper(p)
        buffer.extend(items)
        total_items += len(items)
        for k in brk:
            brk[k] += cnt[k]
        if len(buffer) >= 1000:
            batch_put_items(table, buffer)
            per_batch += 1
            buffer.clear()

    if buffer:
        batch_put_items(table, buffer)

    elapsed = time.time() - start
    n_papers = len(papers)
    factor = (total_items / n_papers) if n_papers else 0.0

    print(f"Loaded {n_papers:,} papers")
    print(f"Created {total_items:,} DynamoDB items (denormalized)")
    print(f"Denormalization factor: {factor:.1f}x\n")

    print("Storage breakdown:")
    print(f"  - Category items: {brk['category']:,} ({(brk['category']/n_papers):.1f} per paper avg)")
    print(f"  - Author items:   {brk['author']:,} ({(brk['author']/n_papers):.1f} per paper avg)")
    print(f"  - Keyword items:  {brk['keyword']:,} ({(brk['keyword']/n_papers):.1f} per paper avg)")
    print(f"  - Paper ID items: {brk['paperid']:,} ({(brk['paperid']/n_papers):.1f} per paper avg)")
    print(f"\nCompleted in {elapsed:.1f}s.")

if __name__ == "__main__":
    main()
