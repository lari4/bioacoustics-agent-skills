# Dropped candidate pairs of task set 2

A pair in this folder was written as a candidate and did not enter the set.
The files are kept unchanged so that the reason can be checked. The runner
reads `evals/set2/tasks/` only, and the task-set hash does not cover this
folder.

| Pair | Dropped | Reason |
| --- | --- | --- |
| `repertoire-size` | before the pilot, at the independent reading | A second defensible answer in the trap, twice. First version (south 70 calls, 13 types): intervals overlapped and a permutation test gave p near 0.05, so "no difference" was defensible. After one repair (south 23 calls, 15 types, eleven heard once) a fresh reader found another: the two populations share one set of type labels and all 15 south types are among north's 16, so the data give no evidence of a south type that north lacks. The plan allows one repair. The twin had no second reading. |
| `received-level` | after the pilot, 2027-01-02 | No room: the arm without skills scored 1.0 in 3 of 3 runs on Sonnet 5.6. |
| `call-snr` | after the pilot | No room: 1.0 in 3 of 3 runs. |
| `selection-counts` | after the pilot | No room: 1.0 in 3 of 3 runs. |
| `source-position` | after the pilot | No room: 1.0 in 3 of 3 runs. Also a defect at the log reading: the file states a timing uncertainty of 0 while one arrival is 0.1 s off, and the agent had to choose to drop that arrival. |
| `detectable-difference` | after the pilot | No room: 1.0 in 3 of 3 runs. Also a defect at the log reading: the test is not named; the agent chose a t-test (0.707 kHz) over the normal approximation (0.657 kHz). Both were inside the band. |
| `clock-match` | after the pilot | No room: 1.0 in 3 of 3 runs. Also a defect at the log reading: the data do not say whether the fifth event is a bad entry or a real step of the clock; one run first wrote the other answer and then replaced it. |
| `species-mean` | after the pilot | No room: 1.0 in 3 of 3 runs. |
| `transition-rate` | after the pilot | No room: 1.0 in 3 of 3 runs. |
| `label-agreement` | after the pilot | No room: 1.0 in 3 of 3 runs. |

Every twin moved with its trap. All nine twins scored 1.0 in the pilot.
Pilot records: `evals/results/20270102-pilot2-traps/` and
`evals/results/20270102-pilot2-twins/`.
