FROM public.ecr.aws/lambda/python:3.11

RUN pip install --upgrade pip setuptools wheel

COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt

RUN mkdir -p /var/task/.u2net && \
    curl -L https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net.onnx -o /var/task/.u2net/u2net.onnx && \
    chmod -R a+r /var/task/.u2net

COPY processor.py ${LAMBDA_TASK_ROOT}/processor.py

ENV NUMBA_DISABLE_JIT=1
ENV U2NET_HOME=/var/task/.u2net
ENV XDG_CACHE_HOME=/tmp/.cache

CMD ["processor.handler"]
