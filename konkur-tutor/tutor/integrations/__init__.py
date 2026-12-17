"""Connector integrations: turn tutor state into ready-to-push payloads for the
connected apps (Linear, Supabase, Google Calendar, Vercel, ...).

Design: pure builders produce plain dicts/SQL strings under state/sync/.
The agent (me) pushes them through the connector tools and logs returned remote
ids back via record_remote() → state/sync/remote.jsonl. The tutor itself never
talks to the network and never stores credentials.
"""
