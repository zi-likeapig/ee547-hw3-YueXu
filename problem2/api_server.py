import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs, unquote

import boto3
from boto3.dynamodb.conditions import Key
from decimal import Decimal

DDB = None         # boto3 DynamoDB resource
TABLE_NAME = None  # table name string


def _to_float(o):
    if isinstance(o, list):
        return [_to_float(x) for x in o]
    if isinstance(o, dict):
        return {k: _to_float(v) for k, v in o.items()}
    if isinstance(o, Decimal):
        return float(o)
    return o

def _project_item(item):
    """Return only fields required by the spec examples."""
    if not item:
        return None
    return {
        "arxiv_id": item.get("arxiv_id"),
        "title": item.get("title"),
        "authors": item.get("authors", []),
        "published": item.get("published"),
        "categories": item.get("categories", []),
    }

def _json_bytes(payload):
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")

def _bad_request(handler, message):
    payload = {"error": "bad_request", "message": message}
    handler._send_json(400, payload)

def _not_found(handler, message="not found"):
    payload = {"error": "not_found", "message": message}
    handler._send_json(404, payload)

def _server_error(handler, message):
    payload = {"error": "server_error", "message": message}
    handler._send_json(500, payload)


def q_recent(category, limit=20):
    table = DDB.Table(TABLE_NAME)
    resp = table.query(
        KeyConditionExpression=Key("PK").eq(f"CATEGORY#{category}"),
        ScanIndexForward=False,
        Limit=limit,
    )
    return resp.get("Items", [])

def q_author(author_name):
    table = DDB.Table(TABLE_NAME)
    resp = table.query(
        IndexName="AuthorIndex",
        KeyConditionExpression=Key("GSI1PK").eq(f"AUTHOR#{author_name}"),
    )
    return resp.get("Items", [])

def q_get_by_id(arxiv_id):
    table = DDB.Table(TABLE_NAME)
    resp = table.query(
        IndexName="PaperIdIndex",
        KeyConditionExpression=Key("GSI2PK").eq(f"PAPER#{arxiv_id}"),
    )
    items = resp.get("Items", [])
    return items[0] if items else None

def q_daterange(category, start_date, end_date):
    table = DDB.Table(TABLE_NAME)
    resp = table.query(
        KeyConditionExpression=(
            Key("PK").eq(f"CATEGORY#{category}")
            & Key("SK").between(f"{start_date}#", f"{end_date}#zzzzzzz")
        )
    )
    return resp.get("Items", [])

def q_keyword(keyword, limit=20):
    table = DDB.Table(TABLE_NAME)
    resp = table.query(
        IndexName="KeywordIndex",
        KeyConditionExpression=Key("GSI3PK").eq(f"KEYWORD#{keyword.lower()}"),
        ScanIndexForward=False,
        Limit=limit,
    )
    return resp.get("Items", [])


class Handler(BaseHTTPRequestHandler):
    # log to stdout (assignment asks to log to stdout)
    def log_message(self, fmt, *args):
        sys.stdout.write("%s - - [%s] %s\n" %
                         (self.address_string(), self.log_date_time_string(), fmt % args))
        sys.stdout.flush()

    def _send_json(self, status_code, payload):
        body = _json_bytes(_to_float(payload))
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        try:
            url = urlparse(self.path)
            path = url.path
            qs = parse_qs(url.query)

            # /papers/recent?category=cs.LG&limit=5
            if path == "/papers/recent":
                category = qs.get("category", [None])[0]
                if not category:
                    return _bad_request(self, "missing 'category'")
                try:
                    limit = int(qs.get("limit", ["20"])[0])
                except ValueError:
                    return _bad_request(self, "invalid 'limit'")
                items = q_recent(category, limit)
                papers = [_project_item(x) for x in items]
                return self._send_json(200, {"category": category, "papers": papers, "count": len(papers)})

            # /papers/author/{author_name}
            if path.startswith("/papers/author/"):
                author_name = unquote(path.split("/papers/author/", 1)[1])
                if not author_name:
                    return _bad_request(self, "missing author_name")
                items = q_author(author_name)
                papers = [_project_item(x) for x in items]
                return self._send_json(200, {"author": author_name, "papers": papers, "count": len(papers)})

            # /papers/search?category=cs.LG&start=YYYY-MM-DD&end=YYYY-MM-DD
            if path == "/papers/search":
                category = qs.get("category", [None])[0]
                start = qs.get("start", [None])[0]
                end = qs.get("end", [None])[0]
                if not (category and start and end):
                    return _bad_request(self, "need 'category', 'start', 'end'")
                items = q_daterange(category, start, end)
                papers = [_project_item(x) for x in items]
                return self._send_json(200, {"category": category, "start": start, "end": end,
                                             "papers": papers, "count": len(papers)})

            # /papers/keyword/{keyword}?limit=20
            if path.startswith("/papers/keyword/"):
                keyword = unquote(path.split("/papers/keyword/", 1)[1])
                if not keyword:
                    return _bad_request(self, "missing keyword")
                try:
                    limit = int(qs.get("limit", ["20"])[0])
                except ValueError:
                    return _bad_request(self, "invalid 'limit'")
                items = q_keyword(keyword, limit)
                papers = [_project_item(x) for x in items]
                return self._send_json(200, {"keyword": keyword, "papers": papers, "count": len(papers)})
            
            # /papers/{arxiv_id}
            if path.startswith("/papers/") and path.count("/") == 2 and not path.startswith("/papers/author/") and not path.startswith("/papers/keyword/"):
                arxiv_id = unquote(path.split("/papers/", 1)[1])
                if not arxiv_id:
                    return _bad_request(self, "missing arxiv_id")
                item = q_get_by_id(arxiv_id)
                if not item:
                    return _not_found(self, f"paper {arxiv_id} not found")
                return self._send_json(200, _project_item(item))

            # not matched
            return _not_found(self, "endpoint not found")

        except Exception as e:
            # unexpected error
            return _server_error(self, str(e))


def main():
    parser = argparse.ArgumentParser(description="EE547 HW3 Problem 2 API Server (http.server)")
    parser.add_argument("port", nargs="?", type=int, default=8080, help="Port to listen on (default 8080)")
    parser.add_argument("--table", required=True, help="DynamoDB table name, e.g., arxiv-papers")
    parser.add_argument("--region", default=None, help="AWS region, e.g., us-west-2")
    args = parser.parse_args()

    global DDB, TABLE_NAME
    TABLE_NAME = args.table
    session = boto3.Session(region_name=args.region) if args.region else boto3.Session()
    DDB = session.resource("dynamodb")

    server = HTTPServer(("0.0.0.0", args.port), Handler)
    print(f"[INFO] API server started on 0.0.0.0:{args.port} (table={TABLE_NAME}, region={args.region or '(default)'})")
    print("[INFO] Endpoints:")
    print("  GET /papers/recent?category={category}&limit={limit}")
    print("  GET /papers/author/{author_name}")
    print("  GET /papers/{arxiv_id}")
    print("  GET /papers/search?category={category}&start={date}&end={date}")
    print("  GET /papers/keyword/{keyword}?limit={limit}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[INFO] Shutting down.")
        server.server_close()


if __name__ == "__main__":
    main()
