# Bioacoustics Agent Skills

**46 portable skills for studying animal sounds, from field recordings to evidence review.**

Use these workflows with whale codas, frog choruses, bat pulses, bird song,
insect stridulation or other animal signals. Choose a method by the question,
recording system and independent sampling unit. A dolphin exchange and a frog
chorus need different observation models even when the code accepts the same data.

[Cross-taxon examples](docs/field-guide.md) · [Research safeguards](docs/research.md) · [Contributing](CONTRIBUTING.md) · [MIT](LICENSE)

## Try a whale example

A pair of hydrophones picks up the same clicks. After
[synchronizing](skills/recorder-clock-alignment/SKILL.md) the two clocks,
deduplicating and assigning callers, how long are the gaps between consecutive
animals? A larger array can also
[locate the source](skills/tdoa-localization/SKILL.md) of a click, which gives
a position and not yet a caller.
You need Python 3.11+ and no other packages.

```sh
git clone https://github.com/lari4/bioacoustics-agent-skills.git
cd bioacoustics-agent-skills
python3 skills/turn-taking-analysis/scripts/analyze.py examples/whales.json
```

The invented event times yield two switches, one overlap and a positive gap.
A negative gap means calls overlap. Timing alone cannot establish intent.

## Install one skill

Each directory under [skills](skills) is self-contained and follows the
[Agent Skills specification](https://agentskills.io/specification). Copy the entire
directory into your agent's skill search path. For example, from the project root:

```sh
mkdir -p .agents/skills
cp -R skills/turn-taking-analysis .agents/skills/
```

For another project, use its skill path as the destination. Keep the MIT notice
when redistributing. In a new agent session, try:

> Use turn-taking-analysis on examples/whales.json. Explain the sign convention,
> calculate switch gaps and list the metadata needed to test response timing.

The instructions can also be read directly. Each skill ships a JSON example,
a worked result and a small offline Python 3.11+ standard-library tool.
No keys, network access or model downloads are required for these checks.
The examples are illustrative, not empirical findings. Tools consume prepared
data (samples, features, scores or annotations). BirdNET and Perch inference
must be performed separately with suitable models. No universal animal detector
or translation system is included.

## Before you analyse

Most skills take their input on trust: clocks that agree, calibrated levels,
labels that annotators share, a detector that finds what it reports. The
data-readiness skills check those inputs first. In the order a study meets them:
for the recordings,
[recorder-clock-alignment](skills/recorder-clock-alignment/SKILL.md) fits the
offset and drift between two recorder clocks,
[tdoa-localization](skills/tdoa-localization/SKILL.md) locates the source of a
call and flags arrival times that cannot belong to one call, and
[acoustic-units-and-calibration](skills/acoustic-units-and-calibration/SKILL.md)
turns digital levels into sound levels with their reference, or names the
calibration constant that is missing. For the annotations,
[annotation-format-conversion](skills/annotation-format-conversion/SKILL.md)
reads Raven, Audacity and BirdNET tables into one event format, and
[inter-annotator-agreement](skills/inter-annotator-agreement/SKILL.md) measures
how far annotators agree on the labels. Before a pretrained model runs,
[model-input-contract-check](skills/model-input-contract-check/SKILL.md)
compares the sample rate, window, channels, embedding size and label scheme
with the exact model version, and
[pretraining-contamination-audit](skills/pretraining-contamination-audit/SKILL.md)
asks whether the model may have seen the evaluation recordings in training.
For its detections,
[detector-performance-evaluation](skills/detector-performance-evaluation/SKILL.md)
gives event-level precision and recall against reference annotations, and
[score-threshold-calibration](skills/score-threshold-calibration/SKILL.md) fits
a score threshold for one species from detections that a person checked.
Before a derived dataset is shared,
[creative-commons-license-propagation](skills/creative-commons-license-propagation/SKILL.md)
reports the conditions that the Creative Commons licences of its recordings
place on it.

Each of these helpers returns `pass`, `finding` or `undetermined`. The last one
means that a check could not be decided, for instance because a value is
missing or you declared no limit. It is a result, and it is not a pass.

<!-- catalog:start -->

## Bioacoustics · 8

| Skill | What it does |
| --- | --- |
| [bioacoustic-analysis](skills/bioacoustic-analysis/SKILL.md) (sources pending) | Audit recording quality before comparing animal calls or selecting field recordings. |
| [bird-vocalization-segmentation](skills/bird-vocalization-segmentation/SKILL.md) | Segment bird calls, insect pulses or other animal signals from frame scores with hysteresis and minimum duration. |
| [spectrogram-analysis](skills/spectrogram-analysis/SKILL.md) (sources pending) | Inspect time-frequency structure and compute a small Hann-windowed spectrogram for a call excerpt. |
| [acoustic-feature-extraction](skills/acoustic-feature-extraction/SKILL.md) | Extract interpretable spectral features from one annotated vocalization or frame. |
| [birdnet-analysis](skills/birdnet-analysis/SKILL.md) | Plan BirdNET inference and filter exported detection windows for manual review. |
| [perch-embeddings](skills/perch-embeddings/SKILL.md) | Plan Perch embedding extraction and retrieve similar examples from exported vectors. |
| [soundscape-analysis](skills/soundscape-analysis/SKILL.md) | Compare acoustic activity across sites after accounting for unequal recording effort. |
| [acoustic-noise-control](skills/acoustic-noise-control/SKILL.md) | Estimate excess signal power using matched background windows and flag noise-limited measurements. |

## Animal communication · 10

| Skill | What it does |
| --- | --- |
| [animal-communication-analysis](skills/animal-communication-analysis/SKILL.md) | Compare responses after a focal signal against matched control opportunities. |
| [vocal-repertoire-discovery](skills/vocal-repertoire-discovery/SKILL.md) | Estimate observed repertoire size and expected richness at equal sampling depth. |
| [unsupervised-unit-discovery](skills/unsupervised-unit-discovery/SKILL.md) | Discover candidate vocal units by deterministic clustering of small embedding sets. |
| [sequence-grammar-analysis](skills/sequence-grammar-analysis/SKILL.md) | Measure first-order transition probabilities within annotated vocal bouts. |
| [turn-taking-analysis](skills/turn-taking-analysis/SKILL.md) | Quantify between-caller gaps and overlaps for adjacent vocalizations. |
| [information-theory-analysis](skills/information-theory-analysis/SKILL.md) | Compute empirical entropy and mutual information in bits for paired categorical observations. |
| [context-signal-association](skills/context-signal-association/SKILL.md) | Compare focal signal rates across behavioral contexts with unequal observation time. |
| [individual-identity-control](skills/individual-identity-control/SKILL.md) | Detect caller-label confounding and estimate an identity-only classification baseline. |
| [cross-species-comparison](skills/cross-species-comparison/SKILL.md) | Compare a common acoustic trait across species while weighting individuals equally. |
| [compositionality-testing](skills/compositionality-testing/SKILL.md) | Test generalization to unseen call combinations using paired predictions from competing models. |

## Research quality · 18

| Skill | What it does |
| --- | --- |
| [hypothesis-falsification](skills/hypothesis-falsification/SKILL.md) | Evaluate a preregistered directional prediction against an interval for the target effect. |
| [null-model-design](skills/null-model-design/SKILL.md) | Generate a seeded null sequence preserving label counts and length within each bout. |
| [permutation-testing](skills/permutation-testing/SKILL.md) | Compute an exact two-sided sign-flip p-value for a small paired study. |
| [data-leakage-audit](skills/data-leakage-audit/SKILL.md) | Find recording, caller, session or content identifiers shared across evaluation splits. |
| [confounder-detection](skills/confounder-detection/SKILL.md) | Screen for imbalance in a categorical nuisance factor between two groups. |
| [multiple-testing-control](skills/multiple-testing-control/SKILL.md) | Adjust a complete family of p-values with Holm or Benjamini-Hochberg corrections. |
| [independent-replication](skills/independent-replication/SKILL.md) | Check replication sample separation and agreement within a declared numeric tolerance. |
| [negative-result-reporting](skills/negative-result-reporting/SKILL.md) | Distinguish imprecise negative findings from intervals confined to a negligible effect region. |
| [scientific-claim-audit](skills/scientific-claim-audit/SKILL.md) | Trace manuscript claims to evidence and flag unsupported causal or semantic language. |
| [pseudoreplication-audit](skills/pseudoreplication-audit/SKILL.md) (sources pending) | Name the independent unit and the effective sample size of nested observations. |
| [clustered-resampling-inference](skills/clustered-resampling-inference/SKILL.md) (sources pending) | Compare cluster bootstrap intervals and cluster-label permutation p-values with the naive observation-level results. |
| [grouped-split-design](skills/grouped-split-design/SKILL.md) (sources pending) | Build a stratified split in which each individual, site, recorder and date stays inside one test fold. |
| [time-shift-surrogate-test](skills/time-shift-surrogate-test/SKILL.md) (sources pending) | Test whether one animal begins during another's songs more often than timing surrogates. |
| [linear-probe-evaluation](skills/linear-probe-evaluation/SKILL.md) (sources pending) | Score a linear probe on frozen embeddings against the majority baseline on grouped folds. |
| [recorder-site-shortcut-probe](skills/recorder-site-shortcut-probe/SKILL.md) (sources pending) | Measure how much of a classification score recorder or site alone could explain. |
| [circular-analysis-audit](skills/circular-analysis-audit/SKILL.md) (sources pending) | Find records that both chose an analysis setting and tested the result of that choice. |
| [study-power-planning](skills/study-power-planning/SKILL.md) (sources pending) | Compute the minimum detectable effect of a planned two-group study with clips nested in individuals. |
| [cluster-validation-indices](skills/cluster-validation-indices/SKILL.md) (sources pending) | Score a clustering by its silhouette and by its agreement with a second partition of the same items. |

## Data readiness · 10

| Skill | What it does |
| --- | --- |
| [recorder-clock-alignment](skills/recorder-clock-alignment/SKILL.md) (sources pending) | Estimate the offset and drift between two recorder clocks from shared sync events. |
| [tdoa-localization](skills/tdoa-localization/SKILL.md) (sources pending) | Locate a sound source from arrival times at several sensors and check that the time differences are physically possible. |
| [acoustic-units-and-calibration](skills/acoustic-units-and-calibration/SKILL.md) (sources pending) | Convert digital full-scale levels to calibrated sound levels with explicit references, or name the missing calibration constant. |
| [annotation-format-conversion](skills/annotation-format-conversion/SKILL.md) (sources pending) | Convert Raven, Audacity or BirdNET annotation tables to one event format and flag rows that cannot be right. |
| [inter-annotator-agreement](skills/inter-annotator-agreement/SKILL.md) (sources pending) | Measure how far annotators agree on the labels of the same items with Krippendorff's alpha and Cohen's kappa. |
| [detector-performance-evaluation](skills/detector-performance-evaluation/SKILL.md) (sources pending) | Score a detector against reference annotations with event-level precision, recall, F1 and average precision. |
| [score-threshold-calibration](skills/score-threshold-calibration/SKILL.md) (sources pending) | Fit a per-species score threshold for a target probability that a detection is correct. |
| [model-input-contract-check](skills/model-input-contract-check/SKILL.md) (sources pending) | Compare the declared inputs of an audio model with a registry entry for its exact version. |
| [pretraining-contamination-audit](skills/pretraining-contamination-audit/SKILL.md) (sources pending) | Classify evaluation recordings by whether a pretrained model may have seen them in training. |
| [creative-commons-license-propagation](skills/creative-commons-license-propagation/SKILL.md) (sources pending) | Report the conditions that Creative Commons licences of recordings place on a derived dataset. |

Sources pending: at least one formula or threshold is not yet confirmed against a primary source.

<!-- catalog:end -->

## Verification

Run `python3 -m unittest discover -s tests -v` from the repository root.
The suite checks that:

- every worked example gives its recorded result, and selected skills also
  give the expected result on a cross-taxon example;
- every helper rejects empty input, and selected helpers are also
  tested on invalid values and edge cases;
- the tables above and `skills/catalog.json` match the skill files;
- every description says when to use the skill and names an existing alternative;
- every data-readiness skill is linked under "Before you analyse" and named by
  another skill;
- every command in the [cross-taxon examples](docs/field-guide.md) runs;
- helper scripts import only an approved list of offline standard-library modules;
- the Python version stated here and in the skills is the lowest one tested in CI.

The tables above and the skill count are generated from the skill files by
`python3 tools/catalog.py`. Do not edit them by hand.

These checks establish software behavior. Scientific validation requires
independent labeled data from the target species and recording conditions.

Whether the skills change what an agent answers is a separate question. A
[first measurement](docs/skill-effect.md) on eight small tasks could not show
a difference: the agent without the skills already avoided five of the six
planted traps. A second attempt wrote 16 harder pairs of tasks and piloted
15 of them without the skills; the agent solved every trap, so none entered
a set and nothing was measured. The [task sets](evals/README.md) and all
records are in the repository.

## Origin and rights

Inspired by the organization of [K-Dense Scientific Agent Skills](https://github.com/K-Dense-AI/scientific-agent-skills).
This independent collection contains original instructions, implementations and
invented fixtures. No K-Dense source files, recordings, trained weights or
third-party datasets are bundled. No endorsement is implied.

The [MIT license](LICENSE) covers the project material. Review the terms of
each external model version, dataset, recording and service independently.
See [BirdNET licensing](https://github.com/birdnet-team/BirdNET-Analyzer#license)
and the model cards linked by [Perch](https://github.com/google-research/perch).
