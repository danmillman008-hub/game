"""Single-user, local state. Each learner gets a separate directory."""

from pathlib import Path
from datetime import datetime, timezone, date
from zoneinfo import ZoneInfo
import json, sqlite3, os, re
from contextlib import contextmanager
from typing import Annotated
import jdatetime
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

TEHRAN = ZoneInfo("Asia/Tehran")


def now():
    return datetime.now(timezone.utc)


def today():
    return now().astimezone(TEHRAN).date()


def iso(s):
    s = norm(s).replace("/", "-")
    a, b, c = map(int, s.split("-"))
    return (
        jdatetime.date(a, b, c).togregorian() if a < 1700 else date(a, b, c)
    ).isoformat()


def shamsi(s):
    return str(jdatetime.date.fromgregorian(date=date.fromisoformat(s)))


def norm(s):
    s = s.translate(
        str.maketrans(
            "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩يكیۀةؤئأإآ",
            "01234567890123456789یکیههوی ااا".replace(" ", ""),
        )
    )
    return " ".join(re.sub(r"[ـً-ْ]", "", s.replace("\u200c", " ")).casefold().split())


def dump(x):
    return json.dumps(x, ensure_ascii=False)


def home():
    p = Path(os.getenv("KONKOOR_HOME", Path.home() / ".konkoor")).resolve()
    p.mkdir(parents=True, exist_ok=True, mode=0o700)
    return p


SCHEMA = """
CREATE TABLE IF NOT EXISTS books(id TEXT PRIMARY KEY,title TEXT,path TEXT,n INTEGER);
CREATE TABLE IF NOT EXISTS pages(book TEXT,p INTEGER,method TEXT,quality REAL,body TEXT,error TEXT,PRIMARY KEY(book,p));
CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(body);
CREATE TABLE IF NOT EXISTS topics(id TEXT PRIMARY KEY,data TEXT);
CREATE TABLE IF NOT EXISTS items(id TEXT PRIMARY KEY,topic TEXT,d INTEGER,data TEXT,signature TEXT UNIQUE);
CREATE INDEX IF NOT EXISTS bank ON items(topic,d,id);
CREATE TABLE IF NOT EXISTS exams(name TEXT PRIMARY KEY,day TEXT,data TEXT);
CREATE TABLE IF NOT EXISTS skills(topic TEXT PRIMARY KEY,m REAL,n INTEGER,step INTEGER);
CREATE TABLE IF NOT EXISTS reviews(q TEXT PRIMARY KEY,card TEXT,due REAL);
CREATE INDEX IF NOT EXISTS due ON reviews(due,q);
CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY,mode TEXT,start REAL,deadline REAL,closed INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS turns(id INTEGER PRIMARY KEY,s TEXT,q TEXT,pred REAL,hint INTEGER DEFAULT 0,choice INTEGER,
 confidence INTEGER,secs INTEGER,reason TEXT,error TEXT,stamp REAL,xp INTEGER,UNIQUE(s,q));
CREATE INDEX IF NOT EXISTS turns_q ON turns(q,stamp);
CREATE INDEX IF NOT EXISTS turns_stamp ON turns(stamp);
CREATE TABLE IF NOT EXISTS checks(topic TEXT PRIMARY KEY,passed INTEGER,tries INTEGER,stamp REAL);
CREATE TABLE IF NOT EXISTS preferences(name TEXT PRIMARY KEY,value TEXT);
CREATE TABLE IF NOT EXISTS drafts(book TEXT,p INTEGER,kind TEXT,body TEXT, PRIMARY KEY(book,p,kind));
CREATE TABLE IF NOT EXISTS cycles(id TEXT PRIMARY KEY,topic TEXT,path TEXT,stage TEXT,
 session TEXT,data TEXT,created REAL,updated REAL);
"""


@contextmanager
def db(write=False):
    con = sqlite3.connect(home() / "study.sqlite", timeout=30)
    con.row_factory = sqlite3.Row
    try:
        if con.execute("pragma user_version").fetchone()[0] < 3:
            con.execute("pragma journal_mode=WAL")
            # All statements are idempotent; this also adds cycles to a v2 DB.
            con.executescript(SCHEMA + "PRAGMA user_version=3;")
        if write:
            con.execute("BEGIN IMMEDIATE")
        yield con
        con.commit()
    finally:
        con.close()


Id = Annotated[str, StringConstraints(pattern=r"^[\w.-]{1,96}$")]
Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)
]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Topic(Model):
    maze_stages: list[Annotated[int, Field(ge=1, le=19)]] = []
    id: Id
    subject: Text
    chapter: Text
    title: Text
    requires: list[Id] = []
    steps: list[Text] = Field(min_length=1, max_length=20)
    source: Text
    keywords: list[Text] = []


class Question(Model):
    id: Id
    topic: Id
    difficulty: int = Field(ge=1, le=5)
    stem: Text
    options: list[Text] = Field(min_length=4, max_length=4)
    answer: int = Field(ge=1, le=4)
    explanation: Text
    hint: Text
    source: Text
    key_source: Text
    # Extraction always sets both to False. Publishing requires an explicit,
    # per-item human attestation; Pack.reviewed alone cannot approve a draft.
    reviewed: bool = False
    key_verified: bool = False
    asset: (
        Annotated[str, StringConstraints(pattern=r"^(?:c11|b12)-[0-9]{3}\.webp$")]
        | None
    ) = None
    sha256: str | None = None
    target_seconds: int = Field(default=90, ge=5, le=1800)

    @model_validator(mode="after")
    def distinct(self):
        if self.asset:
            import hashlib

            path = Path(__file__).with_name("cards") / self.asset
            if (
                not path.is_file()
                or hashlib.sha256(path.read_bytes()).hexdigest() != self.sha256
            ):
                raise ValueError("تصویر سؤال موجود نیست یا تغییر کرده است")
        if len(set(self.options)) != 4:
            raise ValueError("گزینه تکراری است")
        return self


class Exam(Model):
    name: Text
    date: str
    weights: dict[Id, Annotated[float, Field(gt=0, le=1000)]] = Field(min_length=1)
    source: Text


class Pack(Model):
    topics: list[Topic] = []
    questions: list[Question] = []
    exams: list[Exam] = []
    reviewed: bool = False


def read(c, table):
    return {r[0]: json.loads(r[1]) for r in c.execute("select id,data from " + table)}


def publish(pack):
    if not pack.reviewed:
        raise ValueError("ابتدا منبع، کلید و سرفصل‌ها را بررسی و reviewed را فعال کن")
    unverified = [
        q.id for q in pack.questions if not q.reviewed or not q.key_verified
    ]
    if unverified:
        raise ValueError(
            "تست بدون تأیید جداگانهٔ متن و کلید قابل انتشار نیست: "
            + ", ".join(unverified[:5])
        )
    import hashlib

    with db(True) as c:
        for t in pack.topics:
            old = c.execute("select data from topics where id=?", (t.id,)).fetchone()
            if old and json.loads(old[0]) != t.model_dump():
                raise ValueError("شناسه مبحث قبلاً استفاده شده " + t.id)
            c.execute(
                "insert or ignore into topics values(?,?)", (t.id, t.model_dump_json())
            )
        graph = read(c, "topics")
        done = set()

        def visit(i, stack):
            if i in stack:
                raise ValueError("چرخهٔ پیش‌نیاز " + i)
            if i not in graph:
                raise ValueError("مبحث تعریف نشده " + i)
            if i not in done:
                for k in graph[i]["requires"]:
                    visit(k, stack | {i})
                done.add(i)

        for i in graph:
            visit(i, set())
        for q in pack.questions:
            visit(q.topic, set())
            sig = hashlib.sha256(
                dump([s.strip() for s in [q.stem, *q.options]]).encode()
            ).hexdigest()
            r = c.execute(
                "select data from items where id=? or signature=?", (q.id, sig)
            ).fetchone()
            if r:
                if Question.model_validate_json(r[0]) != q:
                    raise ValueError("تست تکراری یا تعارض در کلید " + q.id)
            else:
                c.execute(
                    "insert into items values(?,?,?,?,?)",
                    (q.id, q.topic, q.difficulty, q.model_dump_json(), sig),
                )
        for e in pack.exams:
            for k in e.weights:
                visit(k, set())
            c.execute(
                "insert or replace into exams values(?,?,?)",
                (e.name, iso(e.date), e.model_dump_json()),
            )
    return {
        "topics": len(pack.topics),
        "questions": len(pack.questions),
        "exams": len(pack.exams),
    }
