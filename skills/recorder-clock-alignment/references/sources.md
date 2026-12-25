# Sources

Every source below was opened on the date in the `Checked` column. In the rows,
x is the reference time of a sync event, y the time the other clock gave it and n
the number of pairs.

| Formula or threshold | Source | Checked | Confirmed |
| --- | --- | --- | --- |
| Least-squares line y = a + rate * x: rate = sum (x - mean x)(y - mean y) / sum (x - mean x)^2 and a = mean y - rate * mean x. They minimize Q, the sum of squared deviations between the observed and the fitted values | NIST/SEMATECH e-Handbook of Statistical Methods, section 4.4.3.1 "Least Squares", part "LS for Straight Line", https://www.itl.nist.gov/div898/handbook/pmd/section4/pmd431.htm | 2026-12-25 | yes |
| Residual = y - (a + rate * x), the deviation that Q squares and sums. The worst residual is the largest absolute one | Same section, parts "General LS Criterion" and "LS for Straight Line" | 2026-12-25 | yes |
| Residual standard deviation = sqrt(Q / (n - p)), where p is the number of fitted parameters, 2 for a straight line | Same section, part "Quantifying the Quality of the Fit for Real Data" | 2026-12-25 | yes |
| Drift in parts per million of the clock rate, (rate - 1) * 1e6: the unit in which a recorder manual states clock accuracy | Ocean Instruments, SoundTrap ST400 and ST440 User Guide, June 2026, section 3.4 "Clock details": the oscillator "has an accuracy of +/- 5PPM, or +/- 0.44 seconds per day" (5 millionths of 86400 s is 0.432 s), https://www.oceaninstruments.co.nz/wp-content/uploads/2021/10/ST400-User-Guide.pdf | 2026-12-25 | yes |
| Drift follows temperature, so it is not constant over a deployment | Same guide, section 3.4: "The oscillator will drift with temperature within this range". Open Acoustic Devices, "Using AudioMoth GPS Sync to Make Synchronised Recordings", 4 May 2025, appendix A: the sample rate "varies with the temperature of the device", and four devices moved into the cold ran 114.6 to 147.2 ms off the nominal 48 kHz over one hour, https://github.com/OpenAcousticDevices/Application-Notes/tree/master/Using_AudioMoth_GPS_Sync_to_Make_Synchronised_Recordings | 2026-12-25 | yes |
| The sample rate comes from the same oscillator as the clock, so times inside a file stretch with the drift | SoundTrap ST400 and ST440 User Guide, June 2026, section 3.4: "The audio sample rate is derived from the same oscillator" | 2026-12-25 | yes |
| Drift inside one recording can be nonlinear, which a straight line does not describe | BioDCASE 2026, Task 1: "desynchronization includes a constant time shift between the two channels, as well as nonlinear clock drift within each file", https://biodcase.github.io/challenge2026/task1 | 2026-12-25 | yes |
| A recorder clock that has not been set counts from a default date | Open Acoustic Devices, same application note, figure 5: the log lines are dated 01/01/1970 until the first GPS fix sets the time | 2026-12-25 | yes |
| A number of at most 15 significant digits is read as the decimal that was written, and a longer one as the shortest decimal that gives the same float | Python 3.13 documentation, library reference, "sys", `sys.float_info.dig`: "If s is any string representing a decimal number with at most sys.float_info.dig significant digits, then converting s to a float and back again will recover a string representing the same decimal value", with a value of 15; `sys.float_repr_style`: "repr(x) aims to produce a short string with the property that float(repr(x)) == x", https://docs.python.org/3.13/library/sys.html . Library reference, "fractions": a fraction built from the text `1.414213` is 1414213/1000000, while "Fraction(1.1) does not return Fraction(11, 10)", https://docs.python.org/3.13/library/fractions.html | 2026-12-26 | yes |
| Sound takes about 0.67 s per kilometre in sea water and about 2.9 s per kilometre in air: 1000 m divided by about 1500 m/s and by about 340 m/s | Discovery of Sound in the Sea, University of Rhode Island, "How fast does sound travel?": "Sound travels about 1500 meters per second in seawater" and "in air, at about 340 meters per second", https://dosits.org/science/movement/how-fast-does-sound-travel/ | 2026-12-25 | yes |

Read for context and used for no formula: the OpenSoundscape documentation at
https://opensoundscape.org/en/latest/ lists a localization package that works on
synchronized recordings, with a module for AudioMoth GPS synchronization.

The helper takes no acceptance threshold from any source. The caller declares
`max_residual_s`.
