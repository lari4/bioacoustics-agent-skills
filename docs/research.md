# Research safeguards

1. **Define the estimand.** Separate detection, identification, sequence prediction,
   response timing and meaning. Write a falsifiable prediction and a minimum
   relevant effect before choosing a test set.
2. **Preserve provenance.** Keep a mapping from every window to the original
   recording, channel, offset, preprocessing revision, model revision and annotator.
   Record clock error and missing effort. Keep exact sensitive coordinates private.
3. **Choose independent units.** A thousand clips from one encounter may represent
   one replicate. Split by the highest relevant group before preprocessing.
   Reserve a locked evaluation set and audit overlaps, duplicates and augmentation.
4. **Challenge a shortcut.** Compare against caller, site and recorder baselines.
   Select a null preserving nuisance structure. Document exchangeability and
   distinguish exploratory analyses from confirmatory tests.
5. **Report uncertainty.** Include effect size, units, interval procedure, cluster
   counts, correction family and all exclusions. Keep inconclusive results.
   Separate a rerun of the same data from independent replication.
6. **Protect animals and people.** Prefer passive observation. Follow applicable
   permits and data agreements. Exclude identifiable bystander speech and
   sensitive habitat metadata from public artifacts.

## Example handoff

For a timing study, use turn-taking-analysis to summarize adjacent calls.
Build a separate matched control design before animal-communication-analysis.
For paired permutation-testing use one independent contrast per unit only if
sign exchangeability is defensible. Use multiple-testing-control for the complete
family and scientific-claim-audit to check each report entry. The tools do not
automatically convert outputs between these different sampling units.

## Method references

- [Shannon, A Mathematical Theory of Communication](https://doi.org/10.1002/j.1538-7305.1948.tb01338.x)
- [Holm, A Simple Sequentially Rejective Multiple Test Procedure](https://www.jstor.org/stable/4615733)
- [Benjamini and Hochberg, Controlling the False Discovery Rate](https://doi.org/10.1111/j.2517-6161.1995.tb02031.x)
- [Roberts et al., Cross-validation strategies for structured data](https://doi.org/10.1111/ecog.02881)
