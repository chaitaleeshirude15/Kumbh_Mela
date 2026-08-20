"""Business logic, kept out of views.

Every module here is a direct migration of one of the old Flask
`ai/*.py` files, rewritten to read from the Django ORM instead of a
pandas DataFrame held in module-level state. The matching rules and
fallback behaviour are preserved exactly.
"""
