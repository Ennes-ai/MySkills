"""Build a finished vertical video from raw footage and a JSON edit plan.

scan     raw clips -> report + frame sheets the agent reads to write a plan
plan     load, validate and lint a plan.json against the style rules
overlays captions, pills, meme cards, code cards as transparent PNGs (Pillow)
render   per-clip framing/audio, concat, overlays, two-pass loudness
qa       frame grid of the result with safe-zone lines, loudness re-check

The agent decides (writes plan.json); these modules only execute it.
"""
