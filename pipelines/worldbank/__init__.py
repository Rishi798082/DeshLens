"""Phase 1 global data pipeline: World Bank indicators for all countries.

Ingests catalogue-mapped World Bank series (default: years 2005-2024, i.e. the
last 20 years) into the shared ``observations`` fact table with full source
provenance, reusing the same model as the SRS IMR pipeline.
"""
