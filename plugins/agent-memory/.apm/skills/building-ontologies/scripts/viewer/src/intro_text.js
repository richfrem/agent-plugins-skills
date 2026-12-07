// Plain-language copy for the report's first page. Domain neutral: area-specific words come from the data.
// An area can override any string or link through `viewer.intro` in ontology-area.yaml.

export const INTRO = {
  primerTitle: "New to ontologies? Start here",
  primerLead: "A two-minute introduction: what an ontology is, why it matters, how this report was built, and a real example from it.",
  hide: "Hide the introduction",
  show: "Show the introduction",
  hiddenNote: "The introduction is hidden.",
  steps: ["What it is", "Why it matters", "How it works", "An example", "Learn more"],

  whatTitle: "What is an ontology?",
  whatShort: "An ontology is a shared map of the things in a subject area, what each thing means, and how the things relate to each other.",
  whatBody: [
    "It works like a dictionary and a diagram combined. The dictionary part gives each concept one agreed name and definition. The diagram part records how concepts connect, such as requires, depends on or constrains.",
    "Every connection is stored as a short sentence with three parts: a subject, a relationship and an object. Because the map has this simple, regular shape, both people and software, including AI assistants, can follow it and ask it questions.",
  ],
  whatFigure: "A tiny ontology for a library. Boxes are concepts and arrows are relationships. This report uses the same idea for its own subject, at a much larger scale.",
  tripleLabels: ["Subject", "Relationship", "Object"],
  tripleExample: ["Book", "written by", "Author"],

  whyTitle: "Why it matters",
  whyLead: "Knowledge about a complex system is usually spread across documents, code, configuration and people's heads. An ontology pulls it into one place that you can check.",
  why: [
    { icon: "vocabulary", title: "One shared vocabulary", text: "Teams, documents and AI assistants use the same names for the same things, so fewer decisions rest on a misunderstanding." },
    { icon: "trace", title: "Answers you can trace", text: "Every link points to the source and the exact quote it came from, so you can check a statement instead of trusting it." },
    { icon: "conflict", title: "Gaps and conflicts show up", text: "When two sources disagree, or a question has no evidence, the report flags it for an expert to decide." },
    { icon: "reuse", title: "Reusable for new questions", text: "New questions are answered from the map instead of re-reading every source, and the map is updated when a source changes." },
  ],

  howTitle: "How this report was built",
  howLead: "Software proposes and people decide. Nothing is treated as confirmed until an expert has reviewed it.",
  how: [
    { title: "Collect sources", count: "sources", unit: ["source", "sources"], text: "Documents, code and configuration repositories, and records, each pinned to a version." },
    { title: "Extract claims", count: "claims", unit: ["claim", "claims"], text: "Each claim is one sentence plus a quote from its source. Scripts check every quote word for word." },
    { title: "Connect concepts", count: "concepts", unit: ["concept", "concepts"], text: "Claims that name the same things are joined into one map of concepts and links." },
    { title: "Test with questions", count: "questions", unit: ["question", "questions"], text: "Questions the map must be able to answer decide what is in scope and show what is missing." },
    { title: "Expert review", count: "claims_validated", unit: ["claim validated", "claims validated"], text: "Subject matter experts confirm, correct or reject. Disagreements stay visible until resolved." },
  ],

  exampleTitle: "An example from this report",
  exampleLead: "Here is one concept from this ontology, the concepts it connects to, and three of the statements behind those links.",
  exampleDictionary: "The dictionary entry",
  exampleAlso: "Also called",
  exampleMap: "Its place on the map",
  exampleFigure: "The concept in the centre and some of the concepts it is linked to. Each arrow is one or more claims from the sources.",
  exampleSentences: "Read as sentences, with the evidence",
  exampleSource: "Source",
  exampleInspect: "See everything about this concept",
  exampleGraph: "Show it in the graph",

  learnTitle: "Learn more",
  learnLead: "These open in a new tab and need an internet connection. The first two are the best place to start.",
  glossaryTitle: "Words used in this report",
  glossary: [
    ["Concept", "A thing that matters in the subject area, such as a system, rule, team or capability."],
    ["Relationship or link", "How two concepts connect, such as requires, depends on or constrains."],
    ["Claim", "One statement taken from a source, with the quote that supports it. Links on the map are built from claims."],
    ["Source", "A document, repository or record that claims come from, pinned to a version."],
    ["Question", "A question the ontology must be able to answer. Questions decide what is in scope."],
    ["Model element", "A part of the formal model (an entity, rule, action or measure) that an expert must approve before the ontology is promoted."],
    ["Promotion", "Moving the ontology from draft to approved, once every model element has an expert decision."],
  ],
};

// Default reading list. Verified links; an area can replace it with `viewer.intro.learn_more`.
export const LEARN_MORE = [
  { title: "What is an ontology and why we need it", publisher: "Stanford University (Noy and McGuinness)", note: "A plain-language guide to what ontologies are for and how to build one.", href: "https://protege.stanford.edu/publications/ontology_development/ontology101-noy-mcguinness.html" },
  { title: "What is ontology?", publisher: "Microsoft Learn", note: "How Microsoft Fabric uses an ontology to give people and AI agents the same business vocabulary.", href: "https://learn.microsoft.com/en-us/fabric/iq/ontology/overview" },
  { title: "Semantic Web terminology, informally explained", publisher: "W3C", note: "Short definitions of triple, class, property and ontology for non-experts.", href: "https://www.w3.org/2001/sw/wiki/Semantic_Web_terminology" },
  { title: "Ontology core concepts", publisher: "Palantir Foundry documentation", note: "Compares an ontology with familiar tables: object types, properties, links and actions.", href: "https://www.palantir.com/docs/foundry/ontology/core-concepts" },
  { title: "Web Ontology Language (OWL)", publisher: "W3C", note: "The international standard for writing ontologies. Technical.", href: "https://www.w3.org/OWL/" },
];
