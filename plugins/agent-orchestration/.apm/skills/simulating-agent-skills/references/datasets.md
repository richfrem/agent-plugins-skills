# Paired examples and evaluation privacy

Store case IDs in a private manifest with request, input digest, accepted result digest, family, partition and evaluator version.
Keep a read-only original and copy only the request and working input into a fresh worker folder.
Keep accepted outputs, rubrics, test identities, score files and future user answers in evaluator-controlled storage.
A shared filesystem cannot enforce isolation on its own. Use separate access controls for sensitive cases.
Do not proceed with confidential material when separation is unavailable.

## Form modification example

A case consists of a change request, the original PDF/XFA and an approved edited form.
Use development examples to discover common operations or improve guidance. Select changes on validation families.
Keep a few entire template families unseen until the final comparison. With one family report within-template evidence only.

1. Verify the request and original belong together. Record required changes and protected behavior independently of the worker.
2. Give the worker a disposable original and the request. Let the real domain skill inspect and modify it.
3. Compare the result with both the original and accepted example. Check field presence, bindings, calculation behavior with known inputs, layout and unrelated changes. Byte equality alone can reject equivalent forms.
4. In a disposable negative case break a calculation or binding. Require the real validator to catch it and verify recovery or a safe stop. Never alter historical examples.
5. If the actual form skill, runtime, viewer or approved pairs are missing, name the gap. A generic XML check cannot prove XFA behavior.

Hold references private during evaluation even when examples from other families were used during development.
After test results influence changes, retire those cases into development and reserve a fresh final set.
