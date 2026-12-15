# Choosing the agent model (and what it costs)

Checked on Microsoft Learn on 2026-12-07 (refresh after 2026-03-07; model lists change fast, so ALWAYS confirm against the dropdown in the agent). Pages under https://learn.microsoft.com/en-us/microsoft-copilot-studio/ : authoring-select-agent-model (12/03/2026), requirements-messages-management (11/24/2026), authoring-retired-model (08/03/2026), prompt-model-availability (11/14/2026).

## Where
Agent > **Overview** > **Model** section (Learn says "Model section"; the exact label in the UI is UNVERIFIED). This is the primary model that powers generative orchestration. It is separate from prompt-tool models and the deep-reasoning / generative-response preview settings. The default model is also the fallback if a chosen model becomes unavailable.
Tags: untagged = GA; Experimental and Preview = not for production; Cross-geo = data may be processed outside your region. Use tags: **General** = lowest latency and cost, **Auto** = variable, **Deep** = highest latency and cost.

## Models listed for standard-harness agents (US column; check your region)
| Model | Tag | Status | Cost note |
|---|---|---|---|
| GPT Chat Latest (Nov 2026) | General | Default | Non-reasoning: feature rates only (per-model class not stated) |
| GPT Chat Latest (Oct 2026) | General | GA, retires Dec 23, 2026 | Moves to the Nov 2026 version |
| **GPT-6 Luna: Quick response** | General | GA | **House default (Richard, 2026-12-07).** General tag = lowest cost and latency class; Quick response is optimized for lower latency. Whether it adds the premium meter is not stated: UNVERIFIED |
| GPT-6 Luna: Think deeper | General | GA | Reasoning behaviour; premium meter not stated: UNVERIFIED |
| Claude Sonnet 4.6 | General | GA, cross-geo outside US, retires Jan 15, 2027 | Needs external models enabled by the admin |
| Claude Opus 4.6 / 4.7 / 4.8 | Deep | GA, cross-geo outside US | Billed as reasoning (see cost) |
| Grok 4.2 | Deep | Experimental, early-access only | Never production |
Retired or retiring (replace with GPT Chat Latest): GPT-4.1, GPT-5 Chat, GPT-5 Auto, GPT-5 Reasoning, GPT-5.3 Chat, GPT-5.4 Reasoning, GPT-5.5 Chat. The "Auto" model on the standard harness was GPT-5 Auto (preview, retired); the other "Auto/quick" modes seen in Learn are for a different harness. US government clouds (GCC, GCC High, DoD) offer only GPT-4o. Agents on the "GPT Chat Latest" alias migrate automatically.
Retired-model delay: Settings > Model > **Continue using retired models** keeps the old model up to 30 days where an extension is offered.
Admin switches: "Preview and experimental AI models" and "Move data across regions" (experimental) in the Power Platform admin center; external models (Anthropic, xAI, Mistral) need admin enablement there and per provider in the Microsoft 365 admin center. BC Government (Canada) region column: check the dropdown tags; not verified here.

## Cost
- Every operation has a **feature rate** (generative answer 2 credits, agent action 5, classic answer 1) whatever the model.
- A **reasoning-capable** orchestrating model adds **10 credits per 1,000 billed tokens** (input, output incl. reasoning, cache writes; cached reads free). One turn can make several model calls.
- **House default: start every agent on GPT-6 Luna: Quick response** (Richard's decision, 2026-12-07; GA, General tag, available in US, Canada and other regions per the Learn table). Learn does not rank models by price within the General tag (GPT Chat Latest is also General), so do not claim it is proven cheapest; the evaluation test set below is how a different model is justified. GPT-5 mini is not in the standard-harness list and GPT-5 Chat retired 2026-11-12, so never offer them.
- Learn names no single cheapest primary model. General-tag, non-reasoning models avoid the premium meter. Use a non-reasoning model unless deep reasoning is needed.
- **Prompt tools** bill by tier: Basic 0.1 credit per 1,000 tokens, Standard 1.5, Premium 10. Replacement models from the Dec 2026 migration: Basic = GPT-6 Luna, Standard = ChatGPT-latest, Premium = GPT-6 Reasoning; prices unchanged. Testing in the prompt builder is free. Foundry bring-your-own-model is billed separately by Foundry plus one agent action per call.

## Prove a cheaper model is good enough
Agent > **Evaluation** > New evaluation. Up to 100 test cases per set (a 10-question quick set exists); generate cases from the agent, import a 2-column CSV (`Question,Expected response`), reuse test-chat questions or write them. Test methods (up to 5) are **Answer quality**, **Content safety**, **Tool use**, **Meaning match**, **Text match**, **Keyword match**, **Exact match** (avoid with structured disclaimer templates), and **Custom**; connect an authenticated **User profile** when testing delegated SharePoint Knowledge. Results are Pass/Fail/Invalid/Error with a pass rate, kept 89 days (export CSV). See [evaluate-in-studio.md](evaluate-in-studio.md).
Procedure: run one test set on the current model, change the model, rerun the SAME set, keep the cheaper model only if it meets the agreed pass rate including Content safety. The Review panel warns when the model changed since the last evaluation. Credit cost of running evaluations on standard-harness agents: UNVERIFIED.

## Other model-related settings
Content moderation: agent default High (Low to High), a generative answers node overrides it; prompt tools default to Moderate and the slider is unavailable for Anthropic and Foundry models. Bring your own model (Foundry) works only inside prompt tools with chat-completions endpoints; GPT-5 and later are unsupported there.

## Factory note
The design's `guardrails.model` should read: "NOT SET BY THE FACTORY. Select GPT-6 Luna Quick response in Studio: Overview > Model." Learn publishes only display names, not API identifiers; never invent one.
Note: `pac copilot init` may inherit a retired `aISettings.modelNameHint` (such as `GPT5Chat`) from the template. `apply_to_workspace.py` strips `modelNameHint` from `agent.mcs.yml` when overlaying so Studio's model picker controls it. Record the chosen model in the design's `guardrails:` and HANDOFF, set it in Studio, then re-run the test set. Changing the build scripts needs the owner's approval.
