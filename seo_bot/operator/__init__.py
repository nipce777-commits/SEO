"""Server Operator: the safe hands that touch the physical server.

The Growth Brain never touches the server directly — it proposes actions, and
the Operator executes them through hard safety gates (backup-before-change,
do-not-touch list, audit log).

Note: this lives under ``seo_bot.operator`` (not a top-level ``operator``
package) so it never shadows Python's standard-library ``operator`` module.
"""
