# Separate check for the checksum timings

The initial study found a larger than expected jump from roughly 8× at
six frames to 29× at fourteen. All A/A intervals exceeded the stability
band. Check this effect in a fresh interpreter without the preceding
round trips. Retain both runs separately, regardless of their outcome.

Read all fourteen images once using Astropy, then reuse the same arrays
for shared frames across sizes. Verify all input digests and validate
the pixel bytes, header and DATASUM after every call. Use the original
measurement clock, controls, CPU and criteria. Warm up all three roles
at each size. Interleave tiers and roles in balanced blocks with each
permutation once per block, shuffled using Python Random seed 23617.
Use three blocks of six rounds, whole-round bootstrap seed 23617, no
rejections or retries. A better result cannot replace the original
measurement or qualify the complete CCD workflow.
