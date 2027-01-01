"""Compatibility package for repository imports (``harness.*``).

The canonical protocol harnesses live in the distributed package
``interscript_ml_tools.harness`` (see ``docs/protocols.md``). These
re-export shims keep repository tests, tools, scripts and benchmark paths
that spell ``harness.<protocol>`` working; new code should import
``interscript_ml_tools.harness.<protocol>``.
"""
