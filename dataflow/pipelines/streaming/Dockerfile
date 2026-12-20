# Build from the clean context produced by scripts/stage_template.py.
FROM gcr.io/dataflow-templates-base/python311-template-launcher-base@sha256:e47724981b1d55b84aa3734145d471ce147823b33fc0efe1c2666ddbfc665c90 AS launcher

FROM python:3.11-slim
COPY --from=launcher /opt/google/dataflow/python_template_launcher /opt/google/dataflow/python_template_launcher
RUN apt-get update && apt-get install --no-install-recommends -y libgomp1 git \
    && rm -rf /var/lib/apt/lists/*

ARG WORKDIR=/template
WORKDIR ${WORKDIR}
ENV FLEX_TEMPLATE_PYTHON_PY_FILE="${WORKDIR}/launch.py"
ENV FLEX_TEMPLATE_PYTHON_SETUP_FILE="${WORKDIR}/setup.py"
ENV FLEX_TEMPLATE_PYTHON_REQUIREMENTS_FILE="${WORKDIR}/requirements.txt"

COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r ${WORKDIR}/requirements.txt \
    && python -m pip download --no-cache-dir --dest /tmp/dataflow-requirements-cache -r ${WORKDIR}/requirements.txt

COPY ./dataflow ./dataflow
COPY launch.py setup.py check_package.py runtime_smoke.py README.md ./
RUN python -m pip check && python runtime_smoke.py && python launch.py --help && python check_package.py
ENTRYPOINT ["/opt/google/dataflow/python_template_launcher"]
