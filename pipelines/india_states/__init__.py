"""India States/UTs data pipelines.

Stage 1 harvests credible Indian sources named in the KPI catalogue
(SRS, NFHS, ITIHAS/state DES releases, ...) into standard long-form CSVs.
Stage 2 (``ingest``) loads those CSVs into the shared observations fact
table for STATE_UT (and India) geographies with full source provenance.
See ``docs/india-states-data.md`` for the per-domain source status matrix.
"""
