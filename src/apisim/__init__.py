"""APISIM — Tiered API Business Simulator.

A thin, stateless gateway service that sits in front of a running TBRLS
(Token Bucket Rate Limiter Service) and demonstrates the platform working
live in a realistic multi-tenant API business.

APISIM is a pure consumer: every rate-limit decision, header, and
Retry-After value comes from TBRLS. It never reimplements rate limiting.
"""

__version__ = "0.1.0"
