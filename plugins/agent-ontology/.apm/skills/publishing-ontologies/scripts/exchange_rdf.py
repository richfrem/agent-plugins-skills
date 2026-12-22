"""Offline RDF and validation projections. No network contexts or inference."""

import json
import sys
from pathlib import Path

_BUILDING_SCRIPTS = Path(__file__).resolve().parents[2] / "building-ontologies" / "scripts"
if _BUILDING_SCRIPTS.is_dir() and str(_BUILDING_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_BUILDING_SCRIPTS))

from constants import EXCHANGE_AXIOMS, EXCHANGE_TYPES
from rdflib import DCTERMS, OWL, PROV, RDF, SH, SKOS, XSD, Graph, Namespace
from rdflib import Literal as L
from rdflib import URIRef as U
from rdflib.compare import isomorphic


def graphs(m, report):
    g = Graph()
    shapes = Graph()
    x = Namespace(m["namespace"] + "/extension/")
    scheme = U(m["base"])
    g.add((scheme, RDF.type, SKOS.ConceptScheme))
    g.add((scheme, RDF.type, OWL.Ontology))
    g.add((scheme, OWL.versionIRI, U(m["versionIRI"])))
    terms = m["terms"]

    def term(k):
        return U(terms[k]["iri"])

    def concept(k):
        return U(str(term(k)) + "/concept")

    for k, t in terms.items():
        node = term(k)
        cat = t["category"]
        c = concept(k)
        g.add((c, RDF.type, SKOS.Concept))
        g.add((c, SKOS.inScheme, scheme))
        g.add((c, x.denotes, node))
        g.add((node, x.record, L(json.dumps(t, sort_keys=True), datatype=RDF.JSON)))
        for lang, label in t["labels"].items():
            g.add((c, SKOS.prefLabel, L(label, lang=lang)))
        for a in t["aliases"]:
            g.add((c, SKOS.altLabel, L(a["text"], lang=a["lang"])))
        if "definition" in t:
            g.add((c, SKOS.definition, L(t["definition"])))
        if t.get("deprecated"):
            g.add((node, OWL.deprecated, L(True)))
        if "replacement" in t:
            g.add((node, DCTERMS.isReplacedBy, term(t["replacement"])))
        if cat == "entities":
            g.add((node, RDF.type, OWL.Class))
        elif cat == "axioms":
            g.add(
                (term(t["subject"]), OWL[EXCHANGE_AXIOMS[t["kind"]]], term(t["object"]))
            )
        elif cat in ("relationships", "attributes"):
            rel = cat == "relationships"
            g.add((node, RDF.type, OWL.ObjectProperty if rel else OWL.DatatypeProperty))
            if rel:
                g.add((node, x.origin, term(t["from"])))
                g.add((node, x.target, term(t["to"])))
            shape = U(str(node) + "/shape")
            shapes.add((shape, SH.targetClass, term(t["from" if rel else "entity"])))
            shapes.add((shape, SH.path, node))
            if rel:
                shapes.add((shape, SH["class"], term(t["to"])))
                if t["cardinality"] in ("many-to-one", "one-to-one"):
                    shapes.add((shape, SH.maxCount, L(1)))
            elif t["type"] in EXCHANGE_TYPES:
                shapes.add((shape, SH.datatype, XSD[EXCHANGE_TYPES[t["type"]]]))
            else:
                report["unsupported"][k] = "datatype"
        else:
            check = t["check"]
            if t["kind"] != "invariant" or set(check) - {
                "min_count",
                "max_count",
                "in",
            }:
                report["unsupported"][k] = "procedural guard or unsupported operand"
                continue
            shape = U(str(node) + "/shape")
            attr = t["entity"] + "." + t["path"]
            shapes.add((shape, SH.targetClass, term(t["entity"])))
            shapes.add((shape, SH.path, term(attr if attr in terms else t["path"])))
            for f, p in (("min_count", SH.minCount), ("max_count", SH.maxCount)):
                if f in check:
                    shapes.add((shape, p, L(check[f])))
            tail = RDF.nil
            for i, value in enumerate(reversed(check.get("in", []))):
                item = U(str(shape) + "/" + str(i))
                shapes.add((item, RDF.first, L(value)))
                shapes.add((item, RDF.rest, tail))
                tail = item
            if tail != RDF.nil:
                shapes.add((shape, SH["in"], tail))
    for s in m["sources"].values():
        src = U(s["iri"])
        g.add((src, RDF.type, PROV.Entity))
        g.add((src, DCTERMS.hasVersion, L(s["revision"])))
        g.add((src, x.classification, L(s["classification"])))
    for claim in m["claims"].values():
        n = U(claim["iri"])
        g.add((n, RDF.type, x.Claim))
        for field, value in claim.items():
            if field not in ("iri", "evidence"):
                g.add(
                    (
                        n,
                        x[field],
                        L(value)
                        if isinstance(value, (str, int, float, bool))
                        else L(json.dumps(value, sort_keys=True), datatype=RDF.JSON),
                    )
                )
        for sid in claim["evidence"]:
            g.add((n, PROV.wasDerivedFrom, U(m["sources"][sid]["iri"])))
    return g, shapes


def write(directory, m, report):
    g, shapes = graphs(m, report)
    for name, graph in (("ontology", g), ("shapes", shapes)):
        ttl = "".join(sorted(graph.serialize(format="nt").splitlines(True)))
        (directory / (name + ".ttl")).write_text(ttl, encoding="utf8")
        if not isomorphic(graph, Graph().parse(data=ttl, format="turtle")):
            raise ValueError
    data = json.loads(g.serialize(format="json-ld", use_native_types=False))
    for row in data:
        for values in row.values():
            if isinstance(values, list):
                values.sort(key=lambda v: json.dumps(v, sort_keys=True))
    raw = json.dumps(sorted(data, key=lambda r: r["@id"]), sort_keys=True, indent=2)
    if not isomorphic(g, Graph().parse(data=raw, format="json-ld")):
        raise ValueError
    (directory / "ontology.jsonld").write_text(raw, encoding="utf8")


def check(directory, data):
    from pyshacl import validate

    ok, results, _ = validate(
        Graph().parse(data=data.read_bytes(), format="turtle"),
        shacl_graph=Graph().parse(
            data=(directory / "shapes.ttl").read_bytes(), format="turtle"
        ),
        inference="none",
    )
    return {
        "conforms": ok,
        "violations": sorted(
            (str(results.value(r, SH.focusNode)), str(results.value(r, SH.resultPath)))
            for r in results.subjects(RDF.type, SH.ValidationResult)
        ),
    }
