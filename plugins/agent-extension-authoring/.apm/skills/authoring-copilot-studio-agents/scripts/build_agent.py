#!/usr/bin/env python3
"""Build a Copilot Studio agent folder from an agent design file (agent-design.yaml).

    python build_agent.py <agent-design.yaml> --out <output-dir> [--zip]
    python build_agent.py --list-types
    python build_agent.py --new-design <type> <new-file.design.yaml>   # start from a starter type
    python build_agent.py --selftest                                   # build every starter + example

Writes
  <out>/<slug>/
    overlay/               files to lay over a `pac copilot init` / `pac copilot clone` workspace
      agent.mcs.yml
      topics/*.mcs.yml
      knowledge/*.mcs.yml
      actions/*.mcs.yml
      agents/<Child>/agent.mcs.yml      (child agents, if any)
    agent-design.yaml      the design used (normalised)
    flow.mmd / flow.md     Mermaid diagram of the conversation design
    tests.csv              test questions for the sandbox test pane / evaluation
    validation-report.md   schema + rule check of everything in overlay/
    HANDOFF.md             how to load it into the sandbox
  <out>/<slug>.zip         (with --zip)

Simple components (agent, knowledge, actions, child agents) are rendered from Jinja templates
in assets/templates/jinja. Topics are built as data (nested branches, unique ids) and dumped
to YAML, so indentation can never break.
"""
from __future__ import annotations

import argparse
import csv
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from factory_lib import (ENTITY_BY_TYPE, SYSTEM_TRIGGERS, TRIGGERS, IdFactory, default_schema_name,  # noqa: E402
                         dump_yaml, jinja_env, load_yaml, pascal, slug)
import spec_to_mermaid  # noqa: E402
import validate_agent  # noqa: E402


class DesignError(Exception):
    pass


# ------------------------------------------------------------------------------------------
# Design normalisation
# ------------------------------------------------------------------------------------------

def normalise(design: dict) -> dict:
    if not isinstance(design, dict) or "agent" not in design:
        raise DesignError("design file must have a top-level 'agent:' section")
    a = design["agent"]
    for req in ("name", "publisher_prefix", "instructions"):
        if not a.get(req):
            raise DesignError(f"agent.{req} is required")
    a.setdefault("schema_name", default_schema_name(a["publisher_prefix"], a["name"]))
    a.setdefault("description", "")
    a.setdefault("harness", "standard")
    if str(a["harness"]).lower() not in ("standard", "classic"):
        raise DesignError(f"agent.harness '{a['harness']}': this factory builds standard-harness (classic "
                          "experience) agents only. The new Microsoft Copilot harness uses skills/workflows, "
                          "different channels and usage-based billing for every user (references/billing.md)")
    a.setdefault("orchestration", "generative")
    a.setdefault("model_tier", "standard")
    a.setdefault("conversation_starters", [])
    a.setdefault("use_general_knowledge", False)
    a.setdefault("web_browsing", False)
    design.setdefault("knowledge", [])
    design.setdefault("tools", [])
    design.setdefault("child_agents", [])
    design.setdefault("topics", [])
    design.setdefault("tests", [])
    st = design.setdefault("system_topics", {})
    st.setdefault("greeting", True)
    st.setdefault("fallback", "search" if design["knowledge"] else "rephrase")
    st.setdefault("escalate", {"mode": "message"})
    st.setdefault("error", True)
    names = [t.get("name") for t in design["topics"]]
    dup = {n for n in names if names.count(n) > 1}
    if dup:
        raise DesignError(f"duplicate topic names: {sorted(dup)}")
    for t in design["topics"]:
        if not t.get("name"):
            raise DesignError("every topic needs a name")
        t.setdefault("trigger", "intent")
        if t["trigger"] not in TRIGGERS:
            raise DesignError(f"topic '{t['name']}': trigger must be one of {sorted(TRIGGERS)}")
        if t["trigger"] == "intent" and not (t.get("description") or t.get("phrases")):
            raise DesignError(f"topic '{t['name']}': intent topics need a description (generative routing) and/or phrases")
        t.setdefault("steps", [])
    for k in design["knowledge"]:
        if k.get("type") not in ("sharepoint", "website"):
            raise DesignError(f"knowledge '{k.get('name')}': type must be sharepoint or website")
        if not k.get("url"):
            raise DesignError(f"knowledge '{k.get('name')}': url is required")
    return design


# ------------------------------------------------------------------------------------------
# Topic builder: design steps -> Copilot Studio actions
# ------------------------------------------------------------------------------------------

class TopicBuilder:
    def __init__(self, design: dict, topic: dict):
        self.d = design
        self.t = topic
        self.schema = design["agent"]["schema_name"]
        self.ids = IdFactory(f"{self.schema}|{topic['name']}")
        self.initialised: set[str] = set()
        self.topic_names = {x["name"] for x in design["topics"]} | {"Escalate"}
        self.escalate_name = next((pascal(x["name"]) for x in design["topics"] if x.get("trigger") == "escalate"), "Escalate")

    # variables ------------------------------------------------------------------------
    def var(self, name: str, assign=True) -> str:
        name = name.replace("Topic.", "").replace("Global.", "")
        if assign and name not in self.initialised:
            self.initialised.add(name)
            return f"init:Topic.{name}"
        return f"Topic.{name}"

    def mark_input(self, name):
        self.initialised.add(name)

    # steps ------------------------------------------------------------------------------
    def steps(self, steps: list) -> list:
        out = []
        for s in steps or []:
            out.extend(self.step(s))
        return out

    def step(self, s) -> list:
        if isinstance(s, str):
            s = {"say": s}
        if not isinstance(s, dict) or len([k for k in s if k not in ("note",)]) == 0:
            raise DesignError(f"topic '{self.t['name']}': bad step {s!r}")
        key = next(k for k in s if k != "note")
        val = s[key]
        fn = getattr(self, f"s_{key}", None)
        if fn is None:
            raise DesignError(f"topic '{self.t['name']}': unknown step type '{key}'. "
                              "Use say, ask, branch, search, set, goto, escalate, handoff, end, end_conversation, raw")
        return fn(val)

    def s_say(self, val):
        texts = val if isinstance(val, list) else [val]
        return [{"kind": "SendActivity", "id": self.ids.new("sendMessage"),
                 "activity": {"text": [str(t) for t in texts]}}]

    def s_ask(self, val):
        if not isinstance(val, dict) or not val.get("var") or not val.get("prompt"):
            raise DesignError(f"topic '{self.t['name']}': ask needs var and prompt")
        qtype = (val.get("type") or "text").lower()
        node = {"kind": "Question", "id": self.ids.new("question"), "interruptionPolicy": {"allowInterruption": True},
                "variable": self.var(val["var"]), "prompt": val["prompt"]}
        if qtype == "choice":
            opts = val.get("options") or []
            if len(opts) < 2:
                raise DesignError(f"topic '{self.t['name']}': choice question '{val['var']}' needs 2+ options")
            node["entity"] = {"kind": "EmbeddedEntity", "definition": {"kind": "ClosedListEntity", "items": [
                {"id": pascal(o), "displayName": str(o)} for o in opts]}}
        elif qtype in ENTITY_BY_TYPE:
            node["entity"] = ENTITY_BY_TYPE[qtype]
        else:
            raise DesignError(f"topic '{self.t['name']}': ask type '{qtype}' unknown; use choice or {sorted(ENTITY_BY_TYPE)}")
        node["alwaysPrompt"] = bool(val.get("always_ask", False))
        if val.get("retry_prompt"):
            node["invalidPrompt"] = val["retry_prompt"]
        return [node]

    def _condition(self, on: str | None, case: dict) -> str:
        if "when" in case:
            c = str(case["when"])
            return c if c.startswith("=") else "=" + c
        if "equals" in case and on:
            v = case["equals"]
            ref = f"Topic.{on.replace('Topic.', '')}"
            if isinstance(v, bool):
                return f"={ref} = {'true' if v else 'false'}"
            if isinstance(v, (int, float)):
                return f"={ref} = {v}"
            q = str(v).replace('"', '""')
            # Text() makes the comparison work for both text answers and choice (option set) answers
            return f'=Text({ref}) = "{q}"'
        raise DesignError(f"topic '{self.t['name']}': branch case needs 'equals' (with branch.var) or 'when'")

    def s_branch(self, val):
        on = val.get("var") or val.get("on") or val.get(True)  # 'on' is read as boolean true by YAML 1.1
        conds = []
        for case in val.get("cases") or []:
            conds.append({"id": self.ids.new("conditionItem"), "condition": self._condition(on, case),
                          "actions": self.steps(case.get("steps"))})
        if not conds:
            raise DesignError(f"topic '{self.t['name']}': branch needs at least one case")
        node = {"kind": "ConditionGroup", "id": self.ids.new("conditionGroup"), "conditions": conds}
        if val.get("else"):
            node["elseActions"] = self.steps(val["else"])
        return [node]

    def s_search(self, val):
        val = val if isinstance(val, dict) else {}
        var = val.get("var", "Answer")
        node = {"kind": "SearchAndSummarizeContent", "id": self.ids.new("searchContent"),
                "variable": self.var(var),
                "userInput": val.get("query") or ("=Topic.UserQuestion" if "UserQuestion" in self.initialised
                                                  else "=System.Activity.Text")}
        if val.get("instructions"):
            node["additionalInstructions"] = val["instructions"]
        srcs = val.get("sources")
        if srcs and srcs != "all":
            known = {k["name"] for k in self.d["knowledge"]}
            bad = [s for s in srcs if s not in known]
            if bad:
                raise DesignError(f"topic '{self.t['name']}': search sources {bad} are not in knowledge:")
            node["knowledgeSources"] = {"kind": "SearchSpecificKnowledgeSources", "knowledgeSources": [
                f"{self.schema}.knowledge.{pascal(s)}" for s in srcs]}
        out = [node]
        if val.get("if_no_answer"):
            out.append({"kind": "ConditionGroup", "id": self.ids.new("conditionGroup"), "conditions": [
                {"id": self.ids.new("conditionItem"), "condition": f"=IsBlank(Topic.{var})",
                 "actions": self.steps(val["if_no_answer"])}]})
        return out

    def s_set(self, val):
        value = val["value"]
        return [{"kind": "SetVariable", "id": self.ids.new("setVariable"), "variable": self.var(val["var"]),
                 "value": value}]

    def s_goto(self, val):
        if val not in self.topic_names:
            raise DesignError(f"topic '{self.t['name']}': goto '{val}' is not a topic in this design")
        return [{"kind": "BeginDialog", "id": self.ids.new("beginDialog"), "dialog": f"{self.schema}.topic.{pascal(val)}"}]

    def s_escalate(self, val):
        out = []
        if isinstance(val, str) and val:
            out += self.s_say(val)
        out.append({"kind": "BeginDialog", "id": self.ids.new("beginDialog"), "dialog": f"{self.schema}.topic.{self.escalate_name}"})
        return out

    def s_handoff(self, val):
        msg = val if isinstance(val, str) else (val or {}).get("message", "Customer requested a live agent.")
        return [{"kind": "TransferConversationV2", "id": self.ids.new("transferConversation"),
                 "transferType": {"kind": "TransferToAgent", "messageToAgent": msg}}]

    def s_end(self, val):
        return [{"kind": "EndDialog", "id": self.ids.new("endDialog"), "clearTopicQueue": True}]

    def s_end_conversation(self, val):
        out = self.s_say(val) if isinstance(val, str) else []
        return out + [{"kind": "EndConversation", "id": self.ids.new("endConversation")}]

    def s_raw(self, val):
        """Escape hatch: any schema action, emitted as-is (validated later). Ids are refreshed."""
        nodes = val if isinstance(val, list) else [val]
        import copy
        nodes = copy.deepcopy(nodes)

        def refresh(n):
            if isinstance(n, dict):
                if "id" in n and n.get("id") != "main" and "kind" in n:
                    n["id"] = self.ids.new(n["id"].split("_")[0] if "_" in n["id"] else n["kind"][0].lower() + n["kind"][1:])
                for v in n.values():
                    refresh(v)
            elif isinstance(n, list):
                for v in n:
                    refresh(v)
        refresh(nodes)
        return nodes

    # topic -------------------------------------------------------------------------------
    def build(self) -> dict:
        t = self.t
        trigger = TRIGGERS[t["trigger"]]
        doc = {"mcs.metadata": {"componentName": t["name"], "description": t.get("description") or t["name"]},
               "kind": "AdaptiveDialog"}
        inputs = t.get("inputs") or []
        if inputs:
            doc["inputs"] = []
            props = {}
            for i in inputs:
                ent = ENTITY_BY_TYPE.get((i.get("type") or "text").lower(), "StringPrebuiltEntity")
                doc["inputs"].append({"kind": "AutomaticTaskInput", "propertyName": i["name"],
                                      "description": i.get("description", i["name"]), "entity": ent,
                                      "shouldPromptUser": bool(i.get("ask_if_missing", True))})
                props[i["name"]] = {"displayName": i["name"], "description": i.get("description", i["name"]),
                                    "type": {"number": "Number", "boolean": "Boolean", "date": "DateTime"}.get(
                                        (i.get("type") or "text").lower(), "String")}
                self.mark_input(i["name"])
        if t["trigger"] == "intent" and t.get("description"):
            doc["modelDescription"] = t["description"]
        begin = {"kind": trigger, "id": "main"}
        if t["trigger"] == "intent":
            begin["intent"] = {"displayName": t["name"], "triggerQueries": list(t.get("phrases") or [])}
        if t["trigger"] == "fallback":
            begin["priority"] = -1
        # A search that runs after a question would otherwise search the *answer* ("Civil"),
        # because System.Activity.Text is the latest message. Capture the original question first.
        capture = _search_after_ask(t["steps"])
        if capture:
            self.initialised.add("UserQuestion")
        actions = self.steps(t["steps"])
        if capture:
            actions.insert(0, {"kind": "SetVariable", "id": self.ids.new("setVariable"),
                               "variable": "init:Topic.UserQuestion", "value": "=System.Activity.Text"})
        begin["actions"] = actions
        doc["beginDialog"] = begin
        if inputs:
            doc["inputType"] = {"properties": props}
        outs = t.get("outputs") or []
        if outs:
            doc["outputType"] = {"properties": {o["name"]: {"displayName": o["name"], "description": o.get("description", o["name"]),
                                                            "type": "String"} for o in outs}}
        return doc


def _search_after_ask(steps) -> bool:
    """True if any search step (at any depth) can run after an ask step in the same topic."""
    seen_ask = False

    def visit(ss):
        nonlocal seen_ask
        for st in ss or []:
            if not isinstance(st, dict):
                continue
            if "ask" in st:
                seen_ask = True
            if "search" in st and seen_ask:
                return True
            if "branch" in st:
                b = st["branch"]
                for c in b.get("cases") or []:
                    if visit(c.get("steps")):
                        return True
                if visit(b.get("else")):
                    return True
        return False
    return visit(steps)


RATES = {"classic_answer": 1, "generative_answer": 2, "agent_action": 5, "tenant_graph_grounding": 10}
RATES_SOURCE = "Microsoft Learn 'Billing rates and management', updated 2026-11-24 (billing.md)"


SINGLE_DOC_EXT = (".pdf", ".docx", ".doc", ".pptx", ".ppt")


def design_checks(design: dict) -> list:
    """Team design principles (integration-patterns.md 'Design principles'): returns (check, result, advice)."""
    a = design["agent"]
    out = []
    singles = [k["name"] for k in design["knowledge"] if str(k.get("url", "")).lower().split("?")[0].endswith(SINGLE_DOC_EXT)]
    out.append(("Knowledge structure", "REVIEW" if singles else "OK",
                f"Single-document source(s): {', '.join(singles)}. Split into small titled pages with an index page."
                if singles else "Sources are sites, libraries or folders (prefer small, titled pages plus an index)."))
    tier = str(a.get("model_tier", "standard")).lower()
    out.append(("Model", "REVIEW" if tier != "standard" else "OK",
                f"model_tier '{tier}': reasoning models add 10 credits per 1,000 tokens; keep only with test evidence."
                if tier != "standard" else "Standard (non-reasoning) model; upgrade per task only with test evidence."))
    def count(steps, kinds):
        n = 0
        for st in steps or []:
            if isinstance(st, dict):
                n += sum(1 for k in st if k in kinds)
                b = st.get("branch")
                if isinstance(b, dict):
                    for c in b.get("cases") or []:
                        n += count(c.get("steps"), kinds)
                    n += count(b.get("else"), kinds)
        return n
    designed = [t for t in design["topics"] if not t.get("system")]
    fixed = sum(count(t.get("steps"), {"ask", "branch", "set", "goto", "say", "end", "raw"}) for t in designed)
    gen = sum(count(t.get("steps"), {"search"}) for t in designed)
    out.append(("Deterministic first", "OK" if (fixed or not designed) else "REVIEW",
                f"{fixed} fixed step(s), {gen} generative search step(s) in designed topics; "
                f"{len(design['tools'])} tool(s) chosen by the orchestrator. Move fixed sequences into topics or agent flows."))
    return out


def cost_drivers(design: dict) -> dict:
    """Which billable features this design uses, plus an optional rough estimate. Rates come only from
    billing.md; the estimate covers UNLICENSED use (licensed staff in M365 channels aren't charged
    for answers/grounding on the standard harness)."""
    a, b = design["agent"], design.get("billing") or {}
    channel = str(a.get("channel") or "").lower()
    in_m365 = any(k in channel for k in ("teams", "microsoft 365", "m365", "copilot", "sharepoint"))
    searches = bool(design["knowledge"]) or any("search" in str(t.get("steps")) for t in design["topics"])
    lines = [
        ("Experience", "Standard harness (classic): licensed Microsoft 365 Copilot users signed in through Teams, "
                       "Microsoft 365 Copilot or SharePoint aren't charged for answers or tenant grounding (fair use)"),
        ("Channel", (a.get("channel") or "not specified") + ("" if in_m365 else
                    ": outside Microsoft 365, so ALL use is billed, licensed or not")),
        ("Licence mix", b.get("licence_mix") or "not recorded: unlicensed (Copilot Chat) users are billed"),
    ]
    if searches:
        lines.append(("Generative answers", f"{RATES['generative_answer']} credits each for unlicensed users"))
    if design["tools"] or (a.get("orchestration") == "generative" and len(design["topics"]) > 0):
        lines.append(("Agent actions", f"{RATES['agent_action']} credits per tool call / topic transition for "
                      f"unlicensed users ({len(design['tools'])} tool(s), generative orchestration)"))
    if b.get("tenant_graph_grounding"):
        lines.append(("Tenant graph grounding", f"ON: +{RATES['tenant_graph_grounding']} credits per answer for unlicensed users"))
    if b.get("autonomous_triggers"):
        lines.append(("Autonomous triggers", "YES: always billed, even for licensed users"))
    if a.get("use_general_knowledge"):
        lines.append(("General knowledge", "on: no separate rate, but more ungrounded answers"))
    lines.append(("Limits", b.get("limits") or "not set: ask the admin for an environment allocation and a per-agent limit"))
    est = None
    e = b.get("estimate") or {}
    if e.get("unlicensed_conversations_per_month"):
        n = float(e["unlicensed_conversations_per_month"])
        ans = float(e.get("answers_per_conversation", 0))
        act = float(e.get("actions_per_conversation", 0))
        per = ans * RATES["generative_answer"] + act * RATES["agent_action"]
        if b.get("tenant_graph_grounding"):
            per += ans * RATES["tenant_graph_grounding"]
        est = {"per_conversation": round(per, 1), "per_month": round(per * n), "conversations": int(n)}
    return {"lines": lines, "estimate": est, "source": RATES_SOURCE}


def system_topics(design: dict) -> list[dict]:
    """Default system topics unless the design already defines one with the same trigger."""
    st = design["system_topics"]
    have = {t["trigger"] for t in design["topics"]}
    agent = design["agent"]
    out = []
    if st.get("greeting") and "start" not in have:
        greet = st["greeting"] if isinstance(st["greeting"], str) else (
            f"Hi, I'm {agent['name']}. {agent.get('description') or 'How can I help you today?'}")
        out.append({"name": "Conversation Start", "trigger": "start", "system": True, "steps": [{"say": greet}]})
    if "escalate" not in have:
        esc = st.get("escalate") or {}
        mode = esc.get("mode", "message") if isinstance(esc, dict) else "message"
        if mode == "handoff":
            steps = [{"handoff": esc.get("message", "User asked for a person.")}]
        else:
            steps = [{"say": (esc.get("text") if isinstance(esc, dict) else None) or
                      "I can't connect you to a person from here. [Add contact details: team mailbox or phone]"}]
        out.append({"name": "Escalate", "trigger": "escalate", "system": True,
                    "phrases": ["Talk to a person", "Speak to someone", "Contact support"], "steps": steps})
    if st.get("fallback") and "fallback" not in have:
        if st["fallback"] == "search":
            steps = [{"search": {"if_no_answer": [{"branch": {"cases": [
                {"when": "=System.FallbackCount < 3", "steps": [{"say": "I couldn't find that. Could you rephrase your question?"}]}],
                "else": [{"escalate": "I'm still not finding an answer."}]}}]}}]
        else:
            steps = [{"branch": {"cases": [
                {"when": "=System.FallbackCount < 3", "steps": [{"say": "Sorry, I didn't catch that. Could you rephrase?"}]}],
                "else": [{"escalate": "I'm having trouble understanding."}]}}]
        out.append({"name": "Fallback", "trigger": "fallback", "system": True, "steps": steps})
    if st.get("error") and "error" not in have:
        out.append({"name": "On Error", "trigger": "error", "system": True, "steps": [
            {"set": {"var": "CurrentTime", "value": "=Text(Now(), DateTimeFormat.UTC)"}},
            {"branch": {"cases": [{"when": "=System.Conversation.InTestMode = true", "steps": [
                {"say": "Error: {System.Error.Message}\nCode: {System.Error.Code}\nConversation: {System.Conversation.Id}\nTime (UTC): {Topic.CurrentTime}"}]}],
                "else": [{"say": "Something went wrong on my side. Please try again.\nError code: {System.Error.Code}  Conversation: {System.Conversation.Id}"}]}},
            {"raw": {"kind": "CancelAllDialogs", "id": "cancelAllDialogs_x"}}]})
    return out


# ------------------------------------------------------------------------------------------
# Render
# ------------------------------------------------------------------------------------------

def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def render_jinja(env, template: str, **ctx) -> str:
    text = env.get_template(template).render(**ctx)
    load_yaml(text)  # fail fast on broken YAML
    return text


def build(design_path: Path, out_dir: Path, make_zip=False, quiet=False) -> Path:
    design = normalise(load_yaml(design_path))
    agent = design["agent"]
    root = out_dir / slug(agent["name"])
    zip_path = out_dir / f"{slug(agent['name'])}.zip"
    if root.exists() or zip_path.exists():
        if not quiet:
            print(f"WARNING: {out_dir} already holds an older build for {slug(agent['name'])}. "
                  "Replacing it — if you already applied an older bundle to a workspace, clean stale files or use a new --workdir.")
    if root.exists():
        shutil.rmtree(root)
    ov = root / "overlay"
    env = jinja_env()

    write(ov / "agent.mcs.yml", render_jinja(env, "agent.mcs.yml.txt", agent=agent, design=design))
    for k in design["knowledge"]:
        write(ov / "knowledge" / f"{pascal(k['name'])}.knowledge.mcs.yml",
              render_jinja(env, "knowledge.mcs.yml.txt", k=k))
    for tool in design["tools"]:
        write(ov / "actions" / f"{pascal(tool['name'])}.mcs.yml", render_jinja(env, "action.mcs.yml.txt", tool=tool))
    for child in design["child_agents"]:
        write(ov / "agents" / pascal(child["name"]) / "agent.mcs.yml",
              render_jinja(env, "child-agent.mcs.yml.txt", child=child))

    all_topics = design["topics"] + system_topics(design)
    design["_all_topics"] = all_topics
    for t in all_topics:
        t.setdefault("steps", [])
        doc = TopicBuilder(dict(design, topics=all_topics), t).build()
        write(ov / "topics" / f"{pascal(t['name'])}.mcs.yml", dump_yaml(doc))

    # side files
    clean = {k: v for k, v in design.items() if not k.startswith("_")}
    write(root / "agent-design.yaml", dump_yaml(clean))
    mmd = spec_to_mermaid.to_mermaid(design)
    write(root / "flow.mmd", mmd)
    write(root / "flow.md", f"# {agent['name']} — conversation design\n\n```mermaid\n{mmd}\n```\n")
    with open(root / "tests.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["question", "expected_response", "expected_topic"])
        for tcase in design["tests"]:
            w.writerow([tcase.get("question", ""), tcase.get("expected", ""), tcase.get("topic", "")])
    rep = validate_agent.validate_folder(ov, agent["schema_name"])
    write(root / "validation-report.md", validate_agent.to_markdown(rep))
    write(root / "HANDOFF.md", render_jinja_text(env, "HANDOFF.md.txt", agent=agent, design=design, report=rep,
                                                 cost=cost_drivers(design), checks=design_checks(design),
                                                 slug=slug(agent["name"])))
    # bundle the helpers the sandbox owner needs (apply + validate run standalone from the zip)
    here = Path(__file__).resolve().parent
    for f in ("apply_to_workspace.py", "validate_agent.py", "factory_lib.py", "deploy_agent.py", "redeploy_existing.py", "download_agents.py", "push_agents.py"):
        if (here / f).exists():
            (root / "scripts").mkdir(exist_ok=True)
            shutil.copy2(here / f, root / "scripts" / f)
    (root / "assets" / "schema").mkdir(parents=True, exist_ok=True)
    for f in (here.parent / "assets" / "schema").iterdir():
        shutil.copy2(f, root / "assets" / "schema" / f.name)
    if make_zip:
        if rep["errors"] > 0:
            if zip_path.exists():
                zip_path.unlink()
            if not quiet:
                print(f"NOT writing {zip_path.name}: validation found {rep['errors']} error(s). Fix the design and rebuild.")
        else:
            shutil.make_archive(str(out_dir / slug(agent["name"])), "zip", root)
    if not quiet:
        for name, res, advice in design_checks(design):
            if res != "OK":
                print(f"DESIGN CHECK {name}: {advice}")
        print(f"Built {root}  —  {rep['errors']} error(s), {rep['warnings']} warning(s)")
    return root


def render_jinja_text(env, template, **ctx):
    return env.get_template(template).render(**ctx)


# ------------------------------------------------------------------------------------------
# Starter types (assets/templates/agent-types.yaml: sections start with "# ==== type: <name>")
# ------------------------------------------------------------------------------------------

TYPES_FILE = Path(__file__).resolve().parent.parent / "assets" / "templates" / "agent-types.yaml"


def starter_types() -> dict:
    types, cur, buf = {}, None, []
    for line in TYPES_FILE.read_text(encoding="utf-8").splitlines(keepends=True):
        if line.startswith("# ==== type:"):
            if cur:
                types[cur] = "".join(buf)
            cur, buf = line.split(":", 1)[1].strip(), []
        elif cur:
            buf.append(line)
    if cur:
        types[cur] = "".join(buf)
    return types


def selftest() -> bool:
    """Build every starter type and example; pass if the only errors are [Add ...] placeholders."""
    import re
    import tempfile
    cases = list(starter_types().items())
    for ex in sorted((TYPES_FILE.parent.parent / "examples").glob("*.design.yaml")):
        cases.append((f"example:{ex.name}", ex.read_text(encoding="utf-8")))
    ok = True
    for name, text in cases:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "design.yaml"
            d.write_text(text, encoding="utf-8")
            try:
                root = build(d, Path(tmp) / "out", quiet=True)
            except DesignError as e:
                print(f"FAIL {name}: design error: {e}")
                ok = False
                continue
            rep = (root / "validation-report.md").read_text()
            real = [l for l in rep.splitlines() if l.startswith("- ERROR") and "leftover placeholder" not in l]
            n_files = len(list((root / "overlay").rglob("*.mcs.yml")))
            print(f"{'PASS' if not real else 'FAIL'} {name}: {n_files} files, "
                  f"{len(re.findall('leftover placeholder', rep))} placeholder(s) to fill")
            for l in real[:10]:
                print("    " + l)
            ok &= not real
    print("ALL PASS" if ok else "FAILURES")
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("design", nargs="?")
    ap.add_argument("--out", default="out")
    ap.add_argument("--zip", action="store_true")
    ap.add_argument("--list-types", action="store_true")
    ap.add_argument("--new-design", nargs=2, metavar=("TYPE", "FILE"))
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.list_types:
        for name, text in starter_types().items():
            first = next((l for l in text.splitlines() if l.startswith("# Agent type")), name)
            print(f"{name:15} {first.lstrip('# ').strip()}")
        return
    if a.new_design:
        types = starter_types()
        if a.new_design[0] not in types:
            sys.exit(f"unknown type {a.new_design[0]!r}; choose from {sorted(types)}")
        dest = Path(a.new_design[1])
        if dest.exists():
            sys.exit(f"{dest} already exists")
        dest.write_text(types[a.new_design[0]], encoding="utf-8")
        print(f"wrote {dest}")
        return
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    if not a.design:
        ap.error("give a design file, or --list-types / --new-design / --selftest")
    try:
        root = build(Path(a.design), Path(a.out), a.zip)
    except DesignError as e:
        print(f"DESIGN ERROR: {e}", file=sys.stderr)
        sys.exit(2)
    rep_text = (root / "validation-report.md").read_text()
    sys.exit(1 if "ERROR:" in rep_text else 0)


if __name__ == "__main__":
    main()
