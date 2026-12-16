"""Shared helpers for the GenAI services.

Keep this file free of imports. Every service imports something from
`utils`, so whatever this file imports is loaded on every cold start (#322).
The chat answer service lives in utils/chat_service.py.
"""
