# Why it was abandoned

**Archived 2027-01-02.**

## Summary

SovietSound works, in the narrow sense that the tests pass and the CLI produces plausible ranked results on real recordings. But it never crossed the threshold that would make it worth maintaining:

- **No real use case.** The tool asks a question — "where was this recording taken?" — that almost nobody actually needs to answer, and those who do (aviation-safety, newsrooms, investigators) have access to better evidence (ADS-B logs, satellite imagery, interviews).
- **Too costly to develop and maintain.** The pipeline spans audio decoding, numerical fitting, distributed dataset streaming (multi-GB adsb.lol daily archives), terrain tiles and statistical hypothesis testing. Any of these can be broken by an upstream change (adsb.lol schema, ffmpeg version, AWS Terrain Tiles layout), and none of them are under our control.
- **No ROI.** The addressable audience is tiny, the runtime cost (a 4 GB archive stream for a single query) is high, and the accuracy is not good enough to justify the complexity.

## Lessons learned

- **A niche can be too narrow.** The idea that acoustic Doppler curves can be matched against ADS-B history is interesting as a physics exercise, but a niche must have real users to justify a real project.
- **External data dependencies dominate the cost.** Three different upstream services had to be kept working; one was enough to kill the project several times over.
- **The numerics were the easy part.** The Doppler model, the fitting and the verdict statistic are textbook compared to the effort of keeping the data pipeline alive.

## Provenance

This document is part of the `declassified_projects` collection: engineering artifacts published for reference, not products. The code is kept for anyone who wants to study the approach, not for anyone who wants to use it.
