"""Atomic publishing and a run lock for the shared artifact volume (DRG-196).

Pipeline outputs are written to a staging directory and swapped into place in
one rename, so a reader never sees a half-written file. A run lock stops two
pipeline runs writing the same artifacts at once.
