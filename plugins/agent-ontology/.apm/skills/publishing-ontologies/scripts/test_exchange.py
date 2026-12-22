"""Offline regression tests and opt-in disposable service contracts."""

import copy
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exchange as ex
import exchange_store as store

EXAMPLE = Path(__file__).resolve().parents[2] / "building-ontologies/assets/examples/forms-signature-trace"


@pytest.fixture
def sample(tmp_path):
    area = tmp_path / "area"
    shutil.copytree(EXAMPLE, area)
    policy = json.loads((area / "publication.json").read_text())
    sources = area / "sources.yaml"
    sources.write_text(
        sources.read_text()
        + "\n  - {id: PRIVATE-ID, title: SENTINEL, locator: /private/path, revision: v1, kind: procedure, export_classification: restricted}\n"
    )
    doc = yaml.safe_load((area / "ontology.yaml").read_text())
    guards = doc["kinetic"]["guards"]
    guards.append(dict(guards[0], id="Required", kind="invariant"))
    policy["terms"].append(dict(policy["terms"][-1], id="Required"))
    (area / "ontology.yaml").write_text(yaml.safe_dump(doc))
    return area, policy, tmp_path / "out"


def evidence(area, p):
    path = area / "assertions.json"
    doc = json.loads(path.read_text())
    a, _, b = doc["assertions"][:3]
    a.update(confidence=0.8, status="disputed")
    a["evidence_refs"].extend(b["evidence_refs"])
    path.write_text(json.dumps(doc))
    p.update(
        profile="evidence",
        classification="internal",
        claims=[
            {"id": x["id"], "review": "approved", "classification": "internal"}
            for x in (a, b)
        ],
    )


def test_snapshot(sample):
    a, p, o = sample
    checksum = ex.build(a, p, o)
    db = sqlite3.connect(o / "snapshot.db")
    assert store.lookup(db, "alias", "FORM") == [("FormSubmission",), ("FormVersion",)]
    assert store.lookup(db, "neighbors", "FormVersion") == [
        ("FormSubmission", "uses_version", "FormVersion")
    ]
    p["terms"].reverse()
    assert ex.build(a, p, o.parent / "repeat") == checksum
    p["terms"].append(p["terms"][0])
    with pytest.raises(ValueError):
        ex.build(a, p, o.parent / "bad")
    assert not (o.parent / "bad").exists()
    assert ex.digest(ex.release(o)) == checksum
    db.close()


def test_privacy(sample):
    a, p, o = sample
    sources = a / "sources.yaml"
    sources.write_text(sources.read_text().replace("restricted", "unknown"))
    result = subprocess.run(
        [ex.sys.executable, ex.__file__, "build", a, a / "publication.json", o],
        capture_output=True,
        check=False,
    )
    assert result.returncode and not o.exists()
    assert b"SENTINEL" not in result.stderr and b"PRIVATE-ID" not in result.stderr
    sources.write_text(sources.read_text().replace("unknown", "restricted"))
    evidence(a, p)
    p["classification"] = "public"
    with pytest.raises(ValueError):
        ex.build(a, p, o)


def test_graph(sample):
    rdf = pytest.importorskip("rdflib")
    pytest.importorskip("pyshacl")
    import exchange_rdf
    from rdflib.compare import isomorphic

    a, p, o = sample
    ex.build(a, p, o, True)
    for file in o.iterdir():
        for token in (
            b"SENTINEL",
            b"PRIVATE-ID",
            b"/private/path",
            b"SRC-PROC",
            b"docs/procedures",
        ):
            assert token not in file.read_bytes()
    g = rdf.Graph().parse(o / "ontology.ttl")
    assert isomorphic(g, rdf.Graph().parse(o / "ontology.jsonld", format="json-ld"))
    base = "https://example.org/vocab/forms-signature-trace/term/"
    assert (rdf.URIRef(base + "FormVersion"), rdf.RDF.type, rdf.OWL.Class) in g
    assert (
        rdf.URIRef(base + "FormVersion/concept"),
        rdf.SKOS.prefLabel,
        rdf.Literal("Version du formulaire", lang="fr"),
    ) in g
    assert (
        "G-SIGNATURE-REQUIRED"
        in json.loads((o / "fidelity.json").read_text())["unsupported"]
    )
    data = a / "check.ttl"
    data.write_text(f"<urn:test> a <{base}FormSubmission> .")
    assert exchange_rdf.check(o, data)["violations"] == [
        ("urn:test", base + "FormSubmission.signature_present")
    ]
    data.write_text(
        data.read_text()
        + f"\n<urn:test> <{base}FormSubmission.signature_present> true ."
    )
    assert exchange_rdf.check(o, data)["conforms"]
    p["terms"].reverse()
    ex.build(a, p, a / "repeat", True)
    assert (o / "manifest.json").read_bytes() == (
        a / "repeat/manifest.json"
    ).read_bytes()
    with pytest.raises(ValueError):
        ex.build(a, p, a / "strict", True, True)
    assert not (a / "strict").exists()


def test_claims(sample):
    rdf = pytest.importorskip("rdflib")
    a, p, o = sample
    evidence(a, p)
    ex.build(a, p, o, True)
    m = ex.release(o)
    db = sqlite3.connect(o / "snapshot.db")
    rows = store.lookup(db, "evidence", "ASN-V1-POLICY")
    assert [r[3]["revision"] for r in rows] == ["v3", "2024.1"]
    assert rows[0][1]["confidence"] == 0.8 and rows[0][1]["status"] == "disputed"
    assert m["claims"]["ASN-V1-TRAINING"]["relationship"] == "contradicts"
    g = rdf.Graph().parse(o / "ontology.ttl")
    assert len(list(g.triples((None, rdf.PROV.wasDerivedFrom, None)))) == 3
    assert not any(str(pred).endswith("contradicts") for _, pred, _ in g)
    db.close()


def test_federation(sample):
    pytest.importorskip("rdflib")
    a, p, _o = sample
    old = ex.project(a, p)
    p["release"] = "2"
    p["terms"][0]["labels"]["en"] = "Revision"
    new = ex.project(a, p)
    assert ex.compare(old, new)["changed"] == ["FormVersion"]
    assert old["terms"]["FormVersion"]["iri"] == new["terms"]["FormVersion"]["iri"]
    file = a / "ontology-area.yaml"
    file.write_text(file.read_text().replace("forms-signature-trace", "second"))
    other = ex.project(a, p)
    x, y = new["base"], other["base"]
    row = {
        "source": [x, "FormVersion", ex.digest(new)],
        "target": [y, "FormVersion", ex.digest(other)],
        "review": "pending",
        "predicate": "closeMatch",
        "rationale": "Similar definitions",
    }
    reg = {
        "version": 1,
        "classification": "public",
        "dependencies": {x: [y], y: []},
        "mappings": [row],
    }

    def run():
        return ex.federation(reg, [new, other])

    assert not run()["turtle"]
    row["review"] = "approved"
    assert "closeMatch" in run()["turtle"] and "exactMatch" not in run()["turtle"]
    reg["mappings"].append(dict(row, predicate="exactMatch"))
    with pytest.raises(ValueError):
        run()
    reg["mappings"].pop()
    other["terms"]["FormVersion"]["deprecated"] = True
    assert run()["stale"] == [0]
    reg["dependencies"][y] = [x]
    with pytest.raises(ValueError):
        run()


@pytest.mark.skipif(
    not os.getenv("DISPOSABLE_POSTGRES"),
    reason="requires isolated ONTOLOGY_DSN and DISPOSABLE_POSTGRES",
)
def test_postgres(sample):
    psycopg = pytest.importorskip("psycopg")
    a, p, o = sample
    evidence(a, p)
    ex.build(a, p, o)
    m = ex.release(o)
    h = ex.digest(m)
    schema = store.postgres(m, h)
    assert schema == store.postgres(m, h)
    db = sqlite3.connect(o / "snapshot.db")
    for q in [
        ("alias", "form"),
        ("neighbors", "FormVersion"),
        ("evidence", "ASN-V1-POLICY"),
    ]:
        assert store.postgres(m, h, q) == store.lookup(db, *q)
    bad = copy.deepcopy(m)
    bad["terms"]["uses_version"]["to"] = "missing"
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        store.postgres(bad, ex.digest(bad))
    assert len(store.postgres(m, h, ("alias", "Form"))) == 2
    public = json.loads((a / "publication.json").read_text())
    manifest = a / "ontology-area.yaml"
    manifest.write_text(manifest.read_text().replace("forms-signature-trace", "other"))
    other = ex.project(a, public)
    shared = store.postgres(other, ex.digest(other))
    with psycopg.connect(os.environ["ONTOLOGY_DSN"]) as conn:
        conn.execute("CREATE ROLE isolated_reader")
        assert not conn.execute(
            "SELECT has_schema_privilege('isolated_reader',%s,'USAGE')", (schema,)
        ).fetchone()[0]
        name = psycopg.sql.Identifier(shared)
        conn.execute(
            psycopg.sql.SQL("GRANT USAGE ON SCHEMA {} TO isolated_reader").format(name)
        )
        conn.execute(
            psycopg.sql.SQL(
                "GRANT SELECT ON ALL TABLES IN SCHEMA {} TO isolated_reader"
            ).format(name)
        )
        conn.execute("SET LOCAL ROLE isolated_reader")
        assert (
            conn.execute(
                psycopg.sql.SQL("SELECT count(*) FROM {}.terms").format(name)
            ).fetchone()[0]
            == 6
        )
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                psycopg.sql.SQL("SELECT * FROM {}.claims").format(
                    psycopg.sql.Identifier(schema)
                )
            )
        conn.rollback()
    db.close()


@pytest.mark.skipif(
    not os.getenv("FUSEKI_JAR"), reason="set FUSEKI_JAR to a local standalone jar"
)
def test_fuseki(sample):
    pytest.importorskip("rdflib")
    a, p, o = sample
    evidence(a, p)
    ex.build(a, p, o, True)
    public = json.loads((a / "publication.json").read_text())
    left = ex.project(a, public)
    manifest = a / "ontology-area.yaml"
    manifest.write_text(manifest.read_text().replace("forms-signature-trace", "other"))
    right = ex.project(a, public)
    x, y = left["base"], right["base"]
    mapping = {
        "source": [x, "FormVersion", ex.digest(left)],
        "target": [y, "FormVersion", ex.digest(right)],
        "predicate": "closeMatch",
        "review": "approved",
        "rationale": "Shared definition",
    }
    approved = ex.federation(
        {
            "version": 1,
            "classification": "public",
            "dependencies": {x: [y], y: []},
            "mappings": [mapping],
        },
        [left, right],
    )
    merged = a / "test.ttl"
    merged.write_text((o / "ontology.ttl").read_text() + approved["turtle"])
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    proc = subprocess.Popen(
        [
            "java",
            "-jar",
            os.environ["FUSEKI_JAR"],
            "--localhost",
            f"--port={port}",
            f"--file={merged}",
            "/test",
        ],
        cwd=a,
    )
    try:

        def ask(q):
            url = f"http://127.0.0.1:{port}/test/query?" + urllib.parse.urlencode(
                {"query": q}
            )
            with urllib.request.urlopen(
                urllib.request.Request(
                    url, headers={"Accept": "application/sparql-results+json"}
                ),
                timeout=3,
            ) as r:
                return json.load(r)["results"]["bindings"]

        for _ in range(60):
            if proc.poll() is not None:
                pytest.fail("Fuseki stopped")
            try:
                rows = ask(
                    'SELECT ?c WHERE { ?c <http://www.w3.org/2004/02/skos/core#altLabel> "Form"@en }'
                )
                break
            except urllib.error.URLError:
                time.sleep(0.25)
        else:
            pytest.fail("server unavailable")
        assert {r["c"]["value"].split("/")[-2] for r in rows} == {
            "FormSubmission",
            "FormVersion",
        }
        matches = ask(
            "SELECT ?t WHERE { ?c <http://www.w3.org/2004/02/skos/core#closeMatch> ?t }"
        )
        assert matches == [
            {"t": {"type": "uri", "value": y + "term/FormVersion/concept"}}
        ]
        rows = ask(
            "SELECT ?v WHERE { ?c <http://www.w3.org/ns/prov#wasDerivedFrom>/<http://purl.org/dc/terms/hasVersion> ?v }"
        )
        assert sorted(r["v"]["value"] for r in rows) == ["2024.1", "2024.1", "v3"]
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_exchange_isolated_from_publication_and_version_drift(sample):
    area, policy, dest = sample
    (area / "outputs").mkdir()
    with pytest.raises(ValueError):
        ex.build(area, policy, area / "outputs" / "release")
    assert not list((area / "outputs").iterdir())
    ex.build(area, policy, dest)
    meta = dest / "manifest.json"
    value = json.loads(meta.read_text())
    value["mapping"] += 1
    meta.write_text(json.dumps(value))
    with pytest.raises(ValueError):
        ex.release(dest)
