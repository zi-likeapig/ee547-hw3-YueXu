import argparse
import json
import time
import sys
import boto3
from boto3.dynamodb.conditions import Key
from decimal import Decimal
from botocore.exceptions import BotoCoreError, ClientError

# ---------------------------
# Helpers
# ---------------------------

def _to_float(obj):
    """Convert Decimal -> float recursively so we can JSON-dump cleanly."""
    if isinstance(obj, list):
        return [_to_float(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _to_float(v) for k, v in obj.items()}
    if isinstance(obj, Decimal):
        return float(obj)
    return obj

def _print_json(payload):
    print(json.dumps(payload, ensure_ascii=False, indent=2))

dynamodb = None


def query_recent_in_category(table_name, category, limit=20):
    """
    Query 1: Browse recent papers in category.
    Uses: Main table partition key query with sort key descending.
    """
    response = dynamodb.Table(table_name).query(
        KeyConditionExpression=Key('PK').eq(f'CATEGORY#{category}'),
        ScanIndexForward=False,
        Limit=limit
    )
    return response['Items']

def query_papers_by_author(table_name, author_name):
    """
    Query 2: Find all papers by author.
    Uses: GSI1 (AuthorIndex) partition key query.
    """
    response = dynamodb.Table(table_name).query(
        IndexName='AuthorIndex',
        KeyConditionExpression=Key('GSI1PK').eq(f'AUTHOR#{author_name}')
    )
    return response['Items']

def get_paper_by_id(table_name, arxiv_id):
    """
    Query 3: Get specific paper by ID.
    Uses: GSI2 (PaperIdIndex) for direct lookup.
    """
    response = dynamodb.Table(table_name).query(
        IndexName='PaperIdIndex',
        KeyConditionExpression=Key('GSI2PK').eq(f'PAPER#{arxiv_id}')
    )
    return response['Items'][0] if response['Items'] else None

def query_papers_in_date_range(table_name, category, start_date, end_date):
    """
    Query 4: Papers in category within date range.
    Uses: Main table with composite sort key range query.
    """
    response = dynamodb.Table(table_name).query(
        KeyConditionExpression=(
            Key('PK').eq(f'CATEGORY#{category}') &
            Key('SK').between(f'{start_date}#', f'{end_date}#zzzzzzz')
        )
    )
    return response['Items']

def query_papers_by_keyword(table_name, keyword, limit=20):
    """
    Query 5: Papers containing keyword.
    Uses: GSI3 (KeywordIndex) partition key query.
    """
    response = dynamodb.Table(table_name).query(
        IndexName='KeywordIndex',
        KeyConditionExpression=Key('GSI3PK').eq(f'KEYWORD#{keyword.lower()}'),
        ScanIndexForward=False,
        Limit=limit
    )
    return response['Items']


def main():
    parser = argparse.ArgumentParser(description="Query ArXiv papers from DynamoDB.")
    parser.add_argument("command", choices=["recent", "author", "get", "daterange", "keyword"])
    parser.add_argument("param1", help="category / author / arxiv_id / category / keyword")
    parser.add_argument("param2", nargs="?", help="for daterange: start_date")
    parser.add_argument("param3", nargs="?", help="for daterange: end_date")
    parser.add_argument("--limit", type=int, default=20, help="Max results for recent/keyword")
    parser.add_argument("--table", required=True, help="DynamoDB table name")
    parser.add_argument("--region", default=None, help="AWS region (e.g., us-west-2)")
    args = parser.parse_args()

    global dynamodb
    dynamodb = boto3.resource("dynamodb", region_name=args.region)

    start = time.time()

    # Decide which query to run
    if args.command == "recent":
        items = query_recent_in_category(args.table, args.param1, args.limit)
        payload = {
            "query_type": "recent_in_category",
            "parameters": {"category": args.param1, "limit": args.limit},
            "results": _to_float(items),
            "count": len(items)
        }

    elif args.command == "author":
        items = query_papers_by_author(args.table, args.param1)
        payload = {
            "query_type": "papers_by_author",
            "parameters": {"author": args.param1},
            "results": _to_float(items),
            "count": len(items)
        }

    elif args.command == "get":
        item = get_paper_by_id(args.table, args.param1)
        payload = {
            "query_type": "paper_by_id",
            "parameters": {"arxiv_id": args.param1},
            "results": _to_float([item] if item else []),
            "count": 1 if item else 0
        }

    elif args.command == "daterange":
        if not args.param3:
            print("[ERROR] daterange requires: <category> <start_date> <end_date>", file=sys.stderr)
            return
        items = query_papers_in_date_range(args.table, args.param1, args.param2, args.param3)
        payload = {
            "query_type": "papers_in_daterange",
            "parameters": {"category": args.param1, "start": args.param2, "end": args.param3},
            "results": _to_float(items),
            "count": len(items)
        }

    elif args.command == "keyword":
        items = query_papers_by_keyword(args.table, args.param1, args.limit)
        payload = {
            "query_type": "papers_by_keyword",
            "parameters": {"keyword": args.param1, "limit": args.limit},
            "results": _to_float(items),
            "count": len(items)
        }

    else:
        print(f"[ERROR] Unknown command: {args.command}")
        return

    elapsed_ms = round((time.time() - start) * 1000, 2)
    payload["execution_time_ms"] = elapsed_ms

    print(json.dumps(payload, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()