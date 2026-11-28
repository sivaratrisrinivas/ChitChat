"""Live voice: Sarvam speech-to-text, LLM order parsing, and readback TTS.

Every call here needs SARVAM_API_KEY. Callers fall back to sample mode, the
rule-based parser, or browser speech when a call fails.
"""
