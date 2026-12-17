# PT-307's demo only (branch pt-307-demo-base, never main): a plain image, and with
# VULNERABLE=1 the same image plus pyyaml 5.3 (CVE-2020-14343, critical, fixed in 5.4).
FROM python:3.12-slim
ARG VULNERABLE=0
RUN if [ "$VULNERABLE" = 1 ]; then \
      pip install --no-cache-dir "setuptools<70" wheel \
      && pip install --no-cache-dir --no-build-isolation "pyyaml==5.3" \
      && pip uninstall -y setuptools wheel; \
    fi
CMD ["python3", "-c", "print('pt-307 demo')"]
