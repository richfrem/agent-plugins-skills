# Refine a deployed agent topic by topic

Use after the agent is deployed and published and a test fails. Give the owner ONE step at a time.

```mermaid
%% Refine a deployed agent topic by topic with Microsoft 365 Copilot chat. Matches references/refine-in-studio.md.
%% Blue = factory or pac (local). Amber = Copilot Studio. Purple = Microsoft 365 Copilot chat. Green = validated.
flowchart TD
    A["1. Build and deploy<br/>Agent factory, then pac init, overlay, push<br/>Knowledge files: copy into knowledge/files and push"]
    B["2. Publish and test in Copilot Studio<br/>Knowledge tab: every file Ready<br/>Run tests.csv in the test pane"]
    C{"Test passes?"}
    D["3. Open the failing topic<br/>Topics > topic > ... More > Open code editor<br/>Screenshot the canvas AND the test pane Activity map"]
    E["4. Copy the topic YAML<br/>Select all in the code editor, copy<br/>Save a copy of the topic first (Make a copy, set the copy Off)"]
    F["5. Paste into Microsoft 365 Copilot chat<br/>YAML + screenshots + the question asked + expected answer<br/>Ask: find the fault, revise, keep node ids unique, return full YAML<br/>ONE topic per chat"]
    G["6. Paste the revised YAML back<br/>Code editor > replace > Save<br/>Fix any red errors in the editor"]
    H["7. Retest the same question in the test pane<br/>Then re-run the topic's other tests"]
    I{"Fixed?"}
    J["8. Sync back into the factory<br/>pac copilot pull into workdir<br/>Port the change into the DESIGN file (never hand-edit generated YAML)<br/>Rebuild, validate, re-run tests.csv"]
    K["9. Update the skill if the lesson is general<br/>Add to references, bump the version"]
    L["Done: topic validated"]
    A --> B --> C
    C -->|"yes"| L
    C -->|"no"| D --> E --> F --> G --> H --> I
    I -->|"no, next topic or retry"| D
    I -->|"yes"| J --> K --> L
    K -.->|"improves future agents"| A
    classDef local fill:#e8f0fb,stroke:#003366,color:#003366;
    classDef studio fill:#fff3d6,stroke:#8a6d00,color:#4a3a00;
    classDef chat fill:#efe3f5,stroke:#6b3f8a,color:#3b1f52;
    classDef ok fill:#e2f1e2,stroke:#2f6b2f,color:#1d441d;
    class A,J,K local;
    class B,C,D,E,G,H,I studio;
    class F chat;
    class L ok;
```

## Why this loop
Tuning inside Microsoft 365 Copilot chat (owner's choice, 2026-12-07) avoids spending Cowork effort on every small topic fix. The cost saving is the owner's rationale; it has not been measured, and Copilot Studio test-pane use may still consume credits for unlicensed users (billing.md).

## Steps (verified against Learn: "Use the code editor in topics", updated 2026-01-20)
1. In Copilot Studio open **Topics**, open the failing topic, select **... More** on the toolbar, then **Open code editor**.
2. First make a copy of the topic (Topics page, Make a copy, set the copy Off). Learn warns that syntax errors can break the conversation and support cannot fix code-editor errors.
3. Take two screenshots per topic: the canvas, and the test pane **Activity** map for the failing question (it shows which topic fired and which knowledge sources were searched).
4. Select all in the code editor and copy the YAML.
5. Paste it into Microsoft 365 Copilot chat with: the screenshots, the exact question asked, the answer received, the expected answer (from tests.csv), and these instructions: "Find why this topic gave the wrong result. Return the full revised YAML. Keep every node id unique. Use Power Fx with a leading =. Do not invent node kinds." One topic per chat.
6. Paste the revised YAML back into the code editor and Save. Fix any errors the editor shows.
7. Retest the same question, then the topic's other tests.
8. When it works, sync back: `pac copilot pull --project-dir <workdir>`, then port the change into the **design file**, rebuild and validate. Never leave the fix only in Studio or only in hand-edited YAML, or the next build overwrites it.
9. If the lesson is general (a pattern the factory should generate), add it to the references and bump the skill version.

## Publish with pac, then debug in this order (cheapest and narrowest first)
Publish: after the push and Ready knowledge, `pac copilot publish --bot <schema-name-or-id> --environment <ENV-ID>` (documented in the pac copilot reference; details and other routes in publish-paths.md), or use Publish in Studio. A push changes the draft only. Publish before testing in a channel; the Studio test pane tests the draft.

Debug sequence. Stop at the first step that explains the failure; do not move to a costlier step until the cheaper one is ruled out:
1. **Validator and pull.** `validate_agent.py` on the workspace shows 0 errors; `pac copilot pull` shows no unexpected server changes. No model use.
2. **Knowledge status.** Every file shows Ready. Empty or not Ready explains most "I couldn't find..." answers (this happened on 2026-12-07).
3. **Which topic fired.** Read the Activity map. Wrong topic: fix that topic's description and phrases only (routing text), not the knowledge.
4. **Deterministic branches.** Inside the topic, check the choice, true/false and number conditions against the test inputs. This is code, not AI: fix in YAML.
5. **Knowledge search step.** Check the query it built and the sources searched in the Activity panel; tighten the step's instructions or source descriptions.
6. **Agent instructions.** Only now edit instructions (keep them short; remove one line at a time to isolate).
7. **Model.** Last. Change the model only if the evaluation set shows the cheaper one fails, then rerun the same set (models.md).

Topic-efficient rules:
- One topic per chat and per fix. Paste only that topic's YAML, never the whole agent.
- Fix routing text and branches before touching knowledge or the model.
- Reuse one saved prompt (step 5 above) so each round costs one paste and one retest.
- Keep a short change log per topic (symptom, step number from this list, fix, retest result); port each into the design file.

## Rules
- Synthetic or Protected-level-approved content only in chat. Do not paste real case data or anything above the classification the chat is approved for.
- Paste YAML only from topics you own; chat output is a suggestion, not proof. The retest in step 7 is the proof.
- Run the validator on the pulled workspace (`validate_agent.py`) before pushing anything back with pac.
