# Evaluate an Agent in Copilot Studio (`Evaluation` Tab)

## Contents
- [1. Prepare the Evaluation CSV](#1-prepare-the-evaluation-csv)
- [2. Configure Test Methods & User Profile](#2-configure-test-methods--user-profile)
- [3. Run, Export & Interpret Results](#3-run-export--interpret-results)
- [4. Teams 1:1 Verification](#4-teams-11-verification)

## 1. Prepare the Evaluation CSV
Alongside `tests.csv`, generate a 2-column `evaluation-import.csv` (`Question,Expected response`) using [evaluation-import-template.csv](../assets/evaluation-import-template.csv) (10–100 cases):
- Include grounded questions spanning each major knowledge source/folder.
- Include at least one **out-of-scope / M365 refusal** case (note: avoid phrases like `"Criminal Code bail"` if testing scope refusal without tripping platform `ContentFiltered` RAI moderation).

## 2. Configure Test Methods & User Profile
In Copilot Studio: **Agent > Evaluation > New evaluation > + Add questions** (import CSV or paste rows):
- **Available test methods (Dec 2026 Studio UI, up to 5):**
  - *Check responses:* **`Answer quality`**, **`Content safety`**
  - *Check agent run:* **`Tool use`**
  - *Compare with reference:* **`Meaning match`**, **`Text match`**, **`Keyword match`**, **`Exact match`**
  - *Create your own:* **`Custom`**
- **Recommended for Knowledge Q&A:** **`Answer quality`** + **`Meaning match`** (and optionally **`Content safety`** or **`Keyword match`** for rule/section numbers).
- **Avoid `Exact match`:** Agents using structured disclaimer/POC wrappers (`WARNING`, `Part A`, `Part B`, `Confidence score`) will fail `Exact match` even when the answer is accurate.
- **User profile:** Connect an authenticated **User profile** in the right-hand **Configure test set** panel whenever the agent uses delegated SharePoint Knowledge; otherwise SharePoint queries fail during automated evaluation.

## 3. Run, Export & Interpret Results
1. Click **Save**, then **Run** (results stay available for 89 days and can be exported to CSV).
2. For any `Fail`, `Invalid`, or `Error` row, inspect the **Activity** trace (*Search sources* / *Referenced sources* / `DynamicPlanStepBlocked`):
   - **Missing retrieval:** Check Knowledge `Ready` status and folder scope (`<= 4` live SharePoint URLs per classic node).
   - **Truncated snippet:** If SharePoint Search returned only the opening sentence, verify whether the agent flagged uncertainty honestly rather than guessing.
   - **`ContentFiltered`:** Check whether platform RAI moderation tripped on sensitive phrasing before agent instructions ran.

## 4. Teams 1:1 Verification
After passing Studio Evaluation, verify in a **1:1 Teams chat** (group chats and channels do not support delegated SharePoint sign-in; type `start over` -> `Yes` after republishing).
