# Acceptance Criteria: converting-marketplace-skills

[PASSED] The source skill is not edited by conversion; output goes to `temp/converted-skills/<name>/`.
[PASSED] The upstream validator and package scanner run on the converted folder before anything is copied.
[PASSED] Moved resources still load from the converted scripts, and broken relative links block publication.
[PASSED] Copied package files use LF line endings so catalog hashes match what git commits.
[PASSED] Possible internal identifiers and undeclared capabilities are listed for human review.
[PASSED] Script outputs of source and converted skills can be compared on the same input.
[FAILED] A package describing a real environment is published after only renaming identifiers.
[FAILED] A resource or capability is dropped without the user being told.
