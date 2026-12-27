"""SQLite-backed Git orchestration with an optional Ollama planner."""
from __future__ import annotations
import json, os, re, sqlite3, subprocess, uuid, urllib.request
from pathlib import Path
from typing import Any

READ_ACTIONS = {"status", "diff", "log", "branches", "sqlite_tables", "sqlite_schema", "sqlite_select"}
WRITE_ACTIONS = {"create_branch", "stage", "commit"}
ACTIONS = READ_ACTIONS | WRITE_ACTIONS
BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,119}$")

class OrchestrationError(RuntimeError):
    """Raised for invalid plans, policy violations, or failed Git operations."""

def _git(repo: Path, *args: str, timeout: int = 30) -> str:
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                       text=True, timeout=timeout, check=False,
                       env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    if p.returncode:
        raise OrchestrationError((p.stderr or p.stdout).strip() or f"git exited {p.returncode}")
    return p.stdout.strip()

def _root(path: str | Path) -> Path:
    root = Path(_git(Path(path).expanduser().resolve(), "rev-parse", "--show-toplevel")).resolve()
    if not root.is_dir():
        raise OrchestrationError("Git repository root is not a directory")
    return root

class SQLiteGitOrchestrator:
    """Persist plans and audit data in SQLite; never execute model-supplied shell."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path).expanduser()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._migrate()

    def _connect(self):
        c = sqlite3.connect(self.db_path, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA busy_timeout=30000")
        return c

    def _migrate(self):
        with self._connect() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript("""
            CREATE TABLE IF NOT EXISTS orchestration_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS repositories(
              id TEXT PRIMARY KEY,path TEXT NOT NULL UNIQUE,name TEXT NOT NULL,
              registered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS runs(
              id TEXT PRIMARY KEY,repo_id TEXT NOT NULL,request TEXT NOT NULL,planner TEXT NOT NULL,
              state TEXT NOT NULL,plan_json TEXT NOT NULL,
              created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,approved_at TEXT,finished_at TEXT,
              FOREIGN KEY(repo_id) REFERENCES repositories(id));
            CREATE TABLE IF NOT EXISTS tasks(
              id TEXT PRIMARY KEY,run_id TEXT NOT NULL,seq INTEGER NOT NULL,action TEXT NOT NULL,
              args_json TEXT NOT NULL,state TEXT NOT NULL,approval_required INTEGER NOT NULL,
              result_json TEXT NOT NULL DEFAULT '{}',error TEXT,UNIQUE(run_id,seq),
              FOREIGN KEY(run_id) REFERENCES runs(id) ON DELETE CASCADE);
            CREATE TABLE IF NOT EXISTS audit_events(
              id INTEGER PRIMARY KEY AUTOINCREMENT,run_id TEXT,task_id TEXT,event TEXT NOT NULL,
              detail_json TEXT NOT NULL,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            """)
            c.execute("INSERT OR IGNORE INTO orchestration_meta VALUES('schema_version','1')")

    def register_repo(self, path: str | Path) -> dict[str,str]:
        root = _root(path)
        rid = str(uuid.uuid5(uuid.NAMESPACE_URL, str(root)))
        with self._connect() as c:
            c.execute("""INSERT INTO repositories(id,path,name) VALUES(?,?,?)
              ON CONFLICT(path) DO UPDATE SET name=excluded.name""",(rid,str(root),root.name))
        return {"id":rid,"path":str(root),"name":root.name}

    def inspect_repo(self, path: str | Path) -> dict[str,str]:
        root = _root(path); self.register_repo(root)
        return {"path":str(root),"branch":_git(root,"branch","--show-current"),
          "head":_git(root,"rev-parse","HEAD"),"status":_git(root,"status","--short","--branch"),
          "diff_stat":_git(root,"diff","--stat"),"recent_commits":_git(root,"log","-5","--oneline"),
          "branches":_git(root,"branch","--list")}

    @staticmethod
    def _ollama_plan(request: str, model: str, url: str) -> list[dict[str,Any]]:
        schema={"type":"object","properties":{"actions":{"type":"array","items":{
          "type":"object","properties":{"action":{"type":"string","enum":sorted(ACTIONS)},
          "args":{"type":"object"}},"required":["action","args"],"additionalProperties":False}}},
          "required":["actions"],"additionalProperties":False}
        system=("You are SIFO's Git planning model. Return only a JSON object matching the schema. "
          "Allowed typed actions: status, diff, log, branches, sqlite_tables, sqlite_schema, sqlite_select, create_branch, stage, commit. SQLite actions are read-only; sqlite_tables/sqlite_schema/sqlite_select require an explicit database path. sqlite_select accepts one SELECT or WITH query only. "
          "Never emit shell commands, arbitrary SQL, scripts, or destructive operations. "
          "Use exact repository-relative paths for stage. create_branch needs args.name; "
          "stage needs args.paths; commit needs args.message. Prefer read-only actions. "
          "If the request is ambiguous, underspecified, or unsafe, return {\"actions\":[]} and let SIFO request clarification.")
        body=json.dumps({"model":model,"stream":False,"format":schema,
          "messages":[{"role":"system","content":system},{"role":"user","content":request}],
          "options":{"temperature":0}}).encode()
        if "://" not in url:
            url = "http://" + url
        req=urllib.request.Request(url.rstrip("/")+"/api/chat",data=body,
          headers={"Content-Type":"application/json"})
        try:
            with urllib.request.urlopen(req,timeout=90) as r: payload=json.loads(r.read().decode())
            return json.loads(payload["message"]["content"])["actions"]
        except Exception as exc: raise OrchestrationError(f"Ollama planner failed: {exc}") from exc

    @staticmethod
    def _validate(item: Any) -> dict[str,Any]:
        if not isinstance(item,dict) or set(item)!={"action","args"}:
            raise OrchestrationError("Plan item must contain only action and args")
        action,args=item["action"],item["args"]
        if action not in ACTIONS or not isinstance(args,dict):
            raise OrchestrationError("Unsupported action or invalid arguments")
        if action in {"status","diff","log","branches"} and args: raise OrchestrationError(f"{action} takes no arguments")
        if action=="create_branch":
            name=args.get("name")
            if set(args)!={"name"} or not isinstance(name,str) or not BRANCH_RE.fullmatch(name) or ".." in name or "//" in name or name.endswith("/"):
                raise OrchestrationError("Invalid branch name")
        if action=="stage":
            paths=args.get("paths")
            if set(args)!={"paths"} or not isinstance(paths,list) or not 1<=len(paths)<=100:
                raise OrchestrationError("stage requires 1..100 paths")
            for path in paths:
                p=Path(path) if isinstance(path,str) else None
                if p is None or not path or p.is_absolute() or ".." in p.parts or path.startswith(("-",":")) or any(ch in path for ch in "*?[]"):
                    raise OrchestrationError(f"Unsafe repository path: {path}")
        if action=="sqlite_tables":
            db=args.get("database")
            if set(args)!={"database"} or not isinstance(db,str) or not db.strip():
                raise OrchestrationError("sqlite_tables requires an explicit database path")
        if action=="sqlite_schema":
            db,table=args.get("database"),args.get("table")
            if set(args)!={"database","table"} or not isinstance(db,str) or not db.strip() or not isinstance(table,str) or not table:
                raise OrchestrationError("sqlite_schema requires database and table")
        if action=="sqlite_select":
            db,query=args.get("database"),args.get("query")
            if set(args)!={"database","query"} or not isinstance(db,str) or not db.strip() or not isinstance(query,str) or not query.strip():
                raise OrchestrationError("sqlite_select requires database and query")
            q=query.strip().rstrip(";").lstrip()
            if ";" in q or not re.match(r"^(SELECT|WITH)\b",q,re.IGNORECASE) or len(q)>4000:
                raise OrchestrationError("Only one SELECT/CTE query up to 4000 characters is allowed")
        if action=="commit":
            msg=args.get("message")
            if set(args)!={"message"} or not isinstance(msg,str) or not msg.strip() or len(msg)>500:
                raise OrchestrationError("commit requires a message of 1..500 characters")
        return {"action":action,"args":args,"approval_required":action in WRITE_ACTIONS}

    def plan(self, repo_path: str | Path, request: str, *, model: str | None=None,
             ollama_url: str="http://127.0.0.1:11434") -> dict[str,Any]:
        if not request.strip(): raise ValueError("request cannot be empty")
        repo=self.register_repo(repo_path)
        if model: raw=self._ollama_plan(request,model,ollama_url); planner=model
        else:
            q=request.casefold(); planner="deterministic"
            if any(w in q for w in ("status","cek","periksa","kondisi")): raw=[{"action":"status","args":{}}]
            elif "diff" in q or "perubahan" in q: raw=[{"action":"diff","args":{}}]
            elif "branch" in q or "cabang" in q: raw=[{"action":"branches","args":{}}]
            elif "log" in q or "riwayat" in q: raw=[{"action":"log","args":{}}]
            else: raise OrchestrationError("No deterministic intent matched; supply --model for Ollama planning")
        if not isinstance(raw,list) or len(raw)>20: raise OrchestrationError("Planner must return an array of at most 20 actions")
        actions=[self._validate(x) for x in raw]
        for action in actions:
            if action["action"].startswith("sqlite_"):
                requested_db=action["args"]["database"]
                if requested_db not in request:
                    raise OrchestrationError("SQLite database path must be explicitly included in the user's request")
        rid=str(uuid.uuid4())
        run_state = "planned" if actions else "needs_clarification"
        with self._connect() as c:
            c.execute("INSERT INTO runs(id,repo_id,request,planner,state,plan_json) VALUES(?,?,?,?,?,?)",
              (rid,repo["id"],request,planner,run_state,json.dumps(actions,sort_keys=True)))
            for i,a in enumerate(actions,1):
                c.execute("""INSERT INTO tasks(id,run_id,seq,action,args_json,state,approval_required)
                  VALUES(?,?,?,?,?,'pending',?)""",
                  (str(uuid.uuid4()),rid,i,a["action"],json.dumps(a["args"],sort_keys=True),int(a["approval_required"])))
            self._event(c,rid,None,"plan_created",{"repository":repo["path"],"actions":actions})
        return {"run_id":rid,"repository":repo["path"],"planner":planner,"state":run_state,
          "actions":actions,"approval_required":any(a["approval_required"] for a in actions)}

    @staticmethod
    def _event(c,run_id,task_id,event,detail):
        c.execute("INSERT INTO audit_events(run_id,task_id,event,detail_json) VALUES(?,?,?,?)",
          (run_id,task_id,event,json.dumps(detail,sort_keys=True)))

    @staticmethod
    def _sqlite_read(action: str, args: dict[str,Any]) -> dict[str,Any]:
        db=Path(args["database"]).expanduser().resolve()
        if not db.is_file(): raise OrchestrationError(f"SQLite database not found: {db}")
        conn=sqlite3.connect(db.as_uri()+"?mode=ro",uri=True,timeout=10)
        conn.row_factory=sqlite3.Row
        conn.execute("PRAGMA query_only=ON")
        for limit_name,limit_value in (
            ("SQLITE_LIMIT_LENGTH",1_000_000),("SQLITE_LIMIT_SQL_LENGTH",4000),
            ("SQLITE_LIMIT_COLUMN",64),("SQLITE_LIMIT_COMPOUND_SELECT",10),
        ):
            limit=getattr(sqlite3,limit_name,None)
            if limit is not None: conn.setlimit(limit,limit_value)
        progress=[0]
        def progress_guard():
            progress[0]+=1
            return 1 if progress[0]>100 else 0
        conn.set_progress_handler(progress_guard,1000)
        allowed={sqlite3.SQLITE_SELECT,sqlite3.SQLITE_READ,sqlite3.SQLITE_FUNCTION,sqlite3.SQLITE_RECURSIVE}
        conn.set_authorizer(lambda code,*_args: sqlite3.SQLITE_OK if code in allowed else sqlite3.SQLITE_DENY)
        try:
            if action=="sqlite_tables":
                cursor=conn.execute("SELECT name,type FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY name")
            elif action=="sqlite_schema":
                cursor=conn.execute("SELECT type,name,sql FROM sqlite_master WHERE name=? ORDER BY type",(args["table"],))
            else:
                cursor=conn.execute(args["query"].strip().rstrip(";"))
            result=[]; size=0; truncated=False
            for row in cursor:
                item={key:(value.hex() if isinstance(value,bytes) else value) for key,value in dict(row).items()}
                encoded=json.dumps(item,ensure_ascii=False,default=str)
                encoded_size=len(encoded.encode("utf-8"))
                if len(result)>=200 or size+encoded_size>900_000:
                    truncated=True
                    break
                result.append(item); size+=encoded_size
            return {"database":str(db),"rows":result,"row_count":len(result),"truncated":truncated}
        except sqlite3.Error as exc:
            raise OrchestrationError(f"Read-only SQLite query rejected: {exc}") from exc
        finally:
            conn.close()

    def _execute(self, repo: Path, action: str, args: dict[str,Any]) -> dict[str,Any]:
        if action in {"sqlite_tables","sqlite_schema","sqlite_select"}:
            return self._sqlite_read(action,args)
        if action=="status": return {"status":_git(repo,"status","--short","--branch")}
        if action=="diff": return {"diff":_git(repo,"diff","--")}
        if action=="log": return {"log":_git(repo,"log","-10","--format=%h %s")}
        if action=="branches": return {"branches":_git(repo,"branch","--list")}
        if action=="create_branch":
            _git(repo,"switch","-c",args["name"]); return {"created_branch":args["name"]}
        if action=="stage":
            for relative in args["paths"]:
                target=(repo/relative).resolve()
                if target!=repo and repo not in target.parents: raise OrchestrationError("Stage path escapes repository")
                if not target.exists(): raise OrchestrationError(f"Path does not exist: {relative}")
            _git(repo,"add","--",*args["paths"]); return {"staged_paths":args["paths"]}
        if action=="commit":
            p=subprocess.run(["git","-C",str(repo),"diff","--cached","--quiet"],capture_output=True,check=False)
            if p.returncode==0: raise OrchestrationError("No staged changes; commit refused")
            if p.returncode!=1: raise OrchestrationError("Cannot inspect staged changes")
            _git(repo,"commit","-m",args["message"],timeout=60)
            return {"commit":_git(repo,"rev-parse","HEAD")}
        raise OrchestrationError(f"Action not implemented: {action}")

    def approve_and_execute(self, run_id: str) -> dict[str,Any]:
        with self._connect() as c:
            run=c.execute("""SELECT r.*,p.path FROM runs r JOIN repositories p ON p.id=r.repo_id
              WHERE r.id=?""",(run_id,)).fetchone()
            if run is None: raise OrchestrationError(f"Unknown run: {run_id}")
            if run["state"]!="planned": raise OrchestrationError(f"Run is {run['state']}, not awaiting approval")
            tasks=c.execute("SELECT * FROM tasks WHERE run_id=? ORDER BY seq",(run_id,)).fetchall()
            if any(t["state"]!="pending" for t in tasks): raise OrchestrationError("Run has non-pending tasks")
            c.execute("UPDATE runs SET state='approved',approved_at=CURRENT_TIMESTAMP WHERE id=?",(run_id,))
            self._event(c,run_id,None,"run_approved",{"approval":"explicit CLI invocation"})
        repo=_root(run["path"]); results=[]
        for t in tasks:
            action=t["action"]; tid=t["id"]
            if action in WRITE_ACTIONS and not t["approval_required"]:
                raise OrchestrationError("Policy mismatch: unapproved write task")
            try:
                result=self._execute(repo,action,json.loads(t["args_json"]))
                with self._connect() as c:
                    c.execute("UPDATE tasks SET state='succeeded',result_json=? WHERE id=?",
                      (json.dumps(result,sort_keys=True),tid))
                    self._event(c,run_id,tid,"task_succeeded",result)
                results.append({"action":action,"state":"succeeded","result":result})
            except Exception as exc:
                with self._connect() as c:
                    c.execute("UPDATE tasks SET state='failed',error=? WHERE id=?",(str(exc),tid))
                    c.execute("UPDATE runs SET state='failed',finished_at=CURRENT_TIMESTAMP WHERE id=?",(run_id,))
                    self._event(c,run_id,tid,"task_failed",{"error":str(exc)})
                raise OrchestrationError(f"{action} failed in run {run_id}: {exc}") from exc
        with self._connect() as c:
            c.execute("UPDATE runs SET state='succeeded',finished_at=CURRENT_TIMESTAMP WHERE id=?",(run_id,))
            self._event(c,run_id,None,"run_succeeded",{"tasks":len(results)})
        return {"run_id":run_id,"state":"succeeded","results":results}

    def run_info(self, run_id: str) -> dict[str,Any]:
        with self._connect() as c:
            run=c.execute("SELECT * FROM runs WHERE id=?",(run_id,)).fetchone()
            if run is None: raise OrchestrationError(f"Unknown run: {run_id}")
            tasks=c.execute("SELECT seq,action,args_json,state,approval_required,result_json,error FROM tasks WHERE run_id=? ORDER BY seq",(run_id,)).fetchall()
        return {"run_id":run_id,"state":run["state"],"request":run["request"],"planner":run["planner"],
          "plan":json.loads(run["plan_json"]),
          "tasks":[{**dict(t),"args":json.loads(t["args_json"]),"result":json.loads(t["result_json"])} for t in tasks]}
