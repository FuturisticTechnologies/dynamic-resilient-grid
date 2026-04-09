"""Stage checkpoints for the nightly pipeline (DRG-202).

Each finished stage result is pickled under ``<report_dir>/checkpoints`` and
the manifest records which stages finished, and the fingerprint of the
configuration they ran with. A retry with ``resume=True`` reuses the stages
that finished under the same configuration and re-runs the rest. Once a stage
re-runs, every later stage re-runs too, because its inputs may have changed.

Only point ``resume`` at a checkpoint directory this pipeline wrote itself.
