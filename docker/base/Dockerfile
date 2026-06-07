FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV DEBIAN_FRONTEND=noninteractive
ENV ORCLAW_SOLVE_TIME_LIMIT_SECONDS=300
ENV ORCLAW_SCIP_GAP=0.0005

RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir \
        networkx \
        numpy \
        pandas \
        pyomo \
        pyscipopt \
        scipy

WORKDIR /app
