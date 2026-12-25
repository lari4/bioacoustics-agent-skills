# Sources

Every source below was opened on the date in the `Checked` column, unless its
row says that it could not be opened. Short names used in the rows:

- Wood and Kahl (2024): Wood, C. M. and Kahl, S., "Guidelines for appropriate
  use of BirdNET scores and other detector outputs", Journal of Ornithology,
  published online 14 February 2024, https://doi.org/10.1007/s10336-024-02144-5 .
  The publisher's page answered 503. The copy read, in full, is the author's
  copy of the published article,
  https://connormwood.com/wp-content/uploads/2024/02/wood-kahl-2024-guidelines-for-birdnet-scores.pdf .
  Its Supplementary Materials 1 and 2, a tutorial with R code and sample data,
  were not opened.
- Release notes: the releases of BirdNET-Analyzer on GitHub,
  https://github.com/birdnet-team/BirdNET-Analyzer/releases , from v1.0.2
  (23 February 2024) to v3.0.0 (2 December 2026). The entry read for the
  change is v2.0.0, published 23 April 2025,
  https://github.com/birdnet-team/BirdNET-Analyzer/releases/tag/v2.0.0 .
- Sensitivity page: the documentation of BirdNET-Analyzer, file
  docs/implementation-details/sensitivity.rst at the tag v3.0.0,
  https://github.com/birdnet-team/BirdNET-Analyzer/blob/v3.0.0/docs/implementation-details/sensitivity.rst .
- BirdNET code: the function `flat_sigmoid` in birdnet_analyzer/model.py at the
  tags v1.5.1, v2.0.0, v2.4.0 and v3.0.0, the file birdnet_analyzer/analyze.py
  at the tag v1.5.1, and the changes of pull request 579, "Change how
  sensitivity works", merged 13 February 2025,
  https://github.com/birdnet-team/BirdNET-Analyzer/pull/579 .
- Minka (2007): Minka, T. P., "A comparison of numerical optimizers for
  logistic regression", technical note dated 22 October 2003, revised 26 March
  2007, https://tminka.github.io/papers/logreg/minka-logreg.pdf . It writes the
  outcome as +1 or -1. The rows below restate its equations for an outcome y
  of 1 or 0, where (1 - sigma(y * t)) * y becomes y - p.
- R code: the source of R, file src/library/stats/R/glm.R, trunk, last changed
  9 October 2026 (commit 3a8c01e), functions `glm.control`, `glm.fit` and
  `summary.glm`, https://github.com/wch/r-source/blob/trunk/src/library/stats/R/glm.R ,
  and the help page of `glm` in the package stats, version 4.6.2,
  https://search.r-project.org/R/refmans/stats/html/glm.html .
- Sinkovec et al. (2019): Šinkovec, H., Geroldinger, A. and Heinze, G., "Bring
  More Data!—A Good Advice? Removing Separation in Logistic Regression by
  Increasing Sample Size", International Journal of Environmental Research and
  Public Health 16(23), 4658, https://doi.org/10.3390/ijerph16234658 . The copy
  read is the full text at Europe PMC,
  https://www.ebi.ac.uk/europepmc/webservices/rest/PMC6926877/fullTextXML , of
  which the first 100000 of 143707 characters were read.
- UCLA page: "FAQ: What is complete or quasi-complete separation in
  logistic/probit regression and how do we deal with them?", OARC Stats,
  University of California, Los Angeles, undated,
  https://stats.oarc.ucla.edu/other/mult-pkg/faq/general/faqwhat-is-complete-or-quasi-complete-separation-in-logisticprobit-regression-and-how-do-we-deal-with-them/ .
  It is a teaching page and not a paper.

In the rows, x is the score of a validated detection, y is 1 for a correct and
0 for an incorrect one, t = intercept + slope * x, p = 1 / (1 + exp(-t)) is the
fitted probability that the detection is correct, and w = p * (1 - p).

| Formula or threshold | Source | Checked | Confirmed |
| --- | --- | --- | --- |
| The model: ln(p / (1 - p)) = intercept + slope * score, fitted by logistic regression of the outcome of the validation (1 correct, 0 incorrect) on the score, one species at a time | Wood and Kahl (2024), section "Converting scores to probabilities": "logit(p) = log(p / (1 - p)) = b0 + b BirdNET_score", "where p = the probability that a BirdNET prediction is correct", and the R code `glm(outcome ~ score, family = "binomial", data = validation)`. The validation is made "for each desired species or class" | 2026-12-25 | yes |
| The threshold for a target probability p: score = (ln(p / (1 - p)) - intercept) / slope | Wood and Kahl (2024), the second equation of that section, "BirdNET score threshold", and the R code `(log(p/(1-p)) - your_model$coefficients[1]) / your_model$coefficients[2]` | 2026-12-25 | yes |
| The predictor may be the confidence score or the logit score, and the authors prefer the logit score | Wood and Kahl (2024): "Either can be used, but we suggest transforming confidence scores back into the original logit scale, because the highest scores tend to be compressed in the [0–1] scale" | 2026-12-25 | yes |
| A confidence score lies from 0 to 1, and BirdNET suppresses those below 0.01 by default. BirdNET logit scores range from about -4 to about 7 and have no bounds | Wood and Kahl (2024): the confidence score "has been scaled to the range [0–1] via a sigmoid activation function"; "predictions with a confidence score < 0.01 are suppressed"; "BirdNET's logit scores tend to range ~ -4– ~ 7, though they are technically unbounded" | 2026-12-25 | yes |
| The published conversion between the scales: logit score = ln(confidence / (1 - confidence)) / sensitivity. The helper does not use it | Wood and Kahl (2024), the last equation of the section. The forward equation of the same paper reads, in the text of the copy read, confidence = 1 / (1 + e^(logit score * sensitivity)), with no minus sign in the exponent. The conversion above and the BirdNET code of v1.5.1 both make the confidence rise with the logit score | 2026-12-25 | yes |
| That conversion describes BirdNET-Analyzer before version 2.0.0 only. Up to v1.5.1 the confidence is 1 / (1 + exp(-s * clip(logit, -15, 15))), where s is 2 minus the `--sensitivity` given, held between 0.5 and 1.5. From v2.0.0 on sensitivity shifts the curve and no longer scales it: confidence = 1 / (1 + exp(-clip(logit + (sensitivity - 1) * 10, -20, 20))) | Release notes, v2.0.0, under "Breaking": "Change how sensitivity works". Sensitivity page: "Starting with version 2.0.0, the BirdNET-Analyzer uses a new sensitivity implementation", and "Where the old implementation changed the slope of the sigmoid function, the new implementation performs a shift of the function". BirdNET code: `flat_sigmoid` at v1.5.1 and its call with `sensitivity=-cfg.SIGMOID_SENSITIVITY`, where `cfg.SIGMOID_SENSITIVITY = max(0.5, min(1.0 - (float(args.sensitivity) - 1.0), 1.5))`; `flat_sigmoid` with `bias` at v2.0.0, v2.4.0 and v3.0.0. The analysis of v3.0.0 runs on the birdnet library, whose code was not read | 2026-12-25 | yes |
| Scores of the BirdNET app cannot be converted back to logit scores | Wood and Kahl (2024): "BirdNET app observations cannot be back transformed, because app observations are subject to a pooling calculation that averages multiple scores" | 2026-12-25 | yes |
| No minimum number of validated detections is published | Wood and Kahl (2024) was read in full and names no number of detections to validate. Its Supplementary Materials were not opened | 2026-12-25 | yes |
| The validated detections are a random selection that spans the full range of scores. Where correct detections are rare, a second random set from a higher range of scores is added | Wood and Kahl (2024): "generate a random selection of BirdNET predictions spanning the full range of BirdNET scores"; for species that are rarely found "it can be valuable to generate a second set of randomly selected validation samples from a higher range of scores and add these to the original dataset, providing additional resolution in the range of scores where false positives transition to true positives" | 2026-12-25 | yes |
| A threshold belongs to one species and to the conditions of the validated recordings | Wood and Kahl (2024): scores "are not transferrable among species"; "Confidence scores are also not transferrable among species or recording settings"; "Probabilistic score thresholds will be applicable to the range of conditions encompassed by data from which they were drawn"; another season or location "could warrant another round of validation" | 2026-12-25 | yes |
| A useful score has a positive slope: the probability of a correct detection rises with the score | Wood and Kahl (2024): "for any good tool, prediction accuracy should be positively related to score", and "we have yet to encounter a class in BirdNET for which prediction accuracy does not increase with confidence score" | 2026-12-25 | yes |
| Log-likelihood: the sum of y * t - ln(1 + exp(t)). Its gradient has the two entries sum of (y - p) and sum of x * (y - p). Its second derivatives are minus the sums of w, w * x and w * x^2, so it has one maximum at most | Minka (2007), equations (39), (4) and (5) to (7), with its prior weight lambda set to 0. It calls the matrix of second derivatives "nonpositive definite" | 2026-12-25 | yes |
| Newton step: the new coefficients are the old ones plus the inverse of the matrix with the entries sum of w, sum of w * x and sum of w * x^2, times the gradient. The start is zero | Minka (2007), section 2, equation (12), "a Newton step", which it calls "Iteratively Reweighted Least Squares", and section 10: "All algorithms are started at w = 0". R code: `glm`, which the code of Wood and Kahl (2024) calls, "uses iteratively reweighted least squares (IWLS)" | 2026-12-25 | yes |
| At the fit the residuals y - p sum to zero, and so do the residuals times the score. The tests check both | Minka (2007), equation (4): the gradient is zero at the maximum | 2026-12-25 | yes |
| With two score values the fitted probability at each score is the share of correct detections there, so the fit is the line through the two logits. The worked example and the tests are derived from this | No source read states it. It follows from the row above: with two score values the two sums are zero only if the residuals sum to zero at each score | 2026-12-25 | no: follows from the formula, not read in a source |
| Standard error of the slope: the square root of the slope's diagonal entry of the inverse of the matrix with the entries sum of w, sum of w * x and sum of w * x^2, taken at the fit | R code, `summary.glm`: `covmat.unscaled <- chol2inv(Qr$qr, p)`, `covmat <- dispersion*covmat.unscaled` and `s.err <- sqrt(var.cf)`, where the dispersion of the binomial family is 1 and the QR decomposition is that of the model matrix weighted in `glm.fit` by `w <- sqrt((weights * mu.eta.val^2)/variance(mu))`. For the logit link that weight squared is p * (1 - p), the a_ii of Minka (2007), equation (6) | 2026-12-25 | yes |
| Separation: when a score c exists with every incorrect detection at or below c and every correct one at or above c, no finite maximum-likelihood fit exists. The slope grows without bound | Sinkovec et al. (2019): "the ML estimate of at least one regression coefficient does not exist, i.e., diverges to plus or minus infinity", when "the two outcome groups are separated by the values of a covariate"; it tells "perfect predictions for some (quasi-complete separation) or for all observations (complete separation)" apart. UCLA page: for Y = 0 at X1 = 1, 2, 3, 3 and Y = 1 at X1 = 5, 6, 10, 11, "the maximum likelihood estimate for X1 does not exist", and likewise for Y = 1 at X1 = 3, 4, 5, 6, 10, 11, where the value 3 is shared. The tests use these two tables. The first paper credits Albert and Anderson (1984), Biometrika 71, 1 to 10, https://doi.org/10.1093/biomet/71.1.1 , which was not opened | 2026-12-25 | yes |
| Standard software does not refuse separated data. R warns and returns coefficients | R code, `glm.fit`: the warnings "glm.fit: algorithm did not converge" and "glm.fit: fitted probabilities numerically 0 or 1 occurred" are given after the loop, and the coefficients are returned | 2026-12-25 | yes |
| Separation the other way round, every correct detection at or below every incorrect one, is a finding and not an undetermined check | No source. A fit does not exist there either. The helper reports it as a finding because the data show that a higher score goes with an incorrect detection | 2026-12-25 | no: chosen for this helper, not read in a source |
| A slope at or below zero is a finding. The helper reads the slope at the nine decimals it reports, so a slope that is reported as 0 counts as zero | The finding rests on the row on a positive slope. That the slope is read at nine decimals was not read in a source. It keeps the outcome in step with the number in the output | 2026-12-25 | no: chosen for this helper, not read in a source |
| The slope is positive when the correct detections have the higher mean score, zero when the two means are equal and negative otherwise. The tests check the sign of the fitted slope against it | No source read states it. It follows from the gradient: with a slope of 0 and the intercept at its best value, the entry sum of x * (y - p) is the number of correct detections times the number of incorrect ones, times the difference of their mean scores, divided by the number of detections. The log-likelihood has one maximum, so the slope lies on the side to which that entry points | 2026-12-25 | no: follows from the formula, not read in a source |
| A target above the fitted probability at the highest validated score gives no threshold. A target that is met at the lowest validated score gives that score. The helper never returns a score outside the validated ones. It compares the score at which the line reaches the target with the lowest and the highest validated score at nine decimals, so a target that equals the fitted probability at the highest validated score has that score as its threshold | No source. Wood and Kahl (2024) limit a threshold to "the range of conditions encompassed by data from which they were drawn", which is about recording conditions and not about the range of the scores | 2026-12-25 | no: chosen for this helper, not read in a source |
| The standard error treats the validated detections as independent. Detections from one recording or one night are not, and the standard error is then too small | R code and Minka (2007) give the standard error for the model as written, in which each detection is a trial of its own, and say nothing about detections that come in groups. No source read states the consequence | 2026-12-25 | no: not read in a source |
| Settings of the iteration: the scores are centred on their mean; at most 100 Newton steps; a step that lowers the log-likelihood is halved, up to 30 times; the fit is accepted after a step that changes each coefficient c by no more than 1e-10 * (1 + the absolute value of c); when halving leaves a step that small, the step is taken in full; a fit with a number that is not finite counts as not converged | No source. R differs: `glm.control(epsilon = 1e-8, maxit = 25)`, convergence when the change of the deviance, divided by 0.1 plus the deviance, is below epsilon, and a step is halved only when the deviance is not finite or a fitted value is out of bounds. That a step may be halved is in the R code; the rule used here was not read in a source. The full step is taken because, checked against the same Newton steps in arithmetic of 70 digits, a fit that stopped on a halved step was wrong in the ninth decimal for about one table in fifty | 2026-12-25 | no: chosen for this helper, not read in a source |
| `model.settings` is echoed, so it must hold values that JSON can hold. `NaN` and `Infinity` are not JSON, although the Python reader accepts them | RFC 8259, "The JavaScript Object Notation (JSON) Data Interchange Format", section 6: "Numeric values that cannot be represented in the grammar below (such as Infinity and NaN) are not permitted", https://www.rfc-editor.org/rfc/rfc8259.txt . Python 3.13 documentation, library reference, "json", `allow_nan`: "If False, serialization of out-of-range float values (nan, inf, -inf) will result in a ValueError, in strict compliance with the JSON specification", and under "Infinite and NaN Number Values" `json.loads('NaN')` gives `nan`, https://docs.python.org/3.13/library/json.html | 2026-12-26 | yes |

Tried and not opened, so used for nothing: Hastie, Tibshirani and Friedman,
"The Elements of Statistical Learning", section 4.4 (the server did not
answer); Allison (2008), "Convergence Failures in Logistic Regression", SAS
Global Forum paper 360-2008 (the server answered 403); the SAS/STAT User's
Guide on the LOGISTIC procedure (403 and 404); lecture 26 of STATS 200 at
Stanford (the connection was reset).

The helper takes no acceptance threshold from any source. The caller declares
`target_probability`.
