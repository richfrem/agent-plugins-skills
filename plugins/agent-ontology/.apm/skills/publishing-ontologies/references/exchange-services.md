# Shared releases and federation

Start with the [offline example](semantic-interoperability.md). The default query, viewer and finalize paths remain independent. Run `scripts/exchange.py` and `tests/test_exchange.py` from the `publishing-ontologies/` skill directory (shared core utilities resolve automatically from sibling `../building-ontologies/scripts/`).

## SQL

SQLite and PostgreSQL use the same version 1 schema and lookup contract. Terms, claims and sources retain JSON payloads. Indexed labels preserve ambiguous matches. Edges and evidence links use foreign keys. Schema changes require a new version and rebuild from canonical files. Never migrate a live snapshot in place.

Only run `python3 scripts/exchange.py postgres RELEASE` against an explicitly authorized database. Supply ONTOLOGY_DSN through a secret manager. Use a dedicated loader with schema creation privileges and private default grants. A transaction creates a separate ontology_ schema per projection digest or checks parity on retry. Use the printed schema identifier in place of release_schema below. Give each reader access only to approved schemas. Avoid inherited writer roles, public default privileges and untrusted creators.

```sql
GRANT USAGE ON SCHEMA release_schema TO vocabulary_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA release_schema TO vocabulary_reader;
```

Use `python3 scripts/exchange.py lookup RELEASE alias Form --postgres` with reader credentials. The CLI checks local files first, so readers also need the matching scoped release. Revoke grants when retiring a release. Separate databases may be appropriate where even schema names are sensitive.

## Federation

![Independent areas link through reviewed mappings](federation.svg)

[Editable diagram](federation.mmd)

Run `python3 scripts/exchange.py compare OLD NEW` within an area. Inspect added, changed, retired and potentially breaking IDs. Label changes alone retain identity. Each registry.json records publisher, owner, profile, namespace, review and release. Pin the inputDigest from manifest.json for each mapping endpoint in a local governance file.

```json
{
  "version":1, "classification":"public",
  "dependencies":{"https://example.org/v/a/":["https://example.org/v/b/"],"https://example.org/v/b/":[]},
  "mappings":[{
    "source":["https://example.org/v/a/","A","digest-a"],
    "target":["https://example.org/v/b/","B","digest-b"],
    "predicate":"closeMatch","review":"pending","rationale":"Definitions overlap but differ in scope"
  }]
}
```

Run `python3 scripts/exchange.py federate governance.json RELEASE_A RELEASE_B` with two built vocabulary release folders. Only approved pairs activate. Check stale row indexes (zero-based) before using the returned turtle string. Re-review on checksum changes. Cycles and contradictory approved predicates for a pair fail. Keep rationale private. A shared abbreviation may just be an alias. Use exactMatch only after confirming equivalent meaning across all transitive links. Never chain closeMatch, infer owl:sameAs or fetch remote IRIs. Use relatedMatch for associations. Local definitions remain independent.

## Apache Jena

Use a separate loopback dataset per release and clearance. For a local default graph run `java -jar "$FUSEKI_JAR" --localhost --file="$work/v1/ontology.ttl" /vocab` and query /vocab/query. Stop the process after testing. No update endpoint or reasoner is required. In a managed dataset use versionIRI as the named graph, enforce dataset access independently and wrap patterns in GRAPH clauses. Include reviewed mapping triples only in authorized datasets. The last query requires evidence.

```sparql
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
SELECT ?term WHERE { ?term skos:altLabel "Form"@en }
```

```sparql
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
SELECT ?term ?target WHERE { ?term skos:closeMatch ?target }
```

```sparql
PREFIX prov: <http://www.w3.org/ns/prov#>
PREFIX dc: <http://purl.org/dc/terms/>
SELECT ?claim ?revision WHERE { ?claim prov:wasDerivedFrom/dc:hasVersion ?revision }
```

## Integration replay

Install requirements.txt, requirements-dev.txt and requirements-exchange.txt. Set FUSEKI_JAR to the absolute standalone jar path. Use a fresh disposable PostgreSQL cluster with an isolated socket, no TCP listener and a test owner able to create roles. Never point these tests at shared data.

```sh
export ONTOLOGY_DSN="host=$work dbname=postgres"
initdb -D "$work/pg" -E UTF8
pg_ctl -D "$work/pg" -l "$work/server.log" -o "-k $work -h ''" start
DISPOSABLE_POSTGRES=1 python3 -m pytest tests/test_exchange.py -q -rs
pg_ctl -D "$work/pg" stop
```

The test starts and stops Fuseki on an ephemeral port. Expect every test to pass, with none skipped, with both services available. Remove the temporary cluster with the disposable work directory after shutdown.
